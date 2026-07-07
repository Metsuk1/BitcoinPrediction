import unittest

import numpy as np
import pandas as pd

from src.preprocessing import (
    DataUnavailableError,
    FEATURE_COLUMNS,
    TARGET_THRESHOLD,
    build_feature_frame,
    build_latest_sequence,
    build_training_data,
)


class PreprocessingTests(unittest.TestCase):
    def test_build_feature_frame_has_expected_columns_without_invalid_values(self):
        candles = _candles(40)

        features = build_feature_frame(candles)

        self.assertEqual(list(FEATURE_COLUMNS), list(features.loc[:, FEATURE_COLUMNS].columns))
        self.assertFalse(np.isnan(features.loc[:, FEATURE_COLUMNS].to_numpy()).any())
        self.assertTrue(np.isfinite(features.loc[:, FEATURE_COLUMNS].to_numpy()).all())
        self.assertTrue(((features["taker_buy_ratio"] >= 0) & (features["taker_buy_ratio"] <= 1)).all())

    def test_build_training_data_uses_multifeature_sequences(self):
        candles = _candles(80)

        data = build_training_data(candles, sequence_length=5, train_split=0.70)

        self.assertEqual(data.x_train.shape[1:], (5, len(FEATURE_COLUMNS)))
        self.assertEqual(data.x_test.shape[1:], (5, len(FEATURE_COLUMNS)))
        self.assertEqual(data.scaler.n_features_in_, len(FEATURE_COLUMNS))
        self.assertEqual(data.feature_columns, FEATURE_COLUMNS)
        self.assertEqual(data.target_threshold, TARGET_THRESHOLD)
        self.assertTrue((np.abs(data.train_target_returns) > TARGET_THRESHOLD).all())
        self.assertTrue((np.abs(data.test_target_returns) > TARGET_THRESHOLD).all())

    def test_build_latest_sequence_matches_training_feature_shape(self):
        candles = _candles(80)
        data = build_training_data(candles, sequence_length=5, train_split=0.70)

        latest = build_latest_sequence(
            candles,
            data.scaler,
            sequence_length=5,
            feature_columns=data.feature_columns,
        )

        self.assertEqual(latest.shape, (1, 5, len(FEATURE_COLUMNS)))

    def test_threshold_target_excludes_neutral_rows(self):
        candles = _candles(80, close_step=0.01)

        with self.assertRaises(DataUnavailableError):
            build_training_data(candles, sequence_length=5, train_split=0.70)


def _candles(rows: int, close_step: float = 0.5) -> pd.DataFrame:
    index = np.arange(rows, dtype=float)
    close = 100.0 + index * close_step
    return pd.DataFrame(
        {
            "open_time": pd.date_range("2026-01-01", periods=rows, freq="h"),
            "open_price": close - 0.2,
            "high_price": close + 0.8,
            "low_price": close - 0.9,
            "close_price": close,
            "volume": 1000.0 + index * 10.0,
            "quote_volume": 100000.0 + index * 1000.0,
            "trades": 500.0 + index,
            "taker_buy_base": 500.0 + index * 4.0,
            "taker_buy_quote": 50000.0 + index * 500.0,
        }
    )


if __name__ == "__main__":
    unittest.main()
