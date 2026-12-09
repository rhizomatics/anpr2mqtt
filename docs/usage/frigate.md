---
icon: simple/frigate
description: Enriching LPR messages from Frigate with classification, API lookup or object tracking
---

# Working with Frigate

!!! info
    For Home Assistant users, all the enrichment functionality of ANPR2MQTT is available also via the vehicle features of [Camera AutoNotify](https://camera-autonotify.rhizomatics.org.uk/usage/vehicles/), and this is now the recommended path, which also means a faster route for Frigate messages since they're not waiting to be republished from ANPR2MQTT
    
A Frigate camera's plates are published as the camera of the same name in the `cameras` config. Where the namesdiffer, link the camera to the Frigate camera by name in `linked_cameras`:

```yaml
cameras:
- name: drive
  linked_cameras:
    frigate: driveway_lpr
    unifiprotect: Driveway G4
```

`linked_cameras` can also name the same camera in any other integration that sees it, such as UniFi Protect, Viseron or Blue Iris, each keyed by its Home Assistant domain, `unifiprotect`, `viseron` or `blueiris`. They're given to Home Assistant as the `linked_cameras` attribute, along with the Frigate camera matched by name, for integrations that join anpr2mqtt sightings to the events of the cameras they supplement.

