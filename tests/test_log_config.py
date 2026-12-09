import logging

import pytest
import structlog

from anpr2mqtt.log_config import configure_logging


@pytest.fixture(autouse=True)
def _reset_structlog() -> object:
    yield
    structlog.reset_defaults()


def _fail(password: str) -> None:
    raise RuntimeError(f"broker gone, password of {len(password)} characters")


def test_traceback_leaves_out_local_variables(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(logging.INFO)
    log = structlog.get_logger()
    secret = "-".join(["s3cret", "value"])  # built here, so rich showing this source line doesn't show it
    try:
        _fail(password=secret)
    except RuntimeError:
        log.error("Failed", exc_info=True)

    output = capsys.readouterr().out
    assert "RuntimeError" in output
    assert "broker gone" in output
    assert secret not in output


def test_level_filters_lower_levels(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(logging.WARNING)
    log = structlog.get_logger()
    log.info("quiet")
    log.warning("loud")

    output = capsys.readouterr().out
    assert "quiet" not in output
    assert "loud" in output
