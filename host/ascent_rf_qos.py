"""Read-only decoder for complete type-1 records from the stock MAX producer."""
from dataclasses import asdict, dataclass
from functools import reduce
from operator import xor
import struct

MAX_19_2_17_GROUND_SHA256 = (
    "3168957c0e259f4fe6ccc68c0752bef431c4a5e79e123252966bf0014ba71db0"
)
RECORD_SIZE = 301


@dataclass(frozen=True)
class GroundQos:
    ground_snr_display_raw: int
    ground_agc_a_raw: int
    ground_agc_b_raw: int
    ground_tx_frequency_khz: int
    sky_tx_frequency_khz: int


def decode_max_periodic(record: bytes, *, ground_sha256: str) -> GroundQos:
    """Decode the pinned producer body, after removing its outer IPC framing.

    The supplied identity must come from the binary that produced the capture.
    Receipt time, peer identity and measurement validity are separate evidence.
    """
    if ground_sha256 != MAX_19_2_17_GROUND_SHA256:
        raise ValueError("Unsupported MAX Ground producer")
    if len(record) != RECORD_SIZE or record[0] != 1:
        raise ValueError("Expected one complete 301-byte type-1 record")
    snr, _, gain_a, gain_b = struct.unpack_from("<iiii", record, 1 + 0x68)
    ground_tx, sky_tx = struct.unpack_from("<II", record, 1 + 0xC8)
    return GroundQos(snr, gain_a, gain_b, ground_tx, sky_tx)


def iter_capture(source, *, ground_sha256):
    """Yield raw observations from a reassembled Ground-to-UI TCP stream."""
    previous_sequence = None
    while header := source.read(8):
        if len(header) != 8 or header[:2] != b"\x8e\x25":
            raise ValueError("Invalid or incomplete Ground IPC header")
        length = int.from_bytes(header[6:8], "little")
        body = source.read(length)
        if len(body) != length:
            raise ValueError("Truncated Ground IPC body")
        if reduce(xor, body, reduce(xor, header[3:], 0)) != header[2]:
            raise ValueError("Ground IPC checksum mismatch")
        sequence = header[3]
        delta = None if previous_sequence is None else (sequence - previous_sequence) % 256
        previous_sequence = sequence
        if header[4] == 1 and header[5] == 0 and body[:1] == b"\x01":
            yield dict(sequence=sequence, sequence_delta=delta,
                       **asdict(decode_max_periodic(body, ground_sha256=ground_sha256)))
