---
tags:
  - faq
  - support
  - help
title: Frequently Asked Questions
description: Answers to common ANPR2MQT support queries
icon: material/frequently-asked-questions
---
# Frequently Asked Questions


## MQTT

**Q**: Why does the log show `Disconnect failure from broker` with `Session taken over` every few minutes?

**A**: Another MQTT connection is using the same client id as ANPR2MQTT, so the broker drops one in favour of the other. The usual causes are:

- Two ANPR2MQTT instances with the same `mqtt.client_id`, which defaults to `anpr2mqtt`: give each its own,
- A broker set to use the username as the client id, such as EMQX with *Use Username as Client ID* turned on, where every connection with the same username counts as the same client. From v1.2.2 ANPR2MQTT makes only one connection, and its container healthcheck doesn't connect to MQTT at all, so it works with this setting. With older versions, or anything else sharing the username, turn the setting off or give each its own username.

**Q**: Why is there a `Disconnect failure from broker` warning when I update my MQTT broker container?

**A**: Recreating the broker container drops ANPR2MQTT's connection to it, as it would any other MQTT client, and it reconnects automatically once the new broker is up.