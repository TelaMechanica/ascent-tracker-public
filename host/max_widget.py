"""Mirror the selected MAX's Tracker status over an authenticated USB SSH connection."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import time

CLOCK_FLOOR = 1767225600
STATUS = "exec cat /tmp/ascent-tracker/status.json"
BUNDLE = Path(__file__).resolve().parents[1]


def install_max(ssh):
    manifest = json.loads((BUNDLE / "tracker-bundle.json").read_text(encoding="utf-8"))
    payload = "receiver/tracker-max-payload.tgz"
    installer = "receiver/install-max.sh"
    script = (BUNDLE / installer).read_bytes()
    data = (BUNDLE / payload).read_bytes()
    if any(sha256(blob).hexdigest() != manifest["files"][name]
           for name, blob in ((installer, script), (payload, data))):
        raise ValueError("The MAX install files do not match the bundle manifest.")
    subprocess.run([*ssh, script.decode("utf-8")], input=data, check=True)



def receiver_command(clock_sync, epoch):
    if not clock_sync or epoch < CLOCK_FLOOR:
        return STATUS
    return f"""
set -e
hook=/etc/init.d/S99ztracker
if [ -x "$hook" ] && [ "$(date -u +%s)" -lt {CLOCK_FLOOR} ]; then
    busybox date -u -s @{epoch} >/dev/null
    busybox hwclock -w -u || true
    "$hook" start >/dev/null
fi
{STATUS}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="append", type=Path)
    mode.add_argument("--install-max", action="store_true")
    parser.add_argument("--clock-sync", action="store_true")
    parser.add_argument("ssh", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    ssh = args.ssh[1:] if args.ssh[:1] == ["--"] else args.ssh
    if not ssh:
        parser.error("supply a pinned SSH command to the selected MAX")
    if args.install_max:
        if args.clock_sync:
            parser.error("--clock-sync requires --status")
        try:
            install_max(ssh)
        except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.exit(1, f"{exc}\n")
        return
    while True:
        try:
            status = subprocess.check_output(
                [*ssh, receiver_command(args.clock_sync, int(time.time()))],
                stderr=subprocess.DEVNULL,
                timeout=6,
            )
            document = json.loads(status)
            if isinstance(document, dict) and document.get("schema") == "ascent.tracker.sources.v1":
                for target in args.status:
                    pending = target.with_suffix(".mirror-tmp")
                    pending.write_bytes(status)
                    pending.replace(target)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        time.sleep(1)


if __name__ == "__main__":
    main()
