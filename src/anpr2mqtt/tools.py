import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import structlog
from PIL import Image
from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    CliApp,
    CliPositionalArg,
    CliSubCommand,
    SettingsConfigDict,
)

from anpr2mqtt.api_client import DVLAClient
from anpr2mqtt.event_handler import examine_file, scan_ocr_fields
from anpr2mqtt.heartbeat import DEFAULT_MAX_AGE, heartbeat_age, heartbeat_path
from anpr2mqtt.settings import DVLASettings, EventSettings, OCRFieldSettings, OCRSettings

if TYPE_CHECKING:
    from anpr2mqtt.const import ImageInfo

log = structlog.get_logger()


class OCRTool(BaseModel):
    event: EventSettings | None = EventSettings()
    ocr: OCRFieldSettings | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    image_file: CliPositionalArg[str]

    def cli_cmd(self) -> None:
        structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(self.log_level))

        image_path: Path = self.event.watch_path if self.event is not None else Path()
        image: Image.Image | None = Image.open(image_path / self.image_file)
        if self.ocr is not None:
            ocr_settings: OCRSettings = OCRSettings(fields={"hik_direction": self.ocr})
        else:
            ocr_settings = OCRSettings()
        log.debug("ocr_files: ocr_settings->%s", ocr_settings)
        if image and self.event:
            print(scan_ocr_fields(image, self.event, ocr_settings))  # ruff: ignore[print]
        else:
            print("Image can't be loaded")  # ruff: ignore[print]


class ListTool(BaseModel):
    event: EventSettings = EventSettings()
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    def cli_cmd(self) -> None:
        structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(self.log_level))
        log.info(f"list_dir: {self.event.event} from {self.event.watch_path.resolve()}")
        for p in self.event.watch_path.iterdir():
            results: ImageInfo | None = examine_file(p, self.event.image_name_re, require_target=self.event.has_target)
            if results is not None:
                label: str | None = results.target if self.event.has_target else results.event
                print(f"{label}: timestamp={results.timestamp},ext={results.ext}")  # ruff: ignore[print]


class DVLATool(BaseModel):
    dvla: DVLASettings = DVLASettings()
    test: bool = Field(default=False, description="Use DVLA UAT environment")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    registration: CliPositionalArg[str]

    def cli_cmd(self) -> None:
        structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(self.log_level))
        if not self.dvla.api_key:
            print("Error: DVLA API key required (--dvla.api_key or DVLA__API_KEY env var)")  # ruff: ignore[print]
            return
        print(  # ruff: ignore[print]
            "Caching for {} at {}".format(
                self.dvla.cache_ttl, "in memory" if not self.dvla.cache_dir else self.dvla.cache_dir
            )
        )
        client = DVLAClient(
            api_key=self.dvla.api_key,
            cache_type=self.dvla.cache_type,
            cache_dir=self.dvla.cache_dir,
            cache_ttl=self.dvla.cache_ttl,
            test=self.test,
        )
        result: dict[str, Any] = client.lookup(self.registration.upper())
        print(json.dumps(result, indent=2))  # ruff: ignore[print]


class HealthcheckTool(BaseModel):
    max_age: int = Field(default=DEFAULT_MAX_AGE, description="Seconds since the last heartbeat before failing")

    def cli_cmd(self) -> None:
        age: float | None = heartbeat_age()
        if age is None:
            print(f"UNHEALTHY: no heartbeat at {heartbeat_path()}")  # ruff: ignore[print]
            sys.exit(1)
        if age > self.max_age:
            print(f"UNHEALTHY: heartbeat is {age:.0f}s old (limit {self.max_age}s)")  # ruff: ignore[print]
            sys.exit(1)
        print(f"HEALTHY: heartbeat is {age:.0f}s old")  # ruff: ignore[print]


class Tools(BaseSettings, cli_parse_args=True, cli_exit_on_error=True):
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_ignore_empty=True,
        cli_avoid_json=True,
    )
    ocr_file: CliSubCommand[OCRTool]
    list_dir: CliSubCommand[ListTool]
    dvla_lookup: CliSubCommand[DVLATool]
    healthcheck: CliSubCommand[HealthcheckTool]

    def cli_cmd(self) -> None:
        CliApp.run_subcommand(self)


def tools() -> None:
    CliApp.run(model_cls=Tools)
