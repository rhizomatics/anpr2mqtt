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
| `MQTT__USER`                  | MQTT username | - |
| `MQTT__PASS`                  | MQTT password | - |
| `LOG_LEVEL`                   | Python logging level | INFO |
| `DVLA__API_KEY`               | API Key for Gov API Lookup | - |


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
be left present as record of last known vehicle. This behavior can be changed ( to switch off auto clear,
or change the time lag, or also clear image ) using the `autoclear` configuration for each event.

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
