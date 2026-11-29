"""Translate passive receiver UDP records into panel snapshots over a duplex SSH pipe."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import math
from queue import Empty, Full, Queue
import subprocess
import sys
from threading import Event, Thread
from types import SimpleNamespace
import time
import xml.etree.ElementTree as ET

from cot_xml import parse_cot_xml

from bridge import Bridge, WIRE, mav_parser, mavlink, read_crsf
from tak_identity import mesh_report
from widget_status import WidgetStatus

# At 100 sources, three snapshots per second leave room for framing on
# the 460800-baud panel UART while staying above the Crossbow's 2 Hz minimum.
SNAPSHOT_PERIOD = 1 / 3


def cot_source_id(uid):
    # CoT identity survives expiry, bridge restart and a change of NIC.
    digest = sha256(uid.encode('utf-8')).digest()
    return int.from_bytes(digest[:4], 'little') | 0x80000000


def source_id_for(key):
    if key[0] == 'cot':
        return cot_source_id(key[1])
    digest = sha256(repr(key).encode('utf-8')).digest()
    return (int.from_bytes(digest[:4], 'little') & 0x7fffffff) or 1


class Ingress:
    def __init__(self, home_msl, hae_offset, crsf_msl, widget_status=None):
        self.positions = None if home_msl is None else Bridge(home_msl, hae_offset, crsf_msl)
        self.widget_status = widget_status
        self.parsers = {}
        self.sources = {}
        self.encoder = mavlink.MAVLink(None, srcSystem=250, srcComponent=191)

    def source(self, key, label, ttl=3.0):
        if ttl <= 0:
            return
        now = time.monotonic()
        if key not in self.sources and len(self.sources) >= 100:
            return
        source_id = source_id_for(key)
        self.sources[key] = (source_id, now + min(3.0, ttl), label)
        if self.widget_status is not None:
            self.widget_status.observe(source_id, label, key[0], now)
        return source_id

    def align_position(self, key, source_id, label):
        entry = self.positions.sources.get(key)
        if entry is not None:
            self.positions.sources[key] = (source_id, entry[1], label, *entry[3:])

    def datagram(self, line):
        try:
            port, interface, peer, binary = line.split()
            port = int(port)
            origin = f'{interface.decode()}/{peer.decode()}'
            data = bytes.fromhex(binary.decode())
            if port in (4242, 6969):
                coordinates = None
                if data.startswith(b'\xbf'):
                    uid, callsign, ttl, coordinates = mesh_report(data)
                else:
                    event = parse_cot_xml(data)
                    if event.tag != 'event':
                        return
                    uid = event.attrib['uid']
                    expiry = datetime.fromisoformat(event.attrib['stale'].replace('Z', '+00:00'))
                    ttl = (expiry - datetime.now(timezone.utc)).total_seconds()
                    contact = event.find('detail/contact')
                    callsign = contact.get('callsign', '').strip() if contact is not None else ''
                if not uid:
                    return
                short_id = sha256(uid.encode()).hexdigest()[:6]
                key = ('cot', uid)
                label = 'CoT ' + (callsign or f'ID-{short_id}')
                source_id = self.source(key, label, ttl)
                if source_id is not None and self.positions is not None:
                    if data.startswith(b'\xbf'):
                        if coordinates is not None:
                            self.positions.cot_position(key, label, ttl, *coordinates)
                    else:
                        self.positions.cot(data, origin)
                    self.align_position(key, source_id, label)
            elif port == 14550:
                parser = self.parsers.get(origin)
                if parser is None:
                    if len(self.parsers) >= 100:
                        return
                    parser = self.parsers[origin] = mav_parser()
                for msg in parser.parse_buffer(data) or ():
                    kind = msg.get_type()
                    if kind == 'BAD_DATA':
                        continue
                    key = ('mav', origin, msg.get_srcSystem())
                    label = f'MAV {msg.get_srcSystem()}/{msg.get_srcComponent()}'
                    source_id = self.source(key, label)
                    if source_id is not None and self.positions is not None:
                        self.positions.mav(msg, origin)
                        self.align_position(key, source_id, label)
            elif port == 9100:
                self.crsf_input(data, origin, 'CRSF ' + peer.decode().split(':')[0])
        except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError):
            return

    def crsf_input(self, data, origin, label, pending=None):
        def position(payload):
            key = ('crsf', origin)
            source_id = self.source(key, label)
            if source_id is not None and self.positions is not None:
                self.positions.crsf(payload, origin, label)
                self.align_position(key, source_id, label)

        buffer = bytearray() if pending is None else pending
        buffer.extend(data)
        read_crsf(buffer, SimpleNamespace(crsf=position))

    def snapshots(self):
        now = time.monotonic()
        for key, (source_id, expires, label) in list(self.sources.items()):
            ttl = int((expires - now) * 1000)
            if ttl <= 0:
                del self.sources[key]
                continue
            if self.positions is not None and key in self.positions.sources:
                continue
            heartbeat = mavlink.MAVLink_heartbeat_message(
                mavlink.MAV_TYPE_GENERIC, mavlink.MAV_AUTOPILOT_INVALID,
                0, 0, mavlink.MAV_STATE_STANDBY, 3).pack(self.encoder)
            yield WIRE.pack(1, source_id, ttl, label.encode('ascii', 'replace')[:24],
                            len(heartbeat), heartbeat)
        if self.positions is not None:
            yield from self.positions.snapshots()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home-msl', type=float)
    parser.add_argument('--hae-minus-msl', type=float)
    parser.add_argument('--crsf-msl', action='store_true')
    parser.add_argument('--widget-status-json', help='Publish Tracker source status to a local JSON file')
    parser.add_argument('--monitor-only', action='store_true',
                        help='Read a capture-only stream without writing snapshots back')
    parser.add_argument('--serial-rx', help='Dedicated receive-only adapter, wired RX and ground')
    parser.add_argument('--serial-protocol', choices=('mav', 'crsf', 'auto'), default='auto')
    parser.add_argument('--serial-baud', type=int, default=420000)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('a receiver ingress SSH command is required')
    for name, value in (('--home-msl', args.home_msl), ('--hae-minus-msl', args.hae_minus_msl)):
        if value is not None and (not math.isfinite(value) or abs(value) > 100000):
            parser.error(f'{name} must be finite and within ±100,000 m')
    if args.monitor_only and not args.widget_status_json:
        parser.error('--monitor-only requires --widget-status-json')
    if args.monitor_only and (args.home_msl is not None or args.hae_minus_msl is not None or args.crsf_msl):
        parser.error('position output options are unavailable in monitor mode')
    status = WidgetStatus(args.widget_status_json) if args.widget_status_json else None
    ingress = Ingress(args.home_msl, args.hae_minus_msl, args.crsf_msl, status)
    from contextlib import ExitStack
    from serial import Serial

    with ExitStack() as resources:
        tap = (resources.enter_context(Serial(args.serial_rx, args.serial_baud, timeout=0,
                                              exclusive=True))
               if args.serial_rx else None)
        return run(command, ingress, tap, args.serial_protocol, monitor_only=args.monitor_only)


def read_receiver_output(stdout, chunks, stopped):
    while not stopped.is_set():
        try:
            received = stdout.read(65536)
        except OSError as exc:
            received = exc
        while not stopped.is_set():
            try:
                chunks.put(received, timeout=0.2)
                break
            except Full:
                continue
        if not received or isinstance(received, OSError):
            return


def run(command, ingress, tap, protocol, *, monitor_only=False):
    serial_buffer = bytearray()
    input_stream = subprocess.DEVNULL if monitor_only else subprocess.PIPE
    with subprocess.Popen(command, stdin=input_stream, stdout=subprocess.PIPE,
                          bufsize=0) as process:
        chunks = Queue(maxsize=16)
        stopped = Event()
        reader = Thread(target=read_receiver_output, args=(process.stdout, chunks, stopped),
                        daemon=True)
        reader.start()
        try:
            pending = bytearray()
            next_snapshot = time.monotonic()
            next_status = next_snapshot
            status_error = False
            capture_ready = not monitor_only
            while True:
                try:
                    until_snapshot = max(0, next_snapshot - time.monotonic())
                    received = chunks.get(timeout=min(0.2, until_snapshot))
                except Empty:
                    received = None
                if isinstance(received, OSError):
                    raise received
                if received == b'':
                    return process.wait()
                if received is not None:
                    pending.extend(received)
                    while (end := pending.find(b'\n')) >= 0:
                        line = pending[:end].strip()
                        del pending[:end+1]
                        if line == b'TRACKER_CAPTURE_READY':
                            capture_ready = True
                        elif capture_ready:
                            ingress.datagram(line)
                    if len(pending) > 32768:
                        pending.clear()
                if tap is not None and (data := tap.read(4096)):
                    if protocol in ('mav', 'auto'):
                        ingress.datagram(b'14550 serial tap:0 ' + data.hex().encode())
                    if protocol in ('crsf', 'auto'):
                        ingress.crsf_input(data, 'serial/tap:0', 'CRSF serial', serial_buffer)
                now = time.monotonic()
                if now >= next_snapshot:
                    for snapshot in ingress.snapshots():
                        if process.stdin is not None:
                            process.stdin.write(snapshot)
                    next_snapshot = now + SNAPSHOT_PERIOD
                if capture_ready and ingress.widget_status is not None and now >= next_status:
                    try:
                        ingress.widget_status.publish(now)
                        status_error = False
                    except OSError as exc:
                        if not status_error:
                            print(f'Tracker status write failed: {exc}', file=sys.stderr)
                        status_error = True
                    next_status = now + 1
        finally:
            stopped.set()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            reader.join(timeout=1)


if __name__ == '__main__':
    sys.exit(main())
