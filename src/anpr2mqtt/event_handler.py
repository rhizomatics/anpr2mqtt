import datetime as dt
import re
from importlib.resources import files
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any

import PIL.ImageOps
import pytesseract
import structlog
import tzlocal
from PIL import Image
from watchdog.events import DirCreatedEvent, FileClosedEvent, FileCreatedEvent, RegexMatchingEventHandler

from anpr2mqtt.const import ImageInfo
from anpr2mqtt.handler_common import AutoclearTimer, CameraGatekeeper, build_dvla_client, correct_against_good_read
from anpr2mqtt.hass import HomeAssistantPublisher
from anpr2mqtt.settings import (
    TARGET_TYPE_PLATE,
    CameraSettings,
    DVLASettings,
    EventSettings,
    ImageSettings,
    OCRFieldSettings,
    OCRSettings,
    hik_direction_field,
)
from anpr2mqtt.tracker import Sighting, Tracker

if TYPE_CHECKING:
    from anpr2mqtt.api_client import APIClient

log = structlog.get_logger()


class EventHandler(RegexMatchingEventHandler):
    def __init__(
        self,
        publisher: HomeAssistantPublisher,
        state_topic: str,
        image_topic: str,
        event_config: EventSettings,
        camera: CameraSettings,
        ocr_config: OCRSettings,
        image_config: ImageSettings,
        dvla_config: DVLASettings,
        tracker: Tracker,
        mqtt_topic_root: str = "anpr2mqtt",
        secondary_image_topic: str | None = None,
        event_topic: str | None = None,
    ) -> None:
        fqre = f"{event_config.watch_path.resolve() / event_config.image_name_re.pattern}"
        super().__init__(regexes=[fqre], ignore_directories=True, case_sensitive=True)
        log.debug("Listening for images matching %s", fqre)
        self.publisher = publisher
        self.state_topic: str = state_topic
        self.event_config: EventSettings = event_config
        self.camera: CameraSettings = camera
        self.tracker: Tracker = tracker
        self.ocr_config: OCRSettings = ocr_config
        self.image_config: ImageSettings = image_config
        self.dvla_config: DVLASettings = dvla_config
        if event_config.image_url_base:
            log.info("Images available from web server with prefix %s", event_config.image_url_base)
        self.image_topic: str = image_topic
        self.secondary_image_topic: str | None = secondary_image_topic
        self.event_topic: str | None = event_topic
        self.mqtt_topic_root: str = mqtt_topic_root
        self.api_client: APIClient | None = build_dvla_client(dvla_config, event_config.target_type)
        if self.api_client:
            log.info(
                "Configured gov API lookup, cache type %s (%s), ttl %s",
                dvla_config.cache_type,
                dvla_config.cache_dir or "N/A",
                dvla_config.cache_ttl,
            )
        else:
            log.info("No gov API lookup configured")

        self._autoclear_timer = AutoclearTimer()
        self._camera_gate = CameraGatekeeper()
        self._last_good_plate: tuple[str, dt.datetime] | None = None
        self._last_targetless: dt.datetime | None = None

    @property
    def ignore_directories(self) -> bool:
        return True

    def on_created(self, event: DirCreatedEvent | FileCreatedEvent) -> None:
        if event.event_type != "created" or event.is_directory:
            log.debug("on_created: skipping irrelevant event: %s", event)
            return
        log.info("New file detected: %s", event.src_path)

    def on_closed(self, event: FileClosedEvent) -> None:
        if event.event_type != "closed" or event.is_directory:
            log.debug("on_closed: skipping irrelevant event: %s", event)
            return
        log.info("New complete file detected: %s", event.src_path)
        # counted whether or not it's published, since it still shows the camera is sending images
        try:
            size: int = Path(str(event.src_path)).stat().st_size
        except OSError:
            size = 0
        self.publisher.record_image(self.event_config, self.camera, size)
        posts: int = self.publisher.state_posts(self.state_topic)
        try:
            self._on_image(event)
        finally:
            if self.publisher.state_posts(self.state_topic) == posts:
                self.publisher.refresh_image_stats(self.state_topic)

    def _on_image(self, event: FileClosedEvent) -> None:

        file_path = Path(str(event.src_path))
        if file_path.stat().st_size == 0:
            log.warning("Empty image file, ignoring, at %s", file_path)
            return
        url: str | None = (
            f"{self.event_config.image_url_base}/{file_path.name!s}"
            if self.event_config.image_url_base and file_path
            else None
        )
        if not url:
            log.warning(
                "No URL available for image, URL base %s, file path name %s",
                self.event_config.image_url_base,
                file_path.name if file_path else None,
            )

        try:
            image_info: ImageInfo | None = examine_file(
                file_path, self.event_config.image_name_re, require_target=self.event_config.has_target
            )
            if image_info is not None and self._is_secondary_image(image_info):
                self._publish_secondary_image(file_path, image_info)
            elif image_info is not None and not self.event_config.has_target:
                self._publish_targetless(file_path, image_info, url)
            elif image_info is not None and image_info.target is not None:
                target_id: str = image_info.target
                log.info("Examining image for %s at %s", target_id, file_path.absolute())

                target_id = correct_against_good_read(
                    target_id,
                    self._last_good_plate,
                    self.event_config.good_read_ttl,
                    self.event_config.good_read_tolerance,
                    self.tracker.normalizer,
                )

                image: Image.Image | None = process_image(
                    file_path.absolute(),
                    image_info,
                    jpeg_opts=self.image_config.jpeg_opts,
                    png_opts=self.image_config.png_opts,
                )
                ocr_fields: dict[str, str | None] = scan_ocr_fields(image, self.event_config, self.ocr_config)

                sighting: Sighting = self.tracker.find(target_id)

                reg_info: dict[str, Any] | None = None
                if (
                    sighting.target.lookup
                    and self.api_client
                    and image_info.target
                    and self.event_config.target_type == TARGET_TYPE_PLATE
                ):
                    api_info: dict[str, Any] = self.api_client.lookup(sighting.target.id)
                    if api_info.get("success"):
                        reg_info = api_info.get("plate")
                        if sighting.target.description is None and api_info and api_info.get("description"):
                            sighting.target.description = api_info["description"]
                        self._last_good_plate = (sighting.target.id, dt.datetime.now(dt.UTC))

                time_analysis: dict[str, Any] = self.tracker.record(
                    sighting.target.id, self.event_config.target_type, image_info.timestamp
                )

                if not time_analysis.get("is_new_visit", True):
                    log.info("Skipping duplicate filesystem visit for %s (within gap window)", sighting.target.id)
                    return

                if not self._camera_gate.allow(
                    image_info.timestamp, reg_info is not None, self.tracker.tracker_config.min_visit_gap_seconds
                ):
                    log.info("Skipping cross-plate duplicate for %s (plate=%s)", self.event_config.camera, target_id)
                    return

                entity_id: str | None = sighting.target.entity_id
                if entity_id:
                    target_state_topic = f"{self.mqtt_topic_root}/targets/{self.event_config.target_type}/{entity_id}"
                    self.publisher.publish_target_state(
                        state_topic=target_state_topic,
                        description=sighting.target.description,
                        time_analysis=time_analysis,
                    )

                if sighting.ignore:
                    log.info("Skipping MQTT publication for ignored %s", sighting.target.id)
                    return

                self.publisher.post_state_message(
                    self.state_topic,
                    sighting=sighting,
                    event_config=self.event_config,
                    camera=self.camera,
                    image_info=image_info,
                    extra_info=ocr_fields,
                    time_analysis=time_analysis,
                    url=url,
                    reg_info=reg_info,
                    file_path=file_path,
                    source="filesystem",
                    event_topic=self.event_topic,
                )
                self._post_image(self.image_topic, image, image_info, file_path)
                self._schedule_autoclear()
            else:
                log.warning("No image found for %s", file_path)
                ocr_fields = scan_ocr_fields(None, self.event_config, self.ocr_config)

                self.publisher.post_state_message(
                    self.state_topic,
                    event_config=self.event_config,
                    camera=self.camera,
                    extra_info=ocr_fields,
                    sighting=None,
                    url=url,
                    file_path=file_path,
                    source="filesystem",
                )
                self._schedule_autoclear()

        except Exception as e:
            log.error("Failed to parse file event %s: %s", event, e, exc_info=1)
            self.publisher.post_state_message(
                self.state_topic,
                event_config=self.event_config,
                camera=self.camera,
                sighting=None,
                error=str(e),
                file_path=file_path,
            )

    def _is_secondary_image(self, image_info: ImageInfo) -> bool:
        secondary: str | None = self.event_config.secondary_image_event
        return secondary is not None and image_info.event == secondary

    def _publish_secondary_image(self, file_path: Path, image_info: ImageInfo) -> None:
        """Second image of a capture, such as a face's full scene, updates its own image entity without a new event"""
        if not self.secondary_image_topic:
            log.debug("No secondary image entity, ignoring %s", file_path)
            return
        log.info("Publishing %s image from %s", image_info.event, file_path.absolute())
        image: Image.Image | None = process_image(
            file_path.absolute(), image_info, jpeg_opts=self.image_config.jpeg_opts, png_opts=self.image_config.png_opts
        )
        self._post_image(self.secondary_image_topic, image, image_info, file_path)

    def _publish_targetless(self, file_path: Path, image_info: ImageInfo, url: str | None) -> None:
        """Something was seen, such as a face, with nothing in the image name to look up, track or correct"""
        if not self._targetless_gap_passed(image_info.timestamp):
            log.info(
                "Skipping %s within %ss of the last, at %s",
                image_info.event or self.event_config.event,
                self.event_config.min_event_gap_seconds,
                file_path,
            )
            return
        log.info("Examining %s image at %s", image_info.event or self.event_config.event, file_path.absolute())
        image: Image.Image | None = process_image(
            file_path.absolute(), image_info, jpeg_opts=self.image_config.jpeg_opts, png_opts=self.image_config.png_opts
        )
        ocr_fields: dict[str, str | None] = scan_ocr_fields(image, self.event_config, self.ocr_config)
        self.publisher.post_state_message(
            self.state_topic,
            sighting=None,
            event_config=self.event_config,
            camera=self.camera,
            image_info=image_info,
            extra_info=ocr_fields,
            url=url,
            file_path=file_path,
            source="filesystem",
            event_topic=self.event_topic,
        )
        self._post_image(self.image_topic, image, image_info, file_path)
        self._schedule_autoclear()

    def _targetless_gap_passed(self, event_time: dt.datetime) -> bool:
        """With nothing to tell sightings apart, such as two images of the same face, only time can"""
        gap: int = self.event_config.min_event_gap_seconds
        last: dt.datetime | None = self._last_targetless
        if gap > 0 and last is not None and 0 <= (event_time - last).total_seconds() < gap:
            return False
        self._last_targetless = event_time
        return True

    def _post_image(self, topic: str, image: Image.Image | None, image_info: ImageInfo, file_path: Path) -> None:
        if not image:
            return
        img_format: str | None = image_info.ext.upper() if image_info.ext else None
        img_format = "JPEG" if img_format == "JPG" else img_format
        if img_format:
            self.publisher.post_image_message(topic, image, img_format)
        else:
            log.warning("Unknown image format for %s", file_path)

    def _schedule_autoclear(self) -> None:
        self._autoclear_timer.schedule(
            self.event_config,
            self._do_autoclear,
            f"{self.event_config.event}/{self.event_config.camera}",
        )

    def _do_autoclear(self) -> None:
        autoclear = self.event_config.autoclear
        log.info("Autoclear firing for %s/%s", self.event_config.event, self.event_config.camera)
        if autoclear.state:
            self.publisher.post_state_message(
                self.state_topic, sighting=None, event_config=self.event_config, camera=self.camera
            )
        if autoclear.image:
            self.publisher.post_image_message(self.image_topic, image=None)
            if self.secondary_image_topic:
                self.publisher.post_image_message(self.secondary_image_topic, image=None)


