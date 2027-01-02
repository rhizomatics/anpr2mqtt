---
description: Using optical character recognition to pull selected text out of images
icon: material/ocr
---
# OCR

Any number of textual fields can be scanned from the image. By default this happens for `vehicle_direction` as in this Hikvision example.

![OCR Direction Example](../assets/images/ocr-example.png){width=600}

Each field can have optional permitted values (`Unknown` returned if none of them found) and a set of corrections to handle occasional OCR errors, where corrections are simple strings or regular expressions.

Use the [OCR Tool](../help/debug_tools.md#ocr-ocr_file) for quick tests of configuration with a local image

## OCR Stages

1. Crop the image to a box starting at `x` and `y` position, measured from the bottom left of the image and a given height and width
2. Optionally invert the image colours for better capture accuracy
3. Run OCR over the cropped image
4. Apply optional corrections
5. Optionally restrict to a list of values, forcing case if needed

## Startup Check

When any event uses OCR fields, ANPR2MQTT reads a small bundled sample image at startup, the caption bar from
the Hikvision example above, and expects `vehicle_direction` to be `Forward`. This checks the
[Tesseract](https://github.com/tesseract-ocr/tesseract) OCR engine is installed and working, independently of
your own field settings, and logs either `Verified OCR` or an error. The app keeps running either way, but OCR
fields will read as `Unknown` until a failure is fixed.

Outside Docker, a failure usually means the `tesseract` binary isn't installed or isn't on the `PATH`. Every
event reads the `hik_direction` field unless told otherwise, so if your images have no text worth reading, turn OCR
off for each event with `ocr_field_ids: []`. That also skips this check. To skip only the check:

```yaml
ocr:
  verify_on_startup: false
```

## Example Configuration

The configuration for this can be in the `anpr2mqtt.yaml` file, or in environment variables or command line arguments.

OCR fields are defined under `ocr.fields`, each by an id. An event reads the fields listed in its `ocr_field_ids`,
which is `[hik_direction]` for plates unless set, and none for other events. An id in `ocr_field_ids` with no
definition under `ocr.fields` is skipped without a warning.

In this example `hik_direction` is the field id, and `label` is the name of the attribute that will appear in the Home
Assistant entity attributes. These are the built-in settings, so there's no need to configure them to read the
Hikvision direction.

```yaml
ocr:
  fields:
    hik_direction:
      label: vehicle_direction
      values: [Forward, Reverse, Unknown]
      invert: true
      crop:
        x: 850
        y: 0
        h: 30
        w: 650
      correction:
        Forward:
        - Fo.*rd
        Reverse:
        - Re.*rse
        - Bac.*rd
```

### Reading Other Fields

The text found in the crop box is split at its first `:`, and only what follows is used, so each field should be
captioned on the image as `Name: value`, such as `Direction: Forward`. Text with no `:` is logged as
`Unparsable field` and the field stays `Unknown`.

Setting `ocr.fields` replaces the built-in fields, so to read another field as well as the direction, such as a vehicle
colour the camera stamps on the image, define both and list both on the event:

```yaml
ocr:
  fields:
    hik_direction:
      label: vehicle_direction
      values: [Forward, Reverse, Unknown]
      crop: {x: 850, y: 0, h: 30, w: 650}
    hik_colour:
      label: vehicle_colour
      crop: {x: 1500, y: 0, h: 30, w: 300}
events:
- camera: driveway
  target_type: plate
  watch_path: /ftp/Driveway
  ocr_field_ids: [hik_direction, hik_colour]
```

The crop box values here for `hik_colour` are only an illustration: find your own with the OCR tool below. Leave out
`values` to accept any text, or list them to turn anything else into `Unknown`.

Use the [debug tools](../help/debug_tools.md) to quickly iterate over an image, for example, in the Docker container,
`docker exec anpr2mqtt anprtools ocr_file --event.watch_path /ftp/Driveway <image file name>`, or outside it:

```bash
uvx --from anpr2mqtt anprtools ocr_file 20260130174327627_K39ZTB_VEHICLE_DETECTION.jpg
```

or to test cropping values, one field at a time:

```bash
uvx --from anpr2mqtt anprtools ocr_file example_image.jpg \
  --ocr.crop.x 850 --ocr.crop.y 0 --ocr.crop.h 200 --ocr.crop.w 400
```