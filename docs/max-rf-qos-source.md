# MAX 19.2.17 RF QoS source

Tracker's first Ascent RF input is the stock Ground-to-GlassesUI IPv4 TCP
telemetry stream. This is an offline decoder candidate for a passive VRX
capture. It is separate from the desktop snapshot API and issues no RF
commands. The decoder accepts a saved reassembled stream, starting at a
frame boundary, and produces JSON Lines.

## Receiver binary evidence

The extracted 19.2.17 MAX Ground executable SHA-256 is
`3168957c0e259f4fe6ccc68c0752bef431c4a5e79e123252966bf0014ba71db0`.
The 19.2.17 intake and older Style3 field ownership trace are retained in
the ASCENT Control corpus. The addresses below are for that exact executable.

| Evidence | Address |
| --- | --- |
| Periodic producer change check and 20 ms sleep | 0x9f884–0x9f8d4 |
| Ground and Sky getter call | 0x9f8d8–0x9f8e0 |
| Getter invokes baseband GET DEBUG_RF 0x0100006b | 0xa788c |
| Ground SNR-derived signed display integer at payload +0x68 | 0x9fce8–0x9fd2c |
| Ground gain A/B at payload +0x70/+0x74 | 0x9fd38–0x9fd64 |
| Ground/Sky TX frequency kHz at payload +0xc8/+0xcc | 0x9fec8–0x9fed4 |
| Type 1 and 300-byte payload passed to IPC sender | 0xa0000–0xa002c |
| 8-byte envelope, 0x258e magic, sequence, command, length and XOR | 0xb91b4–0xb9284 |
| IPv4 TCP and payload send | 0xb892c–0xb8938, 0xb93d4 |

The SNR field is the vendor's *display representation*. The producer converts
its input using 10 × log10(value / 36) and scales by 100 before storing the
signed integer. Retain the raw display value and validate its usable range and
invalid values on the target device. The gains are receive-chain codes, with no
calibrated dBm or physical connector assignment. Sky TX frequency identifies
the aircraft-to-ground direction. Ground TX frequency identifies the return
direction. The 20 ms sleep is a producer scheduling detail. It does not provide
the measured update rate or baseband sample timestamp.

## Reuse from Relay

ASCENT Control already carries per-radio identity, slot link state, peer ID,
channel, power, MCS, and throughput through its Relay QoS reader and UI. See
`runtime/caddx_relay_qos.py` (read_radio), `runtime/dev_harness.py`
(network_relay_qos) and `runtime/www/app.js` in the consolidated engineering
tree. The Relay path establishes the importance of binding fields to the
correct radio and peer and of retaining raw/inferred distinctions. Its MCS and
throughput are useful context. The MAX periodic path supplies the Ground SNR
and receive-chain gain candidates that the Relay UI does not expose.

## Capture and qualification

1. On an authorized bench, identify the existing Ground TCP connection with
   process and socket metadata. Capture that connection passively on the
   observed local interface. Leave the GlassesUI listener and connection in
   place. Retain a timestamped packet capture, Ground binary digest, and
   receiver and peer identity with the evidence.
2. Reassemble the Ground-to-UI direction into a byte stream with frame
   boundaries, then decode it with
   `python tools/read_ascent_rf_capture.py stream.bin --ground-sha256 DIGEST`.
   The parser validates IPC framing and checksum, and reports sequence deltas.
   Keep the original capture for timing and gap analysis. IPC sequence is
   transport metadata and does not identify a new baseband sample.
3. Record fixed-angle baselines, controlled azimuth/elevation steps, link
   loss, a known peer change, and separate changes in RF frequency and power.
   Correlate Ground fields to the actual antenna and movement. Verify
   polarity, quantization, observed change latency, linked/disconnected
   behavior and stale field behavior.
4. Bind the future VRX sample adapter to the selected receiver and link.
   Invalidate the objective on verified changes in peer, channel or RF
   configuration. Establish a freshness bound with bench data before exposing
   live values as samples to the tracking policy.

