from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_max_rf import analyze


class AnalyzeCaptureTest(unittest.TestCase):
    def setUp(self):
        self.samples = [dict(received_at_unix_s=str(n), sequence_delta=1, producer_elapsed_ms=n * 190,
                             display_link_state_raw=2, baseband_connected_raw=1,
                             sky_power_indication_raw=5, ground_power_indication_raw=6,
                             ground_rx_bandwidth_raw=7, ground_tx_frequency_khz=5800000,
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
        self.assertEqual(trial["windows"]["before"]["median_producer_interval_ms"], 190)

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

    def test_rejects_stable_disconnected_metrics(self):
        for row in self.samples:
            row["baseband_connected_raw"] = 0
        [trial] = analyze(self.samples, self.trials)["trials"]
        self.assertEqual(trial["exclusions"], ["baseband_not_confirmed_connected"])
        self.assertEqual(trial["comparison"], {})

    def test_connected_read_failure_sentinel_cannot_pass_as_stable_rf(self):
        for row in self.samples:
            row.update(ground_tx_frequency_khz=0, sky_tx_frequency_khz=0,
                       ground_snr_display_raw=-1556, ground_agc_a_raw=0, ground_agc_b_raw=0)
        [trial] = analyze(self.samples, self.trials)["trials"]
        self.assertEqual(trial["exclusions"], ["missing_rf_frequency"])
        self.assertEqual(trial["comparison"], {})

    def test_repeated_producer_timestamp_is_not_independent_timing_evidence(self):
        self.samples[1]["producer_elapsed_ms"] = 0
        [trial] = analyze(self.samples, self.trials)["trials"]
        self.assertEqual(trial["exclusions"], ["insufficient_producer_timestamps"])
        self.assertEqual(trial["comparison"], {})
        self.assertEqual(trial["windows"]["before"]["max_producer_interval_ms"], 380)

    def test_loss_report_exposes_false_valid_and_separates_silence(self):
        for row in self.samples[4:7]:
            row["baseband_connected_raw"] = 0
        events = [
            dict(label="observed loss", lost=3, restored=6, end=9),
            dict(label="capture ended", lost=12, restored=13, end=15),
        ]
        loss, silence = analyze(self.samples, {"loss_events": events})["loss_events"]
        self.assertEqual(loss["candidate_records_during_loss"], 1)
        self.assertEqual(loss["last_candidate_during_loss_ms"], 0)
        self.assertEqual(loss["first_invalid_after_loss_ms"], 1000)
        self.assertEqual(loss["first_candidate_after_restoration_ms"], 1000)
        self.assertTrue(silence["records_missing_during_loss"])
        self.assertIsNone(silence["first_invalid_after_loss_ms"])
