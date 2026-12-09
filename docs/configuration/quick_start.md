---
title: Quick Start
icon: material/rocket-launch
description: Quickly install and get operational
---

# Quick Start

Build and run with Docker or Podman, example [docker-compose.yaml](../examples/docker_compose.md) provided.

An `anpr2mqtt.yaml` file is optional, see an [example](../examples/config_minimal.md) for a basic working one. Alternatively, provide the config from environment variables, for example in a docker-compose directly or via an `.env` file.

## Instant Tryout

(Note the double underscore for the environment variables, this is a Pydantic feature.)

Replace the MQTT values below for your own host, user and password values. If the broker isn't on port 1883, also add a `MQTT__PORT=` value.

```bash
docker run --rm -e MQTT__HOST=192.168.1.10 -e MQTT__USER=mylogin -e MQTT__PASS=mysecret ghcr.io/rhizomatics/anpr2mqtt
```

A container doesn't see your shell's environment variables: each `-e` passes one in, taking its value from the shell (`-e=MQTT__HOST`) or directly (`-e=MQTT__HOST=192.168.1.1`).

The broker's address is as the container sees it, so `127.0.0.1` would be the container itself: use the server's address, or add `--network host` to `docker run` when the broker runs on the same machine.

