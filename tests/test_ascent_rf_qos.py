from functools import reduce
import io
from operator import xor
import struct
import unittest

from ascent_rf_qos import MAX_19_2_17_GROUND_SHA256, decode_max_periodic, iter_capture


class MaxGroundQosTest(unittest.TestCase):
    def setUp(self):
        self.record = bytearray(301)
        self.record[0] = 1
        struct.pack_into("<ii", self.record, 1 + 0x44, 103, 104)
        struct.pack_into("<iiii", self.record, 1 + 0x68, -125, 77, 19, 35)
        struct.pack_into("<II", self.record, 1 + 0xC8, 5725000, 5825000)
        self.kwargs = dict(ground_sha256=MAX_19_2_17_GROUND_SHA256)

    def test_ground_values_and_sky_transmit_frequency(self):
        qos = decode_max_periodic(self.record, **self.kwargs)
        self.assertEqual(qos.ground_snr_display_raw, -125)
        self.assertEqual((qos.ground_agc_a_raw, qos.ground_agc_b_raw), (19, 35))
        self.assertEqual((qos.ground_tx_frequency_khz, qos.sky_tx_frequency_khz), (5725000, 5825000))

    def test_refuses_unknown_identity_type_and_size(self):
        with self.assertRaises(ValueError):
            decode_max_periodic(self.record, ground_sha256="unknown")
        with self.assertRaises(ValueError):
            decode_max_periodic(self.record[:-1], **self.kwargs)
        self.record[0] = 2
        with self.assertRaises(ValueError):
            decode_max_periodic(self.record, **self.kwargs)

    def test_capture_tracks_sequence_and_rejects_truncation_and_bad_checksum(self):
        def frame(sequence, body):
            metadata = struct.pack("<BBBH", sequence, 1, 0, len(body))
            checksum = reduce(xor, metadata + bytes(body), 0)
            return b"\x8e\x25" + bytes([checksum]) + metadata + bytes(body)

        first = frame(255, self.record)
        second = frame(0, self.record)
        rows = iter_capture(io.BytesIO(first + second + b"\x8e"), **self.kwargs)
        self.assertIsNone(next(rows)["sequence_delta"])
        self.assertEqual(next(rows)["sequence_delta"], 1)
        with self.assertRaisesRegex(ValueError, "header"):
            next(rows)
        with self.assertRaisesRegex(ValueError, "checksum"):
            next(iter_capture(io.BytesIO(first[:-1] + b"\x01"), **self.kwargs))
        with self.assertRaisesRegex(ValueError, "Truncated"):
            next(iter_capture(io.BytesIO(first[:-1]), **self.kwargs))
