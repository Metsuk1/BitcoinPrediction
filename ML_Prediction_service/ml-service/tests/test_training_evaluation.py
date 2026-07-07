import unittest

import numpy as np

from src.train_lstm import build_calibration, evaluate_predictions


class TrainingEvaluationTests(unittest.TestCase):
    def test_evaluate_predictions_includes_baseline_and_threshold_report(self):
        metrics = evaluate_predictions(
            y_true=np.asarray([1, 0, 1, 0], dtype=np.float32),
            probabilities=np.asarray([0.7, 0.2, 0.61, 0.39], dtype=float),
            target_returns=np.asarray([0.004, -0.003, 0.0025, -0.0028], dtype=float),
            target_threshold=0.002,
        )

        self.assertIn("majority_baseline_accuracy", metrics)
        self.assertIn("roc_auc", metrics)
        self.assertIn("pr_auc", metrics)
        self.assertEqual(len(metrics["threshold_report"]), 4)
        self.assertEqual(metrics["threshold_report"][2]["buy_count"], 2)
        self.assertEqual(metrics["threshold_report"][2]["sell_count"], 2)

    def test_calibration_handles_empty_buckets_safely(self):
        calibration = build_calibration(
            probabilities=np.asarray([0.62], dtype=float),
            target_returns=np.asarray([0.0016], dtype=float),
        )

        empty_buckets = [
            bucket for bucket in calibration["buckets"] if bucket["count"] == 0
        ]
        self.assertTrue(empty_buckets)
        self.assertIsNone(empty_buckets[0]["avg_next_return"])
        self.assertIsNone(empty_buckets[0]["observed_up_rate"])


if __name__ == "__main__":
    unittest.main()
