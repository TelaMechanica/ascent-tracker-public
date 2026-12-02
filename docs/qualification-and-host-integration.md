# Tracker qualification and AC+ integration

## Bench evidence carried forward

- On a MAX WF, Tracker observed five TAK protobuf position sources over Wi-Fi.
  The sample demonstrated source discovery and altitude decoding. Source
  labels, coordinates, addresses and raw captures are kept out of this repo.
- Observed packets for several sources were about ten seconds apart. The
  three-second position freshness window and 90-second display retention
  serve different purposes. A visible row can contain stale data.
- The MAX boot hook, payload and position settings survived power loss.
  The RTC returned an invalid date and startup stopped rather than
  accepting incorrectly timed position data. Restoring UTC brought back the
  feed. Cold startup with the optional USB monitor clock handoff remains open.
- The corrected CrowPanel application was flashed and verified by readback.
  With the MAX feed restored, its UART capture decoded 88 GPS_RAW_INT and 88
  GLOBAL_POSITION_INT messages. The operator reported the setup working. The
  Crossbow position counter and an isolated Play-versus-Stop timing comparison
  were not captured on that retest.
- Use the panel's marked controls. MAX panel forwarding and CrowPanel Play
  are explicit operator actions. A stale playback repeat remains stale.

## AC+ host scope

The public SDK ZIP describes Tracker in Widget Manager. The display, offline
build recipes, and board-specific writer belong to the Tracker repository.
The catalog cannot run them. The standalone monitor works without AC+.

An in-app Build or Flash action needs a reviewed native AC+ host integration.
For the first version, scope it to the Elecrow CrowPanel DIE01021S ESP32-S3
AAT endpoint. Build against a pinned toolchain and board profile, then show the
image hash and validation result before offering an explicit write. Keep the
existing board and partition checks, app0 backup, and readback verification.
A successful build does not authorize flashing. The MAX panel uses a separate
profile and is outside this approval.

View Day/Night changes the desktop appearance only. The separate AAT preview
theme depicts the panel display and does not change a device setting.

## Package conformance and headless RF scope

The released desktop preview v0.1.4 matches the SHA-256 pin reviewed in the
shared AC and private AC+ app sources. The SDK preview is a separate declarative
text package. The app validators accept it with no execution capability or
verified publisher identity. In-app receiver lifecycle, live receiver binding,
and native CrowPanel Build and Flash require reviewed host integration.
Legacy bench ZIP admission applies to the exact reviewed archives.

Headless RF development targets the MAX VRX and existing ESP32-S3 transport.
The [RF design and simulation](dual-axis-rf-tracking.md) cover the prototype and
prerequisites for receiver operation. This source increment leaves the desktop
preview and receiver installer unchanged.
