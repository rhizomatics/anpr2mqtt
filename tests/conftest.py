import os
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from anpr2mqtt.event_handler import EventHandler
from anpr2mqtt.hass import HomeAssistantPublisher
from anpr2mqtt.settings import (
    CameraSettings,
    DimensionSettings,
    DVLASettings,
    EventSettings,
    HomeAssistantSettings,
    ImageSettings,
    OCRFieldSettings,
    OCRSettings,
    TargetSettings,
    TrackerSettings,
)
from anpr2mqtt.tracker import Tracker


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--runslow", action="store_true", default=False, help="run slow tests")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "slow: mark test as slow to run")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_slow = pytest.mark.skip(reason="need --runslow option to run")
    for item in items:
        if "slow" in item.keywords and not config.getoption("--runslow"):
            item.add_marker(skip_slow)


@pytest.fixture(scope="session", autouse=True)
def set_tz_env_variable() -> None:
    os.environ["TZ"] = "UTC"


@pytest.fixture
def tracker(tmp_path: Path) -> Tracker:
    return Tracker(
        target_type="testing", tracker_config=TrackerSettings(data_dir=tmp_path), target_config=TargetSettings()
    )


@pytest.fixture
def event_handler(tracker: Tracker) -> EventHandler:
    return EventHandler(
        HomeAssistantPublisher(Mock(), HomeAssistantSettings(status_topic="status_test_topic")),
        state_topic="test/topic",
        image_topic="test/images",
        dvla_config=DVLASettings(),
        camera=CameraSettings(name="test_cam"),
        image_config=ImageSettings(),
        tracker=tracker,
        ocr_config=OCRSettings(
            fields={
                "test_direction": OCRFieldSettings(
                    label="vehicle_direction", invert=True, crop=DimensionSettings(x=850, y=0, h=30, w=650)
                )
            }
        ),
        event_config=EventSettings(
            camera="test_cam",
            event="unit_testing",
            image_url_base="http://127.0.0.1/images",
            image_name_re=re.compile(
                r"(?P<dt>[0-9]{17})_(?P<target>[A-Z0-9]+)_(?P<event>VEHICLE_DETECTION)\.(?P<ext>jpg|png|gif|jpeg)"
            ),
            watch_path=Path("/fixtures"),
            ocr_field_ids=["test_direction"],
        ),
    )
