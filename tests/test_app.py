import logging
import re
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest
from structlog.testing import capture_logs

from anpr2mqtt.app import (
    SETTINGS_EXIT_CODE,
    main_loop,
    on_connect,
    on_disconnect,
    run,
    shutdown_mqtt,
    wait_for_config_change,
)
from anpr2mqtt.settings import (
    CameraSettings,
    DVLASettings,
    EventSettings,
    ImageSettings,
    OCRSettings,
    Target,
    TargetGroup,
    TrackerSettings,
)


def _make_rc(name: str, eq_zero: bool = True) -> Mock:
    rc = MagicMock()
    rc.getName.return_value = name
    rc.__eq__ = lambda self, other: eq_zero and other == 0  # type: ignore[method-assign,misc,assignment]  # ruff: ignore[unused-lambda-parameter]
    rc.__ne__ = lambda self, other: not (eq_zero and other == 0)  # type: ignore[method-assign,misc,assignment]  # ruff: ignore[unused-lambda-parameter]
    rc.__str__.return_value = name  # type: ignore[attr-defined]
    return rc


def test_on_connect_success() -> None:
    rc = _make_rc("Success", eq_zero=True)
    on_connect(Mock(), None, Mock(), rc)


def test_on_connect_not_authorized() -> None:
    rc = _make_rc("Not authorized", eq_zero=False)
    on_connect(Mock(), None, Mock(), rc)


def test_on_connect_bad_credentials_v5() -> None:
    client = Mock()
    on_connect(
        client,
        {"availability_topic": "anpr2mqtt/availability"},
        Mock(),
        _make_rc("Bad user name or password", eq_zero=False),
    )
    client.publish.assert_not_called()


def test_on_connect_failure() -> None:
    rc = _make_rc("Connection Refused", eq_zero=False)
    on_connect(Mock(), None, Mock(), rc)


def test_on_connect_publishes_online() -> None:
    client = Mock()
    on_connect(client, {"availability_topic": "anpr2mqtt/availability"}, Mock(), _make_rc("Success", eq_zero=True))
    client.publish.assert_called_once_with("anpr2mqtt/availability", payload="online", qos=1, retain=True)


def test_on_connect_failure_does_not_publish_online() -> None:
    client = Mock()
    on_connect(client, {"availability_topic": "anpr2mqtt/availability"}, Mock(), _make_rc("Refused", eq_zero=False))
    client.publish.assert_not_called()


def test_shutdown_mqtt_publishes_offline_before_disconnect() -> None:
    client = Mock()
    client.is_connected.return_value = True
    shutdown_mqtt(client, "anpr2mqtt/availability")
    client.publish.assert_called_once_with("anpr2mqtt/availability", payload="offline", qos=1, retain=True)
    client.publish.return_value.wait_for_publish.assert_called_once()
    names = [c[0] for c in client.method_calls]
    assert names.index("publish") < names.index("disconnect") < names.index("loop_stop")


def test_shutdown_mqtt_not_connected_skips_offline() -> None:
    client = Mock()
    client.is_connected.return_value = False
    shutdown_mqtt(client, "anpr2mqtt/availability")
    client.publish.assert_not_called()
    client.disconnect.assert_called_once()


def test_shutdown_mqtt_publish_failure_still_disconnects() -> None:
    client = Mock()
    client.is_connected.return_value = True
    client.publish.return_value.wait_for_publish.side_effect = RuntimeError("timeout")
    shutdown_mqtt(client, "anpr2mqtt/availability")
    client.disconnect.assert_called_once()


def test_on_disconnect_success() -> None:
    rc = _make_rc("Normal disconnection", eq_zero=True)
    on_disconnect(Mock(), None, Mock(), rc, None)


def test_on_disconnect_failure() -> None:
    rc = _make_rc("Unexpected disconnection", eq_zero=False)
    on_disconnect(Mock(), None, Mock(), rc, None)


