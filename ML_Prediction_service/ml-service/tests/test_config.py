import os
import unittest
from unittest.mock import patch

from src.config import ConfigurationError, get_settings


class ConfigTests(unittest.TestCase):
    def test_get_settings_defaults_to_four_hour_timeframe(self):
        env = _base_env()
        env.pop("TIMEFRAME", None)

        with patch.dict(os.environ, env, clear=True):
            settings = get_settings()

        self.assertEqual(settings.timeframe, "4h")
        self.assertEqual(settings.candle_table, "btc_4h_candles")
        self.assertEqual(settings.lstm_model_path.name, "lstm_model_4h.h5")
        self.assertEqual(settings.scaler_path.name, "scaler_4h.pkl")
        self.assertEqual(settings.feature_metadata_path.name, "features_4h.json")
        self.assertEqual(settings.metrics_path.name, "metrics_4h.json")
        self.assertEqual(settings.calibration_path.name, "calibration_4h.json")
        self.assertEqual(settings.sequence_length, 60)
        self.assertEqual(settings.target_threshold, 0.002)

    def test_get_settings_supports_hourly_timeframe(self):
        env = _base_env()
        env["TIMEFRAME"] = "1h"

        with patch.dict(os.environ, env, clear=True):
            settings = get_settings()

        self.assertEqual(settings.timeframe, "1h")
        self.assertEqual(settings.candle_table, "btc_hourly_candles")
        self.assertEqual(settings.lstm_model_path.name, "lstm_model_1h.h5")

    def test_get_settings_rejects_unsupported_timeframe(self):
        env = _base_env()
        env["TIMEFRAME"] = "15m"

        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ConfigurationError):
                get_settings()


def _base_env() -> dict[str, str]:
    return {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_NAME": "market_data",
        "DB_USER": "postgres",
        "DB_PASSWORD": "postgres",
    }


if __name__ == "__main__":
    unittest.main()
