# Tracker bench widget

Tracker owns its source table, status feed and receiver bridge. This bundle
runs the Tracker view on the PC. The consolidated bench bundle also contains
the reviewed firmware and MAX receiver installer described below.

To display an existing source feed, run the following from the extracted
bundle and open the printed local URL.

```sh
python host/widget_server.py tracker-status.json
```

The existing Tracker bridge can publish the status file using its
`--widget-status-json` option. Start that bridge with the already-qualified
receiver command for the bench. Install the dependencies in
`host/requirements.txt` in its Python environment. The view itself uses
Python's standard library. The source list reports each accepted source's
name, protocol and last-seen age. Rows expire after 90 seconds of silence.
If the status producer stops, the view reports stale data after five seconds.

The original monitor-only ZIPs contain source and the local interface.

## Consolidated MAX and CrowPanel bench bundle

The historical MAX archive is internal bench evidence. Its CrowPanel image
contains a build-machine path. A distributable consolidated bundle requires a
reviewed replacement image and a separate contents review of the nested receiver
runtime archive.

Extract the ZIP before installing. The tracker-receiver SSH alias below must identify
the selected MAX with a verified host key. The installer is for MAX WF
receivers with Tracker-capable panel firmware. It installs the Rockchip
runtime and boot hook and refuses an existing installation.

    python host/max_widget.py --install-max -- ssh -o StrictHostKeyChecking=yes -o BatchMode=yes tracker-receiver
    ssh -o StrictHostKeyChecking=yes -o BatchMode=yes tracker-receiver /etc/init.d/S99ztracker start
    python host/max_widget.py --status tracker-status.json --clock-sync -- ssh -o StrictHostKeyChecking=yes -o BatchMode=yes tracker-receiver

Run the monitor next to the view or point its output at the AC+ save folder.
The clock handoff repairs a default-date boot using the PC clock over SSH.
With clock sync disabled, the monitor reports an invalid receiver clock without
changing it. Expired observations revert to stale instead of reusing prior rows.
Cold power loss reset the bench MAX clock to 2017. Standalone cold startup
still requires a valid time source. Stop the service before a manual panel
update to release the shared UART.

For position mode, write home MSL and HAE-minus-MSL in metres, separated by
one space and ending in a newline, to /usrdata/ascent/widgets/tracker/position.conf.
Then stop and start the service. The default is identity forwarding.

The CrowPanel image contains the corrected Play and Stop controls. The local
approval file holds the operator-approved board address. The browser selection
and serial readback must match it. Keep the file outside repositories and
packages. On Windows with the reviewed flash dependencies, launch the guarded
writer:

    python host/widget_server.py tracker-status.json --aat-application firmware/crowpanel/tracker-crowpanel-playback-r2.bin --aat-backups tracker-aat-recovery --aat-approved-board local-aat-board.txt

MAX panel source is included. A MAX panel image requires the correct AAT peer
and separate board qualification. Verify cold startup and downstream position
readback on the selected equipment before relying on receiver output.

## MAX ingress and front-panel bench notes

The MAX access-point bench observed TAK Protocol v1 mesh protobuf on UDP 6969
while the wired Relay path carried XML CoT. Tracker normalizes both formats
using the CoT UID. Where a protobuf Contact name is absent, it can read the
embedded XML contact detail for the source label. Keep identity display,
position freshness, and downstream MAVLink acceptance as separate checks.
A joined multicast socket can miss the Relay's outgoing Ethernet copy.
The existing capture-only receiver ingress supports observing that path without
taking ownership of the panel UART.

On the November 22 MAX WF bench, the operator used Left on the front-panel
5D joystick to reset the panel and observed the stock display return. That
observation applies to the tested MAX panel setup. The post-reset version
was not read back. Confirm the correct board and recovery behavior on the
selected equipment before a panel write. The CrowPanel app0 backup procedure
is separate.

## Receiver artifact

`python tools/build_tracker_receiver.py tracker-ingress --revision <commit>`
cross-compiles the existing receiver ingress code against the selected
committed source. The result is a standalone Linux AArch64 executable.
It is intended for the MAX WF bench path. Record the archive revision and
test the selected receiver before deployment. No receiver installer or
boot entry is established by this build.

## Monitor-only feed

On the bench host, use `--monitor-only --widget-status-json <local-file>`
with the existing authenticated receiver command and the corresponding
`tracker-ingress --capture-only` executable. The capture child takes no
input from the host. The host starts publishing only after the receiver
capture opens its sockets and reports ready. The capture-only executable
never opens the panel UART. Use the AC+ save folder's
`tracker-status.json` for the Widget Manager view.

The capture-ready handshake and status output have an offline CLI
regression check. The host reads the child process pipe with a background
reader so it can process input on Windows, where socket selectors cannot
monitor subprocess pipes. The 11 offline host tests passed on both Linux
and native Windows Python 3.12 at source revision `7c2c0a9`. The same
revision built byte-identical bench ZIPs and served the widget view under
the AC+ embedded Python runtime. Live feed verification requires the receiver.

## AAT firmware support

