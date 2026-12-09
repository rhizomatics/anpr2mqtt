---
title: Quick Start
icon: material/rocket-launch
description: Quickly install and get operational
---

# Quick Start

Build and run with Docker or Podman, example [docker-compose.yaml](../examples/docker_compose.md) provided.

## Instant Tryout

(Note the double underscore for the environment variables, this is a Pydantic feature.)

```
export MQTT__HOST=127.0.0.1
export MQTT__USER=mylogin
export MQTT__PASS=mysecret
docker run ghcr.io/rhizomatics/anpr2mqtt
```