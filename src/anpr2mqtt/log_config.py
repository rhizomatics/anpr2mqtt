"""Logging setup shared by the service and the anprtools CLI"""

import os
import sys

import structlog


def configure_logging(level: int | str) -> None:
    """Log to the console as structlog does by default, but with tracebacks that leave out local variables

    structlog's default renderer shows each frame's locals, which would put the settings, MQTT password and DVLA
    API key included, into the log of any error with a traceback.
    """
    colors: bool = "FORCE_COLOR" in os.environ or (
        "NO_COLOR" not in os.environ and sys.stdout is not None and sys.stdout.isatty()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.dev.set_exc_info,
            structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S", utc=False),
            structlog.dev.ConsoleRenderer(
                colors=colors,
                exception_formatter=structlog.dev.RichTracebackFormatter(show_locals=False),
            ),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
    )
