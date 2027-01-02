---
title: Quick Start
icon: material/rocket-launch
description: Quickly install and get operational
---

# Quick Start

Run with Docker or Podman, using the published image `ghcr.io/rhizomatics/anpr2mqtt`.

1. Set the camera to upload an image by ftp, or to a NAS, on each plate detection, with the time and plate in the file
   name, as in [Camera Configuration](../usage/camera.md)
2. Make a directory for the container, with `config` and `data` directories in it
3. Put an `anpr2mqtt.yaml` in `config`, with an `events` entry whose `watch_path` is the upload directory as the
   container sees it, and your MQTT login, starting from the [minimal example](../examples/config_minimal.md)
4. Copy the [docker-compose.yaml](../examples/docker_compose.md), changing the upload directory's volume to match
   `watch_path`, and start it with `docker compose up -d`
5. In Home Assistant, with the [MQTT integration](../usage/homeassistant.md#configuration) set up, look for
   `sensor.anpr_driveway`, or the camera name you used

Without an `events` entry, nothing is watched. The MQTT settings can come from environment variables instead, in the
compose file or an [`.env` file](../examples/env.md).

## Instant Tryout

To check the MQTT connection, before setting up any events:

(Note the double underscore for the environment variables, this is a Pydantic feature.)

Replace the MQTT values below for your own host, user and password values. If the broker isn't on port 1883, also add a `MQTT__PORT=` value.

```bash
docker run --rm -e MQTT__HOST=192.168.1.10 -e MQTT__USER=mylogin -e MQTT__PASS=mysecret ghcr.io/rhizomatics/anpr2mqtt
```

A container doesn't see your shell's environment variables: each `-e` passes one in, taking its value from the shell (`-e=MQTT__HOST`) or directly (`-e=MQTT__HOST=192.168.1.1`).

The broker's address is as the container sees it, so `127.0.0.1` would be the container itself: use the server's address, or add `--network host` to `docker run` when the broker runs on the same machine.