The AAT flash target is the CrowPanel DIE01021S ESP32-S3. The chip family
alone cannot identify the board. The offline preflight requires the
operator-confirmed model, an ESP32-S3 probe, the exact supported partition
table, and the pinned application image. Its write plan covers only app0
at `0x10000`. The earlier MAX panel image is a different target.

The standalone writer in `host/aat_flash.py` probes and writes through one
serial connection, matches the selected board MAC, writes a recovery copy
of app0 before programming, and verifies the result by readback. Its
transport checks run offline. The standalone server can offer the flash action when launched with an exact
application image and a recovery directory. It checks the loopback origin,
allows one flash at a time, and calls the same guarded writer. The browser shows the configured image and asks for the selected board port
and address when flashing is available. Use the standalone bundle builder's `--include-aat-flash` option to include
the writer source and pinned dependency declaration. Firmware and dependency
installation stay separate from the archive. Native Windows verified the
packaged server in its read-only and image-configured modes. Widget Manager
launch wiring remains pending. The server's parent-pipe mode stops accepting
requests at EOF and waits for an active write to finish before exiting.

The Windows x64 CPython 3.12 bench dependency set is recorded in
`host/requirements-aat-win-x64.txt`. Offline pip verification with
`--require-hashes` accepted the exact wheel set. A disposable AC+ embedded
Python tree loaded those dependencies and opened the enabled Tracker view
through Widget Manager. Distribution and live hardware evidence remain open.

The widget offers the Elecrow target and a Light or Dark preview. Dark is
the firmware default. The panel saves its theme in local settings when
changed with its idle serial configuration command.

### Offline CrowPanel display build

The application built from CrowPanel source at `19c0b5a` is 809,664 bytes.
Its SHA-256 is
`4beda77de705709bc7dddf9626038c31bc1e78c7c3d65b8ced514621294cdf06`.
The Arduino ESP32 2.0.14 build used the ESP32-S3 profile with 8 MB flash,
DIO and OPI PSRAM. The esptool 4.5.1 file inspection reported ESP32-S3,
five segments, and valid checksum and validation hash. This was an offline
build and image check. The offline app-only planner recognizes this exact display image and the
earlier 90-second image. The writer still requires the selected board identity,
matching partition table, a recovery copy and verified readback. The display
image still needs board qualification, and the AC+ flash action is pending.

Tracker host revision `8194756` keeps the same source ID for each decoded
identity and its position snapshots. CRSF ingress uses its interface and peer
instead of a shared serial identity. Synthetic position checks decoded the
outgoing MAVLink GPS and global position frames. All 13 host tests passed on
Linux and native Windows, and the hosted firmware row test passed. The firmware
test covers a source dropping out of the fresh count and returning to its
existing row within the 90-second display window.

### Crossbow UART acceptance

The acceptance criterion is the Crossbow running
`Crossbow_V1_90B4_MAVLink_AltitudeFix.bin` entering tracking and responding
to position changes sent over the CrowPanel UART. The CrowPanel defaults
to 57600 baud. Its Play control enables output for the selected source.
The offline replay constructs MAVLink 1 GPS_RAW_INT and GLOBAL_POSITION_INT
messages. The [MyFlyDream Crossbow manual](https://myflydream.com/u_file/Crossbow_en.pdf)
specifies both messages at 2 Hz or higher. The relay schedules snapshots at
3 Hz. The manual lists 57600 as a supported setting, requires setting home
after the satellite fix, and describes tracking starting about 10 m from home.
Verify the actual board wiring and firmware behavior on the bench.

The live receiver identity feed proves source discovery. Confirm that
the selected source delivers usable position and altitude to the CrowPanel,
then verify the emitted frames and the Crossbow response.

### MAX and CrowPanel bench lessons

The MAX Rockchip runs CoT ingress and sends Tracker frames to its
front-panel ESP32-S3 at 115200 baud. ESP-NOW carries the snapshots to the
CrowPanel. The CrowPanel sends MAVLink separately on UART0 at 57600 baud.
Crossbow CoreData RX can count input from either serial port. Its POS
counter is the relevant follow-up for position decoding.

The MAX Wi-Fi packets use TAK mesh protobuf. Position mode requires a
configured home altitude in metres MSL and a HAE-minus-MSL offset.
The parser keeps the same CoT UID for the identity and position. It rejects
unknown altitude sentinels. The five bench CoT sources supplied no satellite
count. MAVLink GPS status is keyed to the same sender as position and
expires independently after three seconds.

On the DIE01021S, the upper Menu button is GPIO2 and starts the highlighted
row. The lower Exit button is GPIO1 and stops all CrowPanel UART playback.
The wheel click selects the highlighted source without starting it. Play and
Stop briefly outline their respective icons. The footer names the active
source during playback and otherwise reads Stopped.

The selected last-known position repeats at 1 Hz between fresh reports
while MAX forwarding is still reported and the row is retained. The
Last Seen age remains tied to the actual report. The 90-second row limit
bounds repeats. This mode proved useful on the MAX Wi-Fi bench, where the
dropped points arrived roughly every 10.5 seconds. The Rockchip service can
start independently of the PC. MAX panel firmware starts with forwarding
stopped and the CrowPanel waits for Play after its own reset.