def _make_mock_settings(protocol: str = "3.11", events: list[EventSettings] | None = None) -> Mock:
    from anpr2mqtt.settings import FrigateSettings, HomeAssistantSettings

    settings = Mock()
    settings.log_level = "INFO"
    settings.targets = {}
    settings.mqtt.protocol = protocol
    settings.mqtt.host = "localhost"
    settings.mqtt.port = 1883
    settings.mqtt.user = "test"
    settings.mqtt.password = "pass"  # ruff: ignore[hardcoded-password-string]
    settings.mqtt.topic_root = "anpr2mqtt"
    settings.mqtt.client_id = "anpr2mqtt"
    settings.homeassistant = HomeAssistantSettings(status_topic="homeassistant/status")
    settings.frigate = FrigateSettings()
    settings.events = events if events is not None else []
    settings.cameras = []
    settings.ocr = Mock()
    settings.image = Mock()
    settings.dvla = Mock()
    settings.dvla.api_key = None
    settings.tracker = Mock()
    settings.tracker.data_dir = Path("/tmp/tracker_test")  # ruff: ignore[hardcoded-temp-file]
    return settings


def test_main_loop_minimal() -> None:
    """main_loop with no events, observer exits immediately."""
    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.start.assert_called_once()
    mock_observer.stop.assert_called_once()
    mock_client.will_set.assert_called_once_with("anpr2mqtt/availability", payload="offline", qos=1, retain=True)
    mock_client.disconnect.assert_called_once()


def test_main_loop_stops_cleanly_on_sigterm() -> None:
    """Docker stop sends SIGTERM: the loop ends, marks entities offline and disconnects, rather than being killed"""
    import os
    import signal

    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_client.is_connected.return_value = True
    mock_observer = Mock()
    mock_observer.is_alive.return_value = True
    sent: list[bool] = []

    def join(_timeout: float | None = None) -> None:
        if not sent:
            sent.append(True)
            os.kill(os.getpid(), signal.SIGTERM)

    mock_observer.join.side_effect = join
    previous = signal.getsignal(signal.SIGTERM)
    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
        patch("anpr2mqtt.app.configure_logging"),
        capture_logs() as logs,
    ):
        main_loop()

    assert any(entry["event"] == "Stopping, as asked by SIGTERM" for entry in logs)
    mock_observer.stop.assert_called_once()
    mock_client.publish.assert_any_call("anpr2mqtt/availability", payload="offline", qos=1, retain=True)
    mock_client.disconnect.assert_called_once()
    assert signal.getsignal(signal.SIGTERM) is previous, "handler put back once the loop ends"


def test_main_loop_mqtt_client_id() -> None:
    """The configured client id is used, so parallel instances don't knock each other off the broker."""
    mock_settings = _make_mock_settings()
    mock_settings.mqtt.client_id = "anpr2mqtt-test"
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=Mock()) as mock_client_class,
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    assert mock_client_class.call_args.kwargs["client_id"] == "anpr2mqtt-test"


def test_mqtt_client_id_default() -> None:
    from anpr2mqtt.settings import MQTTSettings

    assert MQTTSettings(user="u", password="p").client_id == "anpr2mqtt"  # ruff: ignore[hardcoded-password-argument]


def test_main_loop_mqtt_protocol_31() -> None:
    mock_settings = _make_mock_settings(protocol="3.1")
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()


def test_main_loop_mqtt_protocol_5() -> None:
    mock_settings = _make_mock_settings(protocol="5")
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()


def test_main_loop_mqtt_protocol_unknown() -> None:
    mock_settings = _make_mock_settings(protocol="2.0")
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()


def test_main_loop_mqtt_connect_fails() -> None:
    """main_loop exits with sys.exit if MQTT connection raises."""
    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_client.connect.side_effect = ConnectionRefusedError("refused")

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        pytest.raises(SystemExit) as exc_info,
    ):
        main_loop()
    assert exc_info.value.code == -500


