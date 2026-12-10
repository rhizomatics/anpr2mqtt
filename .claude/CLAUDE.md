# CLAUDE.md

Guidance for coding agents working in this repository. `AGENTS.md` is a link to this file.

## Project Context

ANPR2MQTT is a Python service, published to PyPI and as a Docker image on GHCR, that watches a
directory for images a CCTV camera uploads (FTP, NAS, ...) on number plate or other events, reads
fields from them with OCR, optionally looks up vehicles with the DVLA API, and publishes the event
and the image over MQTT for Home Assistant (MQTT discovery) or any other MQTT consumer. It can also
take events from Frigate over MQTT.

The project uses Ruff for formatting and linting, uv for dependency management, mypy and ty for type
checking, pytest for testing, codespell for spell checking and bandit for security lint.

Documentation uses properdocs with the MaterialX theme and is published to GitHub Pages at
anpr2mqtt.rhizomatics.org.uk. The example configs in `examples/` are checked by
`tests/test_example_configs.py`, so keep them valid when changing settings.

## Layout

- `src/anpr2mqtt/app.py`, `settings.py` - service entry point and the pydantic configuration.
- `src/anpr2mqtt/event_handler.py`, `upload_handler.py`, `frigate_handler.py` - camera image events,
  upload counting and Frigate events; `handler_common.py` is shared between them.
- `src/anpr2mqtt/normalizers.py`, `tracker.py`, `api_client.py` - plate clean-up and fuzzy
  matching, sighting history, and the DVLA client.
- `src/anpr2mqtt/hass.py` - Home Assistant MQTT discovery payloads.
- `src/anpr2mqtt/tools.py` - the `anprtools` CLI (OCR check, DVLA lookup, healthcheck).

## Testing

Tests need no camera, MQTT broker or network: paho and HTTP calls are mocked, and `fixtures/` holds
sample camera images. Most OCR tests mock pytesseract, but `tests/test_tools.py` runs `anprtools`
against the fixtures and needs the tesseract binary: `mise install` provides it, CI installs
`tesseract-ocr-eng` from apt, and without it those tests fail rather than skip.
`tests/test_docker.py` (marker `docker`) builds the image and runs it against Mosquitto, and is
skipped when there is no Docker daemon.

## Project Commands

- `uv sync --all-extras --dev` - install, as CI does
- `uv run pytest tests` - run tests
- `uv run ruff check --fix` - lint and auto-fix
- `uv run ruff format` - format code
- `uv run mypy src` - type check
- `ty check` - type check with ty (installed by `mise install`)
- `uv run anprtools --help` - the diagnostic tools
- `prek run` - check all staged files
- `uv run --group docs properdocs build` - build the documentation without starting a server