Current evidence establishes the producer, wire format and field offsets.
A target capture is still required to establish validity and a usable RF
quality objective. No synthetic orientation output is connected.

### Preserving capture timestamps

The packet at payload +0 also carries the vendor display link-state integer.
The producer sets it along several branches at 0x9f980–0x9fac4, including
special RF/mode handling. Keep it raw until linked, reconnecting and
disconnected captures establish its meaning for the selected mode.

On a workstation, export the observed TCP stream and Ground-to-UI destination
port from a bounded pcap captured on the VRX. Substitute the stream and port
identified from the bench socket metadata.

```sh
tshark -r max-qos.pcap -Y 'tcp.stream == STREAM && tcp.dstport == PORT && tcp.len > 0' \
  -T fields -e frame.time_epoch -e tcp.seq -e tcp.payload > max-qos.tsv
python tools/read_ascent_rf_capture.py max-qos.tsv --timed-tsv --ground-sha256 DIGEST
```

Start at the connection beginning or at a known IPC frame boundary and end on
a complete frame. The decoder checks overlap consistency and capture gaps, and
timestamps when the complete frame's TCP byte prefix first becomes observable.
Buffered frames may share a capture timestamp. The timestamp is a receipt
observation, and the output remains diagnostic until sample age and link
validity are established. The TSV replay runs offline, with no tshark
dependency on the receiver.

### Native loopback capture

The 19.2.17 Ground initializer at 0xb95b0–0xb95cc assigns TCP port 2765 to
the exact IPC handle used by the periodic sender. The GlassesUI initializer at
0x956d8–0x956f4 registers the matching listener. The adjacent 2767 channel has
a separate handle. The extracted GlassesUI digest is
`3230408b80f8f94f0b1ae392ecfd28045291a4aae481b306fa3064b6c7b5eb01`.

The VRX can use Tracker's Python 3 environment to capture this feed without
tcpdump. After identifying the Ground PID and its ephemeral source port from
the established loopback TCP connection, an authorized operator can run:

```sh
python3 tools/capture_max_rf.py --ground-pid PID --source-port SOURCE_PORT \
  --seconds 30 > max-qos.tsv
python3 tools/read_ascent_rf_capture.py max-qos.tsv --timed-tsv --trim-edges \
  --ground-sha256 3168957c0e259f4fe6ccc68c0752bef431c4a5e79e123252966bf0014ba71db0
```

The capture uses Linux AF_PACKET with permission to observe loopback. It checks
the SHA-256 of the running Ground executable and the established socket's
ownership. It sends no packets and opens no connection to GlassesUI. Keep each
capture within one established TCP connection. Record receiver and RF settings
alongside it. Capture timestamps from this tool are userspace receive times.
A capture can begin or end inside a frame. Edge trimming is explicit and
checksum failures and gaps in the interior remain errors.

### Compare settled pointing trials

Save timestamped decoder output as `max-qos.jsonl`. Record external angle
and link observations on the capture clock. For each azimuth and elevation
probe, annotate settled baseline, settled probe, and settled return-to-baseline
windows in order. Repeat both directions on each axis, with one RF
configuration and one verified peer per capture. Keep deliberate link loss
and transmitter changes in separate captures. The annotation JSON is an array.
For example, these illustrative timestamps specify one comparison:

```json
[
  {"label": "azimuth +5 degrees", "before": ["1", "4"],
   "probe": ["5", "8"], "after": ["9", "12"]}
]
```

```sh
python3 tools/analyze_max_rf.py max-qos.jsonl pointing-windows.json
```

The report shows receipt cadence, value changes and the median difference for
each metric, together with baseline drift and spread. It excludes comparisons
with too few records, observed IPC sequence discontinuities, or changes in
the decoded link-state/frequency context anywhere between baseline and return.
These fields do not cover changes in power, bandwidth, peer or antenna
routing. Record those separately. Review repeatability and resolution on both
axes, then assess loss behavior and response latency from the original timed
capture. The report does not qualify a field or promote a receipt time to
a measurement timestamp.