@pytest.mark.parametrize("in_container", [False, True])
def test_main_loop_unreachable_broker_logs_no_traceback(in_container: bool) -> None:
    """A broker that times out is a setting or network to check: one line and hints, no traceback"""
    mock_settings = _make_mock_settings()
    mock_settings.mqtt.host = "192.0.2.1"
    mock_settings.mqtt.port = 1883
    mock_client = Mock()
    mock_client.connect.side_effect = TimeoutError("timed out")

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.in_container", return_value=in_container),
        patch("anpr2mqtt.app.configure_logging"),  # which would replace capture_logs' processors
        capture_logs() as logs,
        pytest.raises(SystemExit) as exc_info,
    ):
        main_loop()

    assert exc_info.value.code == -500
    errors = [entry for entry in logs if entry["log_level"] == "error"]
    assert errors[0]["event"] == "Unable to reach MQTT broker at 192.0.2.1:1883: timed out"
    assert not any("exc_info" in entry for entry in errors)
    assert any(entry["event"].startswith("Check mqtt.host") for entry in errors)
    assert any(entry["event"].startswith("Running in a container") for entry in errors) == in_container


def test_main_loop_with_events(tmp_path: Path) -> None:
    """main_loop with one event schedules a watchdog handler."""
    from anpr2mqtt.settings import (
        CameraSettings,
        DVLASettings,
        EventSettings,
        ImageSettings,
        OCRSettings,
        TrackerSettings,
    )

    event_config = EventSettings(
        camera="cam1",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VEHICLE_DETECTION)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.cameras = [CameraSettings(name="cam1")]
    mock_settings.ocr = OCRSettings()
    mock_settings.image = ImageSettings()
    mock_settings.dvla = DVLASettings()
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path)
    mock_settings.homeassistant.image_entity = True
    mock_settings.homeassistant.camera_entity = True

    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.schedule.assert_called_once()


def test_main_loop_upload_event_only_counted(tmp_path: Path) -> None:
    """An upload event gets an upload handler and sensor, with no camera, image or event entities."""
    import json

    from anpr2mqtt.settings import EventSettings, TrackerSettings
    from anpr2mqtt.upload_handler import UploadHandler

    (tmp_path / "in" / "sub").mkdir(parents=True)
    (tmp_path / "in" / "a.jpg").write_bytes(b"x")
    (tmp_path / "in" / "sub" / "b.jpg").write_bytes(b"x")
    event_config = EventSettings(id="ftp", target_type="upload", watch_path=tmp_path / "in", watch_tree=True)
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path / "data")
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.schedule.assert_called_once()
    handler, path = mock_observer.schedule.call_args.args
    assert isinstance(handler, UploadHandler)
    assert path == str((tmp_path / "in").resolve())
    assert mock_observer.schedule.call_args.kwargs["recursive"] is True
    discovery = [c.args[0] for c in mock_client.publish.call_args_list if c.args[0].startswith("homeassistant/")]
    assert discovery == ["homeassistant/sensor/uploads/upload_ftp/config"]
    states = [c for c in mock_client.publish.call_args_list if c.args[0] == "anpr2mqtt/uploads/upload_ftp/state"]
    first = json.loads(states[0].kwargs["payload"])
    assert (first["total"], first["current"]) == (0, 2), "files already there found by the startup scan"


def test_main_loop_routes_linked_frigate_camera(tmp_path: Path) -> None:
    """A Frigate camera named differently is routed to the camera that names it, and published with it."""
    from anpr2mqtt.settings import (
        CameraSettings,
        DVLASettings,
        EventSettings,
        FrigateSettings,
        ImageSettings,
        OCRSettings,
        TrackerSettings,
    )

    event_config = EventSettings(
        camera="drive",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VEHICLE_DETECTION)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.cameras = [CameraSettings(name="drive", linked_cameras={"frigate": "driveway_lpr"})]
    mock_settings.frigate = FrigateSettings(enabled=True)
    mock_settings.ocr = OCRSettings()
    mock_settings.image = ImageSettings()
    mock_settings.dvla = DVLASettings()
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path)
    mock_settings.homeassistant.image_entity = False
    mock_settings.homeassistant.camera_entity = False

    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=Mock()),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
        patch("anpr2mqtt.app.FrigateHandler") as frigate_handler,
    ):
        main_loop()

    camera_configs = frigate_handler.call_args.kwargs["camera_configs"]
    assert list(camera_configs) == ["driveway_lpr"]
    assert camera_configs["driveway_lpr"][1].name == "drive"
    assert camera_configs["driveway_lpr"][1].linked_cameras == {"frigate": "driveway_lpr"}


