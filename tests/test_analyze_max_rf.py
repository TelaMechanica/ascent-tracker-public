from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_max_rf import analyze


class AnalyzeCaptureTest(unittest.TestCase):
    def setUp(self):
        self.samples = [dict(received_at_unix_s=str(n), sequence_delta=1,
                             display_link_state_raw=2, ground_tx_frequency_khz=5800000,
                             sky_tx_frequency_khz=5820000, ground_snr_display_raw=100 + n,
                             ground_agc_a_raw=12 if n < 4 or n >= 8 else 8, ground_agc_b_raw=20)
                        for n in range(11)]
        self.trials = [dict(label="az +5°", before=[0, 3], probe=[4, 7], after=[8, 11])]

    def test_reports_response_drift_and_separate_chains(self):
        [trial] = analyze(self.samples, self.trials)["trials"]
        self.assertEqual(trial["exclusions"], [])
        self.assertEqual(trial["comparison"]["ground_agc_a_raw"]["probe_minus_baseline_median"], -4)
        self.assertEqual(trial["comparison"]["ground_agc_b_raw"]["probe_minus_baseline_median"], 0)
        self.assertEqual(trial["comparison"]["ground_snr_display_raw"]["baseline_drift"], 8)
        self.assertEqual(trial["windows"]["before"]["median_receipt_interval_ms"], 1000)

    def test_excludes_context_or_sequence_change_between_windows(self):
        self.samples[3]["sky_tx_frequency_khz"] = 5840000
        self.samples[7]["sequence_delta"] = 2
        [trial] = analyze(self.samples, self.trials)["trials"]
        self.assertEqual(trial["comparison"], {})
        self.assertEqual(trial["exclusions"],
                         ["ambiguous_or_changed_rf_context", "ipc_sequence_discontinuity"])

    def test_missing_intervals_dont_produce_comparison(self):
        [trial] = analyze(self.samples[:6], self.trials)["trials"]
        self.assertIn("insufficient_records", trial["exclusions"])
        self.assertEqual(trial["comparison"], {})
