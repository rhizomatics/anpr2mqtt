<img src="https://anpr2mqtt.rhizomatics.org.uk/assets/images/icon.png" width="128" height="128" alt="ANPR2MQTT logo">

# anpr2mqtt

[![Rhizomatics Open Source](https://img.shields.io/badge/rhizomatics%20open%20source-lightseagreen)](https://github.com/rhizomatics) [![managed by hq](https://raw.githubusercontent.com/rhizomatics/hq/main/assets/badge-managed-by-hq.svg)](https://hq.rhizomatics.org.uk/)

[![PyPI - Version](https://img.shields.io/pypi/v/anpr2mqtt)](https://pypi.org/project/anpr2mqtt/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/anpr2mqtt?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads)](https://pepy.tech/projects/anpr2mqtt)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/rhizomatics/anpr2mqtt)
[![Coverage](https://raw.githubusercontent.com/rhizomatics/anpr2mqtt/refs/heads/badges/badges/coverage.svg)](https://anpr2mqtt.rhizomatics.org.uk/developer/coverage/)
![Tests](https://raw.githubusercontent.com/rhizomatics/anpr2mqtt/refs/heads/badges/badges/tests.svg)
[![CI](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/ci.yml)
[![CodeQL](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/github-code-scanning/codeql)
[![Dependabot Updates](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/dependabot/dependabot-updates/badge.svg)](https://github.com/rhizomatics/anpr2mqtt/actions/workflows/dependabot/dependabot-updates)


# ANPR MQTT Bridge

A simple way to integrate into Home Assistant (or other MQTT consumers) any CCTV camera that can upload files via FTP, NAS etc into a monitored directory. Specializes in **ANPR** (**Automatic Number Plate Recognition**, aka **ALPR** or **Automatic License Plate Recognition**) with support for face events, and configurable for other event types. Running under Docker is preferred but not necessary.

All that is needed is for the camera to be configured to upload images on plate recognition, or any other event, by ftp, NAS or whatever else. ANPR2MQTT monitors the directory where the images lands and publishes plate, or other event, information to MQTT. Its simple, requires no proprietary vendor APIs ( or differing ONVIF implementations ), and Home Assistant gets a copy of the actual annotated detection image to use on dashboards or to attach to notifications.

While it specialises in vehicle plate detection, it can watch for any camera event that uploads images, such as face capture, scene change, missing object, unattended baggage or line crossing, defined by configuration alone, without `anpr2mqtt` needing to know about each one. See [Other Events](https://anpr2mqtt.rhizomatics.org.uk/usage/camera/#other-events). A single `anpr2mqtt` instance can watch multiple paths and patterns for different cameras and events.

!!! info
    The enrichment features, such as DVLA lookup and previous sightings, are now integrated
    directly into the Home Assistant Marketplace integration [Camera AutoNotify](https://camera-autonotify.rhizomatics.org.uk) and this is now the recommended method, and with this integration there is no longer any reason to divert Frigate messages via `anpr2mqtt`.
    
    The functionality can still be used in `anpr2mqtt`, which may be needed if transitioning to AutoNotify or using something or than Home Assistant. There is also an import function in AutoNotify
    to pull in previous sightings and plate classifications from `anpr2mqtt` configuration.

To get started, see the [Quick Start](https://anpr2mqtt.rhizomatics.org.uk/configuration/quick_start/).

## Features

* **Minimal configuration**
    - Ready configured to work with popular Hikvision ANPR camera settings
       - See [Example Camera Configuration](https://anpr2mqtt.rhizomatics.org.uk/usage/camera/)
* **File System Integration**
    - Watches directory for camera images using [Watchdog](https://python-watchdog.readthedocs.io/en/stable/index.html)
        - Uses [inotify](https://www.man7.org/linux/man-pages/man7/inotify.7.html) on Linux, or equiv on other operating systems for efficient listening to file system events without continual polling
    - Extracts target ( for example licence plate ), timestamp and event type information from filenames
* **[Other Camera Events](https://anpr2mqtt.rhizomatics.org.uk/usage/camera/#other-events)**
    - Face capture, scene change, line crossing, region entry or any other event a camera uploads images for, by configuration
    - Kept apart from plates, with no plate lookups or corrections
    - Paired images, such as a face crop and its whole scene, as one event
    - Minimum gap between events, for noisy or repeating events
* **[Home Assistant Integration](https://anpr2mqtt.rhizomatics.org.uk/usage/homeassistant/)**
    - Publishes plates to MQTT for Home Assistant as a [MQTT Sensor Entity](https://www.home-assistant.io/integrations/sensor.mqtt/), and other events as a [MQTT Event Entity](https://www.home-assistant.io/integrations/event.mqtt/)
    - [Image counts](https://anpr2mqtt.rhizomatics.org.uk/usage/homeassistant/#image-counts) per event, for today, this week and in total, for health checks such as a camera that's stopped sending images
    - [Upload monitoring](https://anpr2mqtt.rhizomatics.org.uk/usage/camera/#uploads) of an ftp landing zone, counting every file that arrives, as a sensor that doesn't notify
    - Auto-discovery configuration for Home Assistant
    - Creates [MQTT Image Entity](https://www.home-assistant.io/integrations/image.mqtt/) on Home Assistant for image snapshot, so no web access to ftp needed
    - Optionally also creates an [MQTT Camera Entity](https://www.home-assistant.io/integrations/camera.mqtt/)
* **Integrated OCR** (Text Recognition)
    - OCR-based extraction of fields using [tesseract-ocr](https://github.com/tesseract-ocr/tesseract)
        - By default direction detection (*Forward*/*Reverse*) for example as stamped on an image by a Hikvision ANPR camera
        - Corrections by regular expression to fix OCR mis-readings
* Plate Enrichment
    - Tracks and counts previous sightings
    - Configurable to classify plates as known, to be ignored or as a potential threat
    - Regular expression based corrections, for known plates that the ANPR sometimes mis-reads
    - Fuzzy match corrections for known plates, based on Levenshtein algorithm
    - UK Only
        - [DVLA Lookup](https://anpr2mqtt.rhizomatics.org.uk/usage/api/) if API_KEY provided, for detailed MOT and tax information
        - Lookups cached for configurable time
     - For Home Assistant, [Camera AutoNotify](https://camera-autonotify.rhizomatics.org.uk) is recommended to do this rather than in anpr2mqtt.
* Frigate Integration
    - All the same enrichments, including DVLA lookup, can also be extended to licence plates recognized by Frigate ( see [Frigate License Plate Recognition](https://docs.frigate.video/configuration/license_plate_recognition)), assuming that `frigate/events` and `frigate/tracked_object_update` topics are on the same MQTT broker.
    - Shares same sighting tracking as local images
    - For Home Assistant, [Camera AutoNotify](https://camera-autonotify.rhizomatics.org.uk) is recommended to do this rather than in anpr2mqtt.
* Auto clear vehicle state optionally, after configurable time
* [Debug Tools](https://anpr2mqtt.rhizomatics.org.uk/help/debug_tools/) built-in


## Distribution

ANPR2MQTT is free and open sourced under the [Apache 2.0 license](https://www.apache.org/licenses/LICENSE-2.0).

##  Rhizomatics Open Source for Home Assistant

### HACS
- [AutoArm](https://autoarm.rhizomatics.org.uk) - Automatically arm and disarm Home Assistant alarm control panels using physical buttons, presence, calendars, sun and more
- [Remote Logger](https://remote-logger.rhizomatics.org.uk) - OpenTelemetry (OTLP) and Syslog event capture for Home Assistant
- [Supernotify](https://supernotify.rhizomatics.org.uk) - Unified notification for easy multi-channel messaging, including powerful chime and security camera integration.


### Python / Docker

- [Updates2MQTT](https://updates2mqtt.rhizomatics.org.uk) - Automatically notify via MQTT on Docker image updates, with advanced handling to extract versions and release notes from images, and option to remotely pull and restart containers from Home Assistant. Also available on [PyPI](https://pypi.org/project/updates2mqtt/)