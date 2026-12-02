from functools import reduce
from io import BytesIO
from operator import xor
import struct
import unittest

from max_rf_rpc import DEBUG_RF, STATUS, capture_observation, read_reply


class MaxRfRpcTest(unittest.TestCase):
    def test_fixed_reply_correlation(self):
        header = bytearray(STATUS[:18])
        header[1:5] = (300).to_bytes(4, "little")
        header[9:13] = (2126).to_bytes(4, "big")
        header[17] = reduce(xor, header[:17], 0xFF)
        reply = bytes(header) + bytes(300) + b"\xbb"
        self.assertEqual(read_reply(BytesIO(reply).read, STATUS, 300), bytes(300))
        with self.assertRaisesRegex(ValueError, "header"):
            read_reply(BytesIO(reply).read, DEBUG_RF, 300)
        with self.assertRaisesRegex(ValueError, "trailer"):
            read_reply(BytesIO(reply[:-1]).read, STATUS, 300)

    def test_bracketed_observation_requires_same_linked_peer(self):
        status = bytearray(300)
        status[6:10] = b"here"
        status[252] = 2
        status[254:258] = b"peer"
        rf = bytearray(216)
        struct.pack_into("<HHHBBBBB", rf, 0, 201, 0, 0, 22, 23, 1, 15, 11)
        struct.pack_into("<HHHBBBBB", rf, 76, 1661, 0, 0, 46, 53, 5, 15, 34)
        replies = iter((status, rf, status))
        result = capture_observation(lambda *_: next(replies))
        self.assertEqual(result["ground"].snr_raw, 201)
        self.assertEqual(result["peer"].gain_b_raw, 53)
        for changed in (bytes(300), status[:254] + b"next" + status[258:]):
            replies = iter((status, rf, changed))
            with self.assertRaisesRegex(ValueError, "bracketed"):
                capture_observation(lambda *_: next(replies))
