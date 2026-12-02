#!/usr/bin/env python3
"""Decode reassembled MAX Ground IPC frames to JSON Lines without a hardware connection."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from ascent_rf_qos import iter_capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Ground-to-UI TCP stream starting at a frame boundary")
    parser.add_argument("--ground-sha256", required=True, help="SHA-256 of the capture's producer ELF")
    args = parser.parse_args()
    try:
        with args.capture.open("rb") as source:
            for index, observation in enumerate(iter_capture(source, ground_sha256=args.ground_sha256)):
                print(json.dumps(dict(record_index=index, **observation)))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