def test_main_loop_with_event_no_matching_camera(tmp_path: Path) -> None:
    """Event with camera not in cameras list creates a default CameraSettings."""
    from anpr2mqtt.settings import DVLASettings, EventSettings, ImageSettings, OCRSettings, TrackerSettings

    event_config = EventSettings(
        camera="unknown_cam",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VD)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.cameras = []
    mock_settings.ocr = OCRSettings()
    mock_settings.image = ImageSettings()
    mock_settings.dvla = DVLASettings()
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path)
    mock_settings.homeassistant.image_entity = False
    mock_settings.homeassistant.camera_entity = False

    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.schedule.assert_called_once()


def test_main_loop_observer_exception() -> None:
    """main_loop handles exception in observer loop gracefully."""
    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.side_effect = RuntimeError("observer error")

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.stop.assert_called_once()
    mock_observer.join.assert_called()


def test_main_loop_log_level_debug() -> None:
    """log_level != 'INFO' configures logging again, at that level"""
    mock_settings = _make_mock_settings()
    mock_settings.log_level = "DEBUG"
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
        patch("anpr2mqtt.app.configure_logging") as mock_configure,
    ):
        main_loop()

    mock_configure.assert_called_with(logging.DEBUG)


def test_main_loop_with_targets() -> None:
    """Non-empty targets dict triggers the targets log loop (line 60)."""
    from anpr2mqtt.settings import TargetSettings

    mock_settings = _make_mock_settings()
    mock_settings.targets = {
        "plate": TargetSettings(groups=[TargetGroup(name="known", members=[Target(id="AB12CDE", description="Alice")])])
    }
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.start.assert_called_once()


def test_main_loop_observer_setup_fails() -> None:
    """Observer() raises → sys.exit(-400) (lines 105-107)."""
    mock_settings = _make_mock_settings()
    mock_client = Mock()

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", side_effect=RuntimeError("no inotify")),
        pytest.raises(SystemExit) as exc_info,
    ):
        main_loop()

    assert exc_info.value.code == -400


def test_main_loop_observer_loop_enters_body() -> None:
    """is_alive returns True then False → observer.join(1) is called (line 159)."""
    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.side_effect = [True, False]

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.join.assert_any_call(1)


def test_main_loop_camera_name_mismatch(tmp_path: Path) -> None:
    """Camera list contains a non-matching name → falls through to CameraSettings default (line 113->112)."""
    from anpr2mqtt.settings import (
        CameraSettings,
        DVLASettings,
        EventSettings,
        ImageSettings,
        OCRSettings,
        TrackerSettings,
    )

    event_config = EventSettings(
        camera="target_cam",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VD)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.cameras = [CameraSettings(name="other_cam")]  # name mismatch
    mock_settings.ocr = OCRSettings()
    mock_settings.image = ImageSettings()
    mock_settings.dvla = DVLASettings()
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path)
    mock_settings.homeassistant.image_entity = False
    mock_settings.homeassistant.camera_entity = False

    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        main_loop()

    mock_observer.schedule.assert_called_once()


