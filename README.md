# ASCENT Tracker

Tracker is a standalone ASCENT widget that drives an **antenna tracker** from live
flight telemetry. It ingests aircraft position from several sources — **CRSF** (the
VRX telemetry link), **CoT** (Cursor-on-Target / TAK), and **MAVLink** — normalizes
them into one source table, and emits **MAVLink** position output to keep an antenna
tracker pointed at the aircraft. The on-PC monitor serves a loopback UI that shows
each live source (name, protocol, last-seen age); the MAX receiver component and the
CrowPanel antenna-tracker panel firmware are maintained here with the widget.

Like every ASCENT widget it is self-contained — its own loopback host server and its
own `widget/` UI — and the base application (Ascent Control / Ascent Control+) only
scans, moves and loads/unloads it.

## Downloads

- **SDK preview ZIP** — put this in the ASCENT Control Widgets folder and choose
  **Rescan**. It uses the public Widget SDK 0.1 declarative schema. The catalog
  validates its metadata and text view.
- **Standalone monitor ZIP** — extract it, then run
  `python host/widget_server.py tracker-status.json` and open the printed local URL.
  Point it at an existing Tracker status feed. The monitor uses the Python
  standard library. For a MAX with Tracker already installed, the included
  status mirror can show an invalid receiver clock without changing it.

The public SDK catalog does not start the monitor or deploy the receiver.
The monitor runs independently of AC and AC+. See the
[Tracker guide](docs/tracker-widget.md) for receiver and CrowPanel scope.
Receiver and firmware images are separate from the monitor release.
See [qualification and AC+ integration](docs/qualification-and-host-integration.md)
for the bench evidence, open limits, and approved AAT endpoint.

## Development

Install the pinned dependencies with `python -m pip install -r host/requirements.txt`.
From this directory, run `PYTHONPATH=host python -m unittest discover -s tests`
for offline host checks. A C++ host
compiler can also run `tests/source-row-test.cpp`. These checks use synthetic
data. They do not qualify hardware, standalone cold boot, or receiver output.

Build the catalog package with `python tools/build_sdk_preview.py tracker-sdk-preview.zip`.
Use the [CrowPanel build recipe](docs/crowpanel-build.md) for offline AAT candidates
from the command line or the standalone widget.

Build the monitor from a committed source revision with
`python tools/build_tracker_widget.py tracker-standalone.zip`.

## Dual-axis RF development

The [RF tracking study and simulator](docs/dual-axis-rf-tracking.md) document
the headless MAX design, benchmark commands and hardware qualification plan.
