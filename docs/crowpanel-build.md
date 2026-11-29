# CrowPanel AAT application build

The candidate target is the Elecrow CrowPanel DIE01021S with ESP32-S3. This
profile builds an application image offline. It does not enumerate a board,
write flash, or add the output digest to the writer's reviewed-image list.
The MAX panel remains a separate target.

## Inputs

- Arduino CLI 0.35.3 and Espressif Arduino core 2.0.14.
- esptool 4.5.1 for offline image inspection.
- GxEPD2 1.6.5, Adafruit GFX Library 1.11.9, and Adafruit BusIO 1.15.0.
  Put the three pinned libraries in a dedicated directory, with one folder per
  library. The repository supplies MatcWire.
- ESP32-S3, 8 MB flash, DIO, OPI PSRAM, 8 MB default partition profile, and
  USB CDC on boot disabled. The compiled partition layout does not authorize
  an attached board for flashing.

## Compile and inspect

With the pinned tools on PATH, run from the repository root:

```text
python tools/build_crowpanel.py --libraries pinned-libraries candidate
```

The output directory must be new. The tool emits the candidate app image and
a JSON receipt with the board settings, tool versions, and SHA-256. The compiler
remaps local paths and uses a fresh core cache for each output. The exporter
refuses images containing local account,
computer, or home-path markers. The compile uses a fixed source date. It retains
the compile log and esptool image report locally. Treat those logs, binary
dependencies, and candidate images as separate publication inputs
requiring review. Rebuild a reviewed source commit before validating a new
image for the guarded writer. The writer continues to enforce its existing
image allowlist, selected board identity, partition table, app0 backup and
readback.

## Build from the standalone widget

Extract the standalone AAT-capable ZIP and start the local widget with explicit
build inputs. Use a fresh candidate directory.

```text
python host/widget_server.py tracker-status.json --aat-build-libraries pinned-libraries --aat-build-output candidate
```

The local page displays **Build AAT candidate**. The request uses the fixed
inputs assigned at startup. The browser cannot supply paths or tool arguments.
Build and flash share a single operation lock. A candidate build does not change
the reviewed flash list or the separately selected flash image.

Public Widget Manager can discover the SDK preview. Its trusted host still
needs integration for in-app Build and Flash.

The standalone widget stops an active candidate build when its launcher
closes the parent pipe, or after a 20-minute build deadline. Build cancellation
does not cancel an in-progress firmware write. Use a fresh output directory
after cancellation, and preserve any relevant local compile log.

## Windows reproducibility result

Two builds in separate output directories with fresh core caches produced
identical application bytes. The [build receipt](crowpanel-reproducibility.json)
records the image SHA-256 and fingerprints for the installed tools, core and
libraries used in the repeat. The launcher checks tool and library versions.
The receipt provides a byte-level reference for this specific environment.

The matching candidate remains outside the flash allowlist. The repeat used no
receiver, attached board or flash command.
