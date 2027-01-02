---
icon: material/application-settings
description: Explain the available configuration options
---
# Options

ANPR2MQTT uses [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/), which means configuration can happen in a variety of ways, and these can be combined - yaml configuration file, environment variables, Docker Secrets, built-in defaults, and `.env` file or command line arguments.

Camera names, and each event's `event`, `camera` and `target_type`, are used in MQTT topics, Home Assistant entity ids
and file names, so they must be 1 to 64 letters, digits, `_` or `-`, such as `front_door`. Anything else, such as a
space, `/`, `.`, `+` or `#`, stops `anpr2mqtt` starting, with a message saying which one. Use `description` for text to
show in Home Assistant.

### CLI Arguments

Every configuration setting can be passed as a command line argument, using dot notation for nested settings.
This is the highest-priority source and overrides all other configuration.

```bash
uvx anpr2mqtt --mqtt.host 192.168.1.10 --mqtt.port 1884 --log_level DEBUG
```

Run `uvx anpr2mqtt --help` to see all available flags, and find more information at [Debug Tools](../help/debug_tools.md)

When running outside Docker, OCR also needs the `tesseract` binary installed, e.g. `brew install tesseract` on macOS.

## Home Assistant Integration

See [Home Assistant Integration](../usage/homeassistant.md) for configuration and example notification automation.

### Environment Variables

[pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) needs double underscores for
environment variables in config sections. For example, `MQTT__HOST` means set the value `host` in the `mqtt` config section.

| Env Variable                  | Description | Default |
|-------------------------------|-------------|---------|
| `MQTT__HOST`                  | MQTT broker hostname | `localhost` |
| `MQTT__PORT`                  | MQTT broker port | `1883` |
| `MQTT__TOPIC_ROOT`            | MQTT topic for events | `anpr2mqtt` |
| `MQTT__USER`                  | MQTT username, required | - |
| `MQTT__PASS`                  | MQTT password, required | - |
| `MQTT__CLIENT_ID`             | MQTT client id, different for each `anpr2mqtt` on the same broker | `anpr2mqtt` |
| `MQTT__PROTOCOL`              | MQTT protocol version, `3.1`, `3.11` (v3.1.1) or `5` | `3.11` |
| `LOG_LEVEL`                   | Logging level, `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`, in capitals | `INFO` |
| `DVLA__API_KEY`               | API Key for Gov API Lookup | - |


## Event Settings

Each entry in `events` watches one directory for one kind of image. The [Maximal Configuration](../examples/config_maximal.md)
shows them in use.

