---
icon: material/wrench-outline
title: Troubleshooting
description: Tips, tricks and tools for debugging ANPR2MQTT, MQTT, Home Assistant and Docker issues
tags:
  - troubleshooting
  - debug
  - support
  - docker
  - docker-compose
  - homeassistant
  - mqtt
  - paho
---
# Troubleshooting

## General

[AI Agents](ai_help.md) can give very good help these days, even the free one built into [Google Search](ai_help.md#google-example), and the [FAQs](faqs.md) cover common questions.

Things that need to work:

- Read access to the ftp 'landing zone' directory, mounted into the container as the event's `watch_path`
- MQTT client access to publish topics

## ANPR2MQTT Logs

If running under docker, and following the container naming guidance, then see the
logs using:

`docker logs anpr2mqtt`

or change to the directory where the `docker-compose.yaml` is installed and do `docker compose logs`

### Changing Log Level

Update the `anpr2mqtt.yaml` and change `log_level` to DEBUG, which will show much
more diagnostic information.

```yaml title="config/anpr2mqtt.yaml"
log_level: DEBUG
```

When you have everything working, its best to change the log level back, so
your container isn't generating big logs.

### Going Inside Container

From the `docker-compose.yaml` directory, execute 

`docker compose exec -it anpr2mqtt bash`

(if you have an old Docker install, you may need to use `docker-compose` instead of `docker compose`)

This will give you shell access inside the container, which is a good way of checking
for path issues, permission issues etc. For example, try changing to the ftp or nfs landing zone, list the directory, and check access to files (the `file` command in Linux is an easy way to do this).

## MQTT

If the host, port, user and password for MQTT are incorrect then usually this
will show in the logs, or use a MQTT client to verify that ANPR2MQTT is
successfully posting to topics ( and that HomeAssistant itself is publishing
to the same broker OK).

A `Disconnect failure from broker` warning while updating the broker's own container is expected, see the [FAQs](faqs.md#mqtt).

ANPR2MQTT uses the [Eclipse Paho Python Client](https://github.com/eclipse-paho/paho.mqtt.python) for all MQTT interaction, using v2 of the callback API, and supports the older
MQTT implementations as well as the newer v5 protocol (`protocol` in the mqtt settings switches between `3.1`, `3.11` for v3.1.1, the default, and `5`). The [Issues](https://github.com/eclipse-paho/paho.mqtt.python/issues?q=is%3Aissue) list might give you some clues for your situation. 


### Checking MQTT and Update Settings

Use the [Debug Tools](debug_tools.md) to help with MQTT debugging amongst other issues.

The `healthcheck` says whether the running app is connected to MQTT, from a heartbeat file it writes while it is, so run it inside the running container:

```bash
docker exec anpr2mqtt anprtools healthcheck
```


### MQTT Clients

Use a desktop MQTT app - [MQTTX](https://mqttx.app) will let you subscribe to `#` and see everything on a broker, while [MQTT Explorer](https://mqtt-explorer.com) automatically shows a tree structure of topics, and can run either as a desktop app, or as [web app running on Docker](https://github.com/Smeagolworms4/MQTT-Explorer). For a long-running solution, [MQTT Viewer](https://mqttviewer.app/use-cases/home-assistant-mqtt) can run as a Home Assistant add-on app, or as a standalone docker container, and has easy topic browsing and payload viewing.

These tools will let you inspect messages, and also publish your own, so can create
your own update message and see if it gets picked up by the Home Assistant app.

Alternatively, use the debug option and logging of Mosquitto broker, or the built-in admin/debug UI of EMQX broker. Or the handy command line `mosquitto_sub` and `mosquitto_pub`, from the `mosquitto-clients` package on most Linux distributions. 

## Home Assistant

### Checklist 

(All of these can be checked and changed via the Home Assistant UI.)

- HA is configured with an MQTT integration
- MQTT broker host and port is the same on HA as ANPR2MQTT
    - ANPR2MQTT has been tested with Mosquitto and EMQX
- Automatic *Discovery* is on
- The discovery prefix matches ANPR2MQTT ( they both default to `homeassistant`)

See the examples at [Home Assistant Configuration](../usage/homeassistant.md#configuration)

In addition to the base MQTT configuration, ANPR2MQTT relies on [MQTT Discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery) and the MQTT [Sensor](https://www.home-assistant.io/integrations/sensor.mqtt/), [Event](https://www.home-assistant.io/integrations/event.mqtt/), [Image](https://www.home-assistant.io/integrations/image.mqtt/) and [Camera](https://www.home-assistant.io/integrations/camera.mqtt/) integrations. All of these have a single set of [MQTT Issues](https://github.com/home-assistant/core/issues?q=is%3Aissue+label%3A%22integration%3A+mqtt%22). 

When configured, each plate event has a `sensor` entity, such as `sensor.anpr_driveway`, and each other event an `event` entity, such as `event.face_driveway`, along with `image` and `camera` entities, visible in the [Home Assistant Developer Tools](https://www.home-assistant.io/docs/tools/dev-tools/) and [Entities View](https://www.home-assistant.io/docs/configuration/entities_domains/).

#### Home Assistant Mosquitto HassOS App

If using the default *Mosquitto* broker, and *Customization* switched on, check the ACL
configuration has `readwrite` access give to the ANPR2MQTT user for its topics. The [HomeAssistant add-in config](https://github.com/home-assistant/addons/blob/master/mosquitto/DOCS.md) puts this in the `/share/mosquitto` directory. 

Oddly, the Paho MQTT client used by ANPR2MQTT is known to [report success even when broker rejects message because of ACL restrictions](https://github.com/eclipse-paho/paho.mqtt.python/issues/895).

#### Alternative MQTT Discovery

There's also an alternative to MQTT Discovery in HA, defining the entities in plain yaml, as in the [MQTT Sensor Integration](https://www.home-assistant.io/integrations/sensor.mqtt/#configuration), using the topics in [MQTT Topics](../usage/homeassistant.md#mqtt-topics). The [BBQKees Boiler Gateway](https://bbqkees-electronics.nl/wiki/home-automations/home-assistant-configuration.html) has some detailed steps and examples for MQTT Discovery too.


#### Home Assistant Logs

Use the [System Log](https://www.home-assistant.io/integrations/system_log/) to check
for MQTT errors, or for positive confirmation that camera entities have been discovered. The
*raw* log will show more, and allow you to scroll back for hours.

The [Logger Integration](https://www.home-assistant.io/integrations/logger/#viewing-logs)
lets you tweak the levels of specific integrations. This is less useful for ANPR2MQTT,
since all the work is happening outside of Home Assistant, however it can be useful
for general MQTT issues, and the examples in the Home Assistant documentation shows how
to tune the MQTT integration.

The most powerful approach is to use [Remote Logger](https://remote-logger.rhizomatics.org.uk) to ship logs as syslog or OTel (Open Telemetry) to a log service, where it can also be aggregated with other services and network devices.

