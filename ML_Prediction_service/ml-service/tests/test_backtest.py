import unittest

import numpy as np
import pandas as pd

from src.backtest import (
    build_fold_arrays,
    make_walk_forward_splits,
    prepare_backtest_data,
    signal_profitability,
)


class BacktestTests(unittest.TestCase):
    def test_make_walk_forward_splits_uses_expanding_train_window(self):
        splits = make_walk_forward_splits(
            sample_count=100,
            initial_train_ratio=0.50,
            test_size=10,
            step_size=10,
            max_folds=3,
        )

        self.assertEqual(len(splits), 3)
        self.assertEqual((splits[0].train_start, splits[0].train_end), (0, 50))
        self.assertEqual((splits[0].test_start, splits[0].test_end), (50, 60))
        self.assertEqual((splits[2].train_start, splits[2].train_end), (0, 70))
        self.assertEqual((splits[2].test_start, splits[2].test_end), (70, 80))

    def test_build_fold_arrays_keeps_time_ordered_shapes(self):
        prepared = prepare_backtest_data(
            candles=_candles(140),
            sequence_length=8,
            target_threshold=0.002,
        )
        split = make_walk_forward_splits(
            sample_count=len(prepared.label_indices),
            initial_train_ratio=0.50,
            test_size=5,
            max_folds=1,
        )[0]

        fold = build_fold_arrays(
            prepared=prepared,
            split=split,
            sequence_length=8,
            target_threshold=0.002,
        )

        self.assertEqual(fold["x_train"].shape[1:], (8, len(prepared.feature_columns)))
        self.assertEqual(fold["x_test"].shape[1:], (8, len(prepared.feature_columns)))
        self.assertEqual(len(fold["test_returns"]), 5)
        self.assertTrue((np.abs(fold["test_returns"]) > 0.002).all())

    def test_signal_profitability_counts_buy_sell_and_costs(self):
        report = signal_profitability(
            probabilities=np.asarray([0.70, 0.20, 0.52, 0.65]),
            target_returns=np.asarray([0.010, -0.020, 0.005, -0.004]),
            buy_threshold=0.60,
            sell_threshold=0.40,
            fee_bps=10,
        )

        self.assertEqual(report["signal_count"], 3)
        self.assertEqual(report["buy_count"], 2)
        self.assertEqual(report["sell_count"], 1)
        self.assertAlmostEqual(report["coverage"], 0.75)
        self.assertAlmostEqual(report["cumulative_log_return"], 0.023)
        self.assertAlmostEqual(report["win_rate"], 2 / 3)
        self.assertLess(report["max_drawdown"], 0)


def _candles(rows: int) -> pd.DataFrame:
    index = np.arange(rows, dtype=float)
    close = 100.0 * np.exp(index * 0.004)
    close[::7] *= 0.985
    return pd.DataFrame(
        {
            "open_time": pd.date_range("2026-01-01", periods=rows, freq="4h"),
            "open_price": close * 0.999,
            "high_price": close * 1.01,
            "low_price": close * 0.99,
            "close_price": close,
            "volume": 1000.0 + index * 5.0,
            "quote_volume": 100000.0 + index * 500.0,
            "trades": 500.0 + index,
            "taker_buy_base": 500.0 + index * 2.0,
            "taker_buy_quote": 50000.0 + index * 200.0,
        }
    )


if __name__ == "__main__":
    unittest.main()