def process_image(
    file_path: Path, image_info: ImageInfo, jpeg_opts: dict[str, Any], png_opts: dict[str, Any]
) -> Image.Image | None:
    try:
        image: Image.Image | None = Image.open(file_path.absolute())
        if image is None:
            log.error("Unable to open image at %s", file_path.absolute())
            return None
        image_format: str | None = image.format.lower() if image.format else image_info.ext
        img_args: dict[str, Any] | None = None

        if image_format in ("jpg", "jpeg") and jpeg_opts:
            img_args = jpeg_opts
        elif image_format == "png" and png_opts:
            img_args = png_opts
        else:
            log.info("Unknown image format %s, no tuning available", image_format)
        if img_args:
            log.debug("Rewriting image to process %s", img_args)
            buffer = BytesIO()
            image.save(buffer, image_format, **img_args)
            size = buffer.getbuffer().nbytes
            if image_info.size and size != image_info.size:
                log.info(
                    "Image size %s -> %s, %0.2f%% saving",
                    image_info.size,
                    size,
                    (image_info.size / (image_info.size - size)) * 100,
                )
                image_info.size = size
            image = Image.open(buffer)
            log.debug("Resaved image with %s", img_args)
        return image
    except Exception as e:
        log.warn("Unable to load image at %s: %s", file_path, e)
        return None