| Setting | Description | Default |
|---------|-------------|---------|
| `camera` | Camera name, matching a `name` in `cameras` for its area and links | `driveway`, none for uploads |
| `target_type` | `plate` for ANPR, `upload` to [count files](../usage/camera.md#uploads), anything else for [other events](../usage/camera.md#other-events) | `plate` |
| `event` | Event name, used in MQTT topics and entity ids | `anpr` for plates, otherwise the `target_type` |
| `id` | For uploads only, to tell several apart | - |
| `description` | Text shown in Home Assistant | - |
| `watch_path` | Directory to watch, as the container sees it | current directory |
| `watch_tree` | Also watch subdirectories | `false` |
| `image_name_re` | Regular expression for file names, with `dt` and, for plates, `target` named groups | Hikvision ANPR file names |
| `image_url_base` | Base URL to turn a file name into a web link, with no trailing `/` | - |
| `ocr_field_ids` | [OCR](../usage/ocr.md) fields to read from each image | `[hik_direction]` for plates, otherwise none |
| `secondary_image_event` | Event name of a second image of the same capture, see [Face Capture](../usage/camera.md#face-capture) | - |
| `min_event_gap_seconds` | For events without a target, seconds before another event is published | `0` |
| `default_description` | Description when no known target matches | `Unknown vehicle` for plates, otherwise from the event name |
| `icon` | Home Assistant icon | `mdi:car-back` for plates, `mdi:folder-upload` for uploads, otherwise `mdi:cctv` |
| `region` | Region for plate corrections and normalisation | `UK` |
| `auto_match_tolerance` | Maximum [fuzzy match](#fuzzy-matching) distance to a known plate, `0` to turn off | `1` |
| `good_read_ttl` | Seconds to remember the last DVLA-confirmed plate per camera, to correct mis-reads, `0` to turn off | `60` |
| `good_read_tolerance` | Maximum distance from that plate to correct to it, `0` to turn off | `2` |
| `autoclear` | See [Auto Clear](#auto-clear) | |

## Other Settings

| Setting | Description | Default |
|---------|-------------|---------|
| `cameras` | List of cameras, each with `name`, `area` (Home Assistant area id), `live_url` and `linked_cameras` (see [Frigate](../usage/frigate.md)) | none |
| `homeassistant.discovery_topic_root` | Home Assistant MQTT discovery prefix | `homeassistant` |
| `homeassistant.status_topic` | Home Assistant birth and last will topic | `homeassistant/status` |
| `homeassistant.device_creation` | Create a device per camera | `true` |
| `homeassistant.image_entity` | Create an image entity per event | `true` |
| `homeassistant.camera_entity` | Create a camera entity per event | `true` |
| `homeassistant.remove_stale_entities` | Remove entities no longer configured, see [Removing Entities](../usage/homeassistant.md#removing-entities) | `true` |
| `tracker.data_dir` | Where sighting history and image counts are kept | `/data` |
| `tracker.min_visit_gap_seconds` | Minimum seconds between recorded visits of the same target, `0` to record every read | `0` |
| `frigate.enabled` | Listen for Frigate licence plates, see [Frigate](../usage/frigate.md) | `false` |
| `frigate.topic` | Frigate MQTT topics | `[frigate/events, frigate/tracked_object_update]` |
| `frigate.min_score` | Minimum plate recognition score, 0.0 to 1.0 | `0.7` |
| `frigate.url` | Frigate base URL, for snapshots and UI links | - |
| `frigate.cameras` | Frigate cameras to process | all |
| `dvla` | See [API](../usage/api.md) | |
| `ocr` | See [OCR](../usage/ocr.md) | |
| `targets` | Known, ignored and corrected plates, see the [Maximal Configuration](../examples/config_maximal.md) | none |

## Image Filename Format

Expected format: `YYYYMMDDHHMMSSmmm_PLATE_VEHICLE_DETECTION.jpg`

Example: `20180502174029596_A2GEO_VEHICLE_DETECTION.jpg`

Each event should say what it's for with `target_type`, `plate` for ANPR, or anything else for other events.
Leaving it out means `plate`, so older configurations still work, but any event without it becomes a plate event,
with a plate sensor, even on a camera with no ANPR.

A regular expression can be defined to match different file name formats, such as for other events,
`10.180.10.30_01_20261127071024588_SCENE_CHANGE_DETECTION.jpg`, see [Other Events](../usage/camera.md#other-events).

## Image Box Coordinates

Where cameras provide an estimated direction for the vehicle, this can be captured via OCR and
included in the response. See [OCR](../usage/ocr.md) for an explanation and examples.

## Auto Clear

By default, the state will be reset back to unavailable 5 minutes after a detection, while the image will
be left present as record of last known vehicle. This behavior can be changed ( to switch off auto clear
with `enabled: false`, change the time lag in seconds with `post_event`, or also clear the image with `image: true` )
using the `autoclear` configuration for each event.

```yaml title="configuration snippet"
- camera: shed
  target_type: plate
  watch_path: /ftp/shedcam
  autoclear:
    post_event: 360
    state: True
    image: False
```

## Corrections

The licence plate detection may mis-read or miss some of the characters of the plate. When the result is
published to MQTT, both the raw original and corrected versions are provided.

Two mechanisms help with this:

### Fuzzy Matching

The Levenshtein method is used to compare the plate against a list of known plates in the configuration, subject to a maximum distance tolerance ( number of mismatched characters ) defined by `auto_match_tolerance` for the event. If its a match for more than one, the plate with least distance is chosen.

### Regex / String Matching

Each known plate can be associated with a list of regular expressions and/or plain strings, and these will be checked for every discovered licence plate.