def test_main_loop_event_handler_setup_exception(tmp_path: Path) -> None:
    """Exception during event handler setup is caught and logged (lines 145-146)."""
    from anpr2mqtt.settings import DVLASettings, EventSettings, ImageSettings, OCRSettings, TrackerSettings

    event_config = EventSettings(
        camera="cam1",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VD)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    mock_settings = _make_mock_settings(events=[event_config])
    mock_settings.ocr = OCRSettings()
    mock_settings.image = ImageSettings()
    mock_settings.dvla = DVLASettings()
    mock_settings.tracker = TrackerSettings(data_dir=tmp_path)

    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client),
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
        patch("anpr2mqtt.app.EventHandler", side_effect=RuntimeError("handler boom")),
    ):
        main_loop()  # should not raise; exception is caught per-event

    mock_observer.start.assert_called_once()


def test_on_connect_resubscribes_tracked_topics() -> None:
    client = Mock()
    userdata = {
        "availability_topic": "anpr2mqtt/availability",
        "subscriptions": ["homeassistant/status", "frigate/events"],
    }
    on_connect(client, userdata, Mock(), _make_rc("Success", eq_zero=True))
    assert [c.args[0] for c in client.subscribe.call_args_list] == ["homeassistant/status", "frigate/events"]


def test_on_connect_failure_does_not_resubscribe() -> None:
    client = Mock()
    on_connect(client, {"subscriptions": ["homeassistant/status"]}, Mock(), _make_rc("Refused", eq_zero=False))
    client.subscribe.assert_not_called()


def test_main_loop_tracks_subscriptions_for_reconnect() -> None:
    mock_settings = _make_mock_settings()
    mock_client = Mock()
    mock_observer = Mock()
    mock_observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=mock_settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=mock_client) as client_cls,
        patch("anpr2mqtt.app.Observer", return_value=mock_observer),
    ):
        userdata: dict = {}
        mock_client.user_data_get.side_effect = lambda: userdata
        client_cls.side_effect = lambda **kw: userdata.update(kw["userdata"]) or mock_client
        main_loop()

    assert userdata["subscriptions"] == ["homeassistant/status"]


@pytest.mark.parametrize(("verify_on_startup", "ocr_field_ids", "called"), [
    (True, ["hik_direction"], True),
    (False, ["hik_direction"], False),
    (True, [], False),
])  # fmt: skip
def test_main_loop_verifies_ocr_only_when_used(
    tmp_path: Path, verify_on_startup: bool, ocr_field_ids: list[str], called: bool
) -> None:
    event_config = EventSettings(
        camera="cam1",
        event="anpr",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VEHICLE_DETECTION)\.(?P<ext>jpg)"),
        ocr_field_ids=ocr_field_ids,
    )
    settings = _make_mock_settings(events=[event_config])
    settings.cameras = [CameraSettings(name="cam1")]
    settings.ocr = OCRSettings(verify_on_startup=verify_on_startup)
    settings.image = ImageSettings()
    settings.dvla = DVLASettings()
    settings.tracker = TrackerSettings(data_dir=tmp_path)
    observer = Mock()
    observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=Mock()),
        patch("anpr2mqtt.app.Observer", return_value=observer),
        patch("anpr2mqtt.app.verify_ocr") as verify,
    ):
        main_loop()

    assert verify.called is called


def test_main_loop_publishes_plates_as_sensors_and_others_as_events(tmp_path: Path) -> None:
    plate = EventSettings(camera="cam1", event="anpr", watch_path=tmp_path, ocr_field_ids=[])
    scene = EventSettings(
        camera="cam1",
        event="scene_change",
        target_type="scene_change",
        watch_path=tmp_path,
        image_name_re=re.compile(r"(?P<dt>[0-9]{17})_(?P<event>SCENE_CHANGE_DETECTION)\.(?P<ext>jpg)"),
        ocr_field_ids=[],
    )
    settings = _make_mock_settings(events=[scene, plate])
    settings.cameras = [CameraSettings(name="cam1")]
    settings.ocr = OCRSettings(verify_on_startup=False)
    settings.image = ImageSettings()
    settings.dvla = DVLASettings()
    settings.tracker = TrackerSettings(data_dir=tmp_path)
    client = Mock()
    observer = Mock()
    observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=client),
        patch("anpr2mqtt.app.Observer", return_value=observer),
    ):
        main_loop()

    topics = [c.args[0] for c in client.publish.call_args_list]
    assert "homeassistant/sensor/cam1/anpr/config" in topics
    assert "homeassistant/event/cam1/scene_change/config" in topics
    assert "homeassistant/event/cam1/anpr/config" not in topics
    removed = [c for c in client.publish.call_args_list if c.args[0] == "homeassistant/sensor/cam1/scene_change/config"]
    assert [c.kwargs["payload"] for c in removed] == [""], "an old sensor for the scene event is removed, not made"


