<!-- hq:begin -->
<!-- Generated in rhizomatics/hq (lines/mqtt/agents.md) and copied in by sync-admin: change it there, never here. -->

This repo is a Rhizomatics product on the [MQTT line](https://hq.rhizomatics.org.uk/lines/mqtt/), run from [Rhizomatics
HQ](https://hq.rhizomatics.org.uk/). HQ's policies are the rules here, and this file adds only what is particular to the
repo. Read the policies a task touches before starting it:

- [Development](https://hq.rhizomatics.org.uk/policies/development/): How a change to a product is made and checked:
  recorded decisions first, tests, a running instance, the standard commands.
- [Design](https://hq.rhizomatics.org.uk/policies/design/): RFCs, design principles and roadmaps in each product repo's
  `docs/`, where decisions are written down, and pull requests checked against them.
- [Agent instructions](https://hq.rhizomatics.org.uk/policies/agent_instructions/): One AGENTS.md at each repo's root:
  HQ's block, then only what is particular to the repo. No CLAUDE.md, symlinks or copied agents.
- See also [every policy](https://hq.rhizomatics.org.uk/policies/).

Standard commands ([Development](https://hq.rhizomatics.org.uk/policies/development/#standard-commands)); below, this
file lists any that differ:

- Install, as CI does: `uv sync --all-extras --dev`
- Run the tests: `uv run pytest`
- Lint and fix: `uv run ruff check --fix`
- Format: `uv run ruff format`
- Type check: `uv run mypy <package>`, `uv run ty check`
- Spell check: `uv run codespell`
- Every pre-commit hook on staged files: `prek run`
- Build the docs without a server: `uv run --group docs properdocs build`
- Check each integration module's coverage, after the tests (Home Assistant components): `mise run coverage-modules`
- Refresh dependencies and tools: `mise run refresh`

<!-- hq:end -->

## anpr2mqtt

A Python service, on PyPI and as a Docker image on GHCR, that watches a directory for the images a CCTV camera
uploads (FTP, NAS, ...) on number plate and other events, reads fields from them with OCR, can look vehicles up with
the DVLA API, and publishes the event and the image over MQTT for Home Assistant (MQTT discovery) or any other
consumer. It can also take events from Frigate over MQTT.

- The example configs in `examples/` are checked by `tests/test_example_configs.py`: keep them valid when settings
  change.
- Tests need no camera, broker or network, and `fixtures/` holds sample camera images. `tests/test_tools.py` runs
  `anprtools` against them and needs the tesseract binary, which `mise install` provides (CI installs
  `tesseract-ocr-eng`): without it those tests fail rather than skip. `tests/test_docker.py` (marker `docker`) builds
  the image and runs it against Mosquitto, and is skipped when there's no Docker daemon.
- `uv run anprtools --help`: the diagnostic tools (OCR check, DVLA lookup, healthcheck).
