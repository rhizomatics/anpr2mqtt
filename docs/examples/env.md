---
icon: material/file-key-outline
description: A .env file keeping the MQTT login out of the Docker Compose file
---

# Environment File

Example `.env` file for Docker Compose configuration to separately store the environment variables.

```bash
# Example env file for docker-compose.yaml

# docker-compose.yaml passes these to the container with env_file.
# Environment variables take priority over the same settings in anpr2mqtt.yaml

MQTT__HOST=192.168.0.1
MQTT__PORT=1883
MQTT__USER=my_mqtt_user
MQTT__PASS=my_mqtt_secret
```