@pytest.mark.parametrize("event_fails", [False, True])
def test_main_loop_sweeps_stale_entities_only_if_all_events_started(tmp_path: Path, event_fails: bool) -> None:
    settings = _make_mock_settings(events=[EventSettings(camera="cam1", target_type="plate", watch_path=tmp_path)])
    settings.cameras = [CameraSettings(name="cam1")]
    settings.ocr = OCRSettings(verify_on_startup=False)
    settings.image = ImageSettings()
    settings.dvla = DVLASettings()
    settings.tracker = TrackerSettings(data_dir=tmp_path)
    observer = Mock()
    observer.is_alive.return_value = False

    with (
        patch("anpr2mqtt.app.Settings", return_value=settings),
        patch("anpr2mqtt.app.mqtt.Client", return_value=Mock()),
        patch("anpr2mqtt.app.Observer", return_value=observer),
        patch("anpr2mqtt.app.EventHandler", side_effect=RuntimeError("boom") if event_fails else None),
        patch("anpr2mqtt.app.threading.Thread") as thread,
    ):
        main_loop()

    sweeps = [c for c in thread.call_args_list if c.kwargs.get("name") == "hass-sweep"]
    assert len(sweeps) == (0 if event_fails else 1)


@pytest.mark.parametrize("container", [False, True])
def test_run_with_invalid_settings_exits_with_failure(monkeypatch: pytest.MonkeyPatch, container: bool) -> None:
    monkeypatch.setattr("sys.argv", ["anpr2mqtt"])
    monkeypatch.setenv("LOG_LEVEL", "debug")
    with (
        patch("anpr2mqtt.app.in_container", return_value=container),
        patch("anpr2mqtt.app.wait_for_config_change") as wait,
        pytest.raises(SystemExit) as exited,
    ):
        run()
    assert exited.value.code == SETTINGS_EXIT_CODE
    assert wait.called is container, "waits only in a container, where a restart policy would loop"


def test_wait_for_config_change_returns_when_file_changes(tmp_path: Path) -> None:
    import threading

    config = tmp_path / "anpr2mqtt.yaml"
    config.write_text("log_level: debug\n")
    threading.Timer(0.1, lambda: config.write_text("log_level: DEBUG\n")).start()
    with capture_logs() as logs:
        wait_for_config_change(config, poll_seconds=0.02)
    assert any("changed, exiting" in entry["event"] for entry in logs)


def test_wait_for_config_change_returns_when_created(tmp_path: Path) -> None:
    import threading

    config = tmp_path / "anpr2mqtt.yaml"
    threading.Timer(0.1, lambda: config.write_text("mqtt: {}\n")).start()
    wait_for_config_change(config, poll_seconds=0.02)
    assert config.exists()


def test_wait_for_config_change_returns_on_sigterm(tmp_path: Path) -> None:
    import os
    import signal
    import threading

    previous = signal.getsignal(signal.SIGTERM)
    try:
        threading.Timer(0.1, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
        with capture_logs() as logs:
            wait_for_config_change(tmp_path / "absent.yaml", poll_seconds=0.02)
        assert not any("changed, exiting" in entry["event"] for entry in logs)
    finally:
        signal.signal(signal.SIGTERM, previous)
