from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.config import Settings
from src.forecast import forecast


class ForecastTests(unittest.TestCase):
    def test_hold_keeps_interval_center_unchanged(self):
        result = self._run_forecast(prob_up=0.53)

        self.assertEqual(result["signal"], "HOLD")
        self.assertEqual(result["expected_return"], 0.0)
        self.assertEqual(result["interval_center"], 100.0)

    def test_buy_uses_calibrated_upward_center_shift(self):
        result = self._run_forecast(
            prob_up=0.62,
            calibration_return=0.0016,
        )

        self.assertEqual(result["signal"], "BUY")
        self.assertEqual(result["expected_return"], 0.0016)
        self.assertGreater(result["interval_center"], 100.0)

    def test_sell_uses_calibrated_downward_center_shift(self):
        result = self._run_forecast(
            prob_up=0.38,
            calibration_return=-0.0015,
        )

        self.assertEqual(result["signal"], "SELL")
        self.assertEqual(result["expected_return"], -0.0015)
        self.assertLess(result["interval_center"], 100.0)

    def test_buy_falls_back_when_calibration_is_missing(self):
        result = self._run_forecast(prob_up=0.62, write_calibration=False)

        self.assertEqual(result["signal"], "BUY")
        self.assertEqual(result["expected_return"], 0.0024)
        self.assertGreater(result["interval_center"], 100.0)

    def _run_forecast(
        self,
        prob_up: float,
        calibration_return: float | None = None,
        write_calibration: bool = True,
    ) -> dict:
        settings = Settings(
            db_host="localhost",
            db_port=5432,
            db_name="market_data",
            db_user="postgres",
            db_password="postgres",
            sequence_length=1,
            lstm_model_path=Path("model.h5"),
            scaler_path=Path("scaler.pkl"),
            feature_metadata_path=Path("features_4h.json"),
            metrics_path=Path("metrics_4h.json"),
            calibration_path=Path("calibration_4h.json"),
        )
        candles = pd.DataFrame(
            {
                "close_price": [95.0, 97.0, 100.0],
                "open_time": pd.date_range("2026-01-01", periods=3, freq="4h"),
            }
        )
        model = SimpleNamespace(
            predict=lambda latest_sequence, verbose=0: np.asarray([[prob_up]])
        )
        calibration_patch = (
            patch("src.forecast._calibrated_expected_return", return_value=calibration_return)
            if write_calibration
            else patch("src.forecast._calibrated_expected_return", return_value=None)
        )

        with patch("src.forecast.load_candles", return_value=candles), patch(
            "src.forecast._load_lstm_model", return_value=model
        ), patch("src.forecast._load_scaler", return_value=object()), patch(
            "src.forecast._load_feature_metadata",
            return_value={
                "feature_columns": ("log_return",),
                "sequence_length": 1,
                "target_threshold": 0.002,
            },
        ), patch(
            "src.forecast.build_latest_sequence",
            return_value=np.zeros((1, 1, 1), dtype=np.float32),
        ), patch(
            "src.forecast.estimate_next_volatility",
            return_value=(0.01, "garch_t"),
        ), patch(
            "src.forecast.get_current_price",
            return_value=SimpleNamespace(
                price=100.0,
                source="market_ticks",
                timestamp="2026-01-01T00:00:00",
            ),
        ), calibration_patch:
            return forecast(settings)


if __name__ == "__main__":
    unittest.main()
