import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from max_widget import CLOCK_FLOOR, receiver_command, normalize_status
from widget_status import CLOCK_STATE, read_status


class ClockStatusTests(unittest.TestCase):
    def test_invalid_clock_is_explicit_and_expirable(self):
        marker = json.dumps({'schema': CLOCK_STATE, 'observed_at': 1}).encode()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'status.json'
            path.write_bytes(normalize_status(marker, now=100))
            self.assertEqual(read_status(path, now=101),
                             {'state': 'waiting_for_clock', 'sources': []})
            self.assertEqual(read_status(path, now=106),
                             {'state': 'stale', 'sources': []})

    def test_read_only_default_and_invalid_host_have_no_clock_write(self):
        for clock_sync, epoch in ((False, CLOCK_FLOOR), (True, CLOCK_FLOOR - 1)):
            command = receiver_command(clock_sync, epoch)
            self.assertIn(CLOCK_STATE, command)
            self.assertNotIn('date -u -s', command)
        self.assertIn('date -u -s', receiver_command(True, CLOCK_FLOOR))

    def test_mirror_preserves_source_observation_time(self):
        row = b'{"schema":"ascent.tracker.sources.v1","observed_at":100,"sources":[]}'
        self.assertEqual(normalize_status(row, now=500), row)
        self.assertIsNone(normalize_status(b'{"schema":"unknown"}', now=500))