def examine_file(file_path: Path, image_name_re: re.Pattern[str], require_target: bool = True) -> ImageInfo | None:
    try:
        match = re.match(image_name_re, file_path.name)
        if match:
            groups = match.groupdict()
            size: int = file_path.stat().st_size
            raw_date = match.group("dt")
            year, month, day = map(int, (raw_date[:4], raw_date[4:6], raw_date[6:8]))
            hours, minutes, seconds, milliseconds = map(
                int, (raw_date[8:10], raw_date[10:12], raw_date[12:14], raw_date[14:17])
            )
            timestamp = dt.datetime(
                year, month, day, hours, minutes, seconds, milliseconds * 1000, tzinfo=tzlocal.get_localzone()
            )
            file_ext: str | None = groups.get("ext")
            event: str | None = groups.get("event")
            target: str | None = groups.get("target")
            if target is None and require_target:
                log.warning("No target found for match: %s", groups)
                return None
            if file_ext is None:
                file_parts = file_path.name.rsplit(".", 1)
                if file_parts:
                    file_ext = file_parts[0]
            return ImageInfo(target=target, event=event, timestamp=timestamp, ext=file_ext, size=size)
    except Exception as e:
        log.warning("Unable to parse %s: %s", file_path, e)
    return None


def scan_ocr_fields(
    image: Image.Image | None, event_config: EventSettings, ocr_config: OCRSettings
) -> dict[str, str | None]:
    ocr_field_defs: list[OCRFieldSettings] = [
        ocr_config.fields[k] for k in event_config.ocr_field_ids if k in ocr_config.fields
    ]
    results: dict[str, str | None] = {f.label: "Unknown" for f in ocr_field_defs}
    log.debug("OCR default values: %s", results)

    if image is None:
        log.debug("OCR Empty image")
        return results
    if not ocr_field_defs:
        log.debug("OCR No fields to scan")
        return results

    try:
        width, height = image.size
    except Exception as e:
        log.error("OCR fail loading image:%s", e)
        results["IMAGE_ERROR"] = str(e)
        return results

    """
    The Python Imaging Library uses a Cartesian pixel coordinate system, with (0,0) in the upper left corner.
    Note that the coordinates refer to the implied pixel corners; the centre of a pixel addressed as (0, 0)
    actually lies at (0.5, 0.5).

    Coordinates are usually passed to the library as 2-tuples (x, y).
    Rectangles are represented as 4-tuples, (x1, y1, x2, y2), with the upper left corner given first.
    """
    for field_settings in ocr_field_defs:
        try:
            if field_settings.crop:
                x1: int = field_settings.crop.x  # top-left x
                y1: int = height - (field_settings.crop.y + field_settings.crop.h)  # top-left y [ 0 == top of image]
                x2: int = x1 + field_settings.crop.w  # bottom-right x
                y2: int = height - field_settings.crop.y  # bottom-right y [ 0 == top of image]
                log.debug("Cropping %s by %s image using PIL to %s", height, width, (x1, y1, x2, y2))
                # region = im.crop((850, height - 30, 1500, height)) "850,30,650,30"
                region: Image.Image = image.crop((x1, y1, x2, y2))
            else:
                log.debug("No image crop")
                region = image
            if field_settings.invert:
                region = PIL.ImageOps.invert(region)
            txt = pytesseract.image_to_string(region, config=r"")
            if txt:
                log.debug("Tesseract found text %s", txt)
                parsed: list[str] = txt.split(":", 1)
            else:
                log.debug("Tesseract found nothing")
                parsed = []

            if len(parsed) > 1:
                candidate: str = parsed[1].strip()
                if field_settings.correction and candidate not in field_settings.correction:
                    for correct_to, correct_patterns in field_settings.correction.items():
                        if any(re.match(pat, candidate) for pat in correct_patterns):
                            log.debug("Auto-correcting %s from %s to %s", field_settings.label, candidate, correct_to)
                            candidate = correct_to
                if candidate and field_settings.values:
                    for v in field_settings.values:
                        if candidate.upper() == v.upper() and candidate != v:
                            log.debug("OCR case correcting field %s from %s to %s", field_settings.label, candidate, v)
                            candidate = v
                if field_settings.values is None or candidate in field_settings.values:
                    results[field_settings.label] = candidate
                else:
                    log.warning("Unknown value %s for OCR field %s", candidate, field_settings.label)
                    results[field_settings.label] = "Unknown"
            else:
                log.warning("Unparsable field %s: %s", field_settings.label, txt)

        except Exception as e:
            log.error("OCR fail on image:%s", e, exc_info=1)
            results["OCR_ERROR"] = f"field:{field_settings.label}, error:{e}"

    return results


OCR_SAMPLE_IMAGE = "hik_direction_forward.png"
OCR_SAMPLE_EXPECTED = {"vehicle_direction": "Forward"}
OCR_VERIFY_HINT = (
    "If you don't need OCR, set `ocr_field_ids: []` on each event to turn it off, "
    "or `ocr.verify_on_startup: false` to skip only this check"
)


def verify_ocr() -> bool:
    """OCR a bundled sample image, to check at startup that Tesseract is installed and reads text

    Uses the built-in Hikvision direction field rather than the configured fields, so it checks the
    OCR engine works independently of camera-specific crop and correction settings.
    """
    try:
        version = pytesseract.get_tesseract_version()
    except Exception as e:
        log.error("OCR startup verification failed, Tesseract not available (%s). %s", e, OCR_VERIFY_HINT)
        return False
    with (files("anpr2mqtt") / "samples" / OCR_SAMPLE_IMAGE).open("rb") as f:
        image: Image.Image = Image.open(f)
        image.load()
    results = scan_ocr_fields(
        image,
        EventSettings(ocr_field_ids=["sample"]),
        OCRSettings(fields={"sample": hik_direction_field()}),
    )
    if results == OCR_SAMPLE_EXPECTED:
        log.info("Verified OCR using Tesseract %s on sample image, read %s", version, results)
        return True
    log.error(
        "OCR startup verification failed, expected %s from sample image but read %s. %s",
        OCR_SAMPLE_EXPECTED,
        results,
        OCR_VERIFY_HINT,
    )
    return False
