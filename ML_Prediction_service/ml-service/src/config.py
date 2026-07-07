from dataclasses import dataclass
from pathlib import Path
import os

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    def load_dotenv(*args, **kwargs):
        return False


BASE_DIR = Path(__file__).resolve().parents[1]
MODELS_DIR = BASE_DIR / "models"

SUPPORTED_TIMEFRAMES = {
    "1h": "btc_hourly_candles",
    "4h": "btc_4h_candles",
}


class ConfigurationError(RuntimeError):
    """Raised when service environment configuration is incomplete."""


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    symbol: str = "BTCUSDT"
    timeframe: str = "4h"
    candle_table: str = "btc_4h_candles"
    sequence_length: int = 60
    train_split: float = 0.70
    lstm_epochs: int = 20
    lstm_batch_size: int = 32
    lstm_verbose: int = 1
    target_threshold: float = 0.002
    buy_threshold: float = 0.60
    sell_threshold: float = 0.40
    confidence: float = 0.95
    t_critical: float = 2.0
    lstm_model_path: Path = MODELS_DIR / "lstm_model_4h.h5"
    scaler_path: Path = MODELS_DIR / "scaler.pkl"
    feature_metadata_path: Path = MODELS_DIR / "features.json"
    metrics_path: Path = MODELS_DIR / "metrics_4h.json"
    calibration_path: Path = MODELS_DIR / "calibration_4h.json"


def get_settings() -> Settings:
    load_dotenv(BASE_DIR / ".env")

    timeframe = _normalize_timeframe(os.getenv("TIMEFRAME", "4h"))
    model_suffix = timeframe.replace("/", "_")

    return Settings(
        db_host=_require_env("DB_HOST"),
        db_port=int(os.getenv("DB_PORT", "5432")),
        db_name=_require_env("DB_NAME"),
        db_user=_require_env("DB_USER"),
        db_password=_require_env("DB_PASSWORD"),
        symbol=os.getenv("SYMBOL", "BTCUSDT"),
        timeframe=timeframe,
        candle_table=SUPPORTED_TIMEFRAMES[timeframe],
        sequence_length=int(os.getenv("SEQUENCE_LENGTH", "60")),
        train_split=float(os.getenv("TRAIN_SPLIT", "0.70")),
        lstm_epochs=int(os.getenv("LSTM_EPOCHS", "20")),
        lstm_batch_size=int(os.getenv("LSTM_BATCH_SIZE", "32")),
        lstm_verbose=int(os.getenv("LSTM_VERBOSE", "1")),
        target_threshold=float(os.getenv("TARGET_THRESHOLD", "0.002")),
        buy_threshold=float(os.getenv("BUY_THRESHOLD", "0.60")),
        sell_threshold=float(os.getenv("SELL_THRESHOLD", "0.40")),
        confidence=float(os.getenv("CONFIDENCE", "0.95")),
        t_critical=float(os.getenv("T_CRITICAL", "2.0")),
        lstm_model_path=MODELS_DIR / f"lstm_model_{model_suffix}.h5",
        scaler_path=MODELS_DIR / f"scaler_{model_suffix}.pkl",
        feature_metadata_path=MODELS_DIR / f"features_{model_suffix}.json",
        metrics_path=MODELS_DIR / f"metrics_{model_suffix}.json",
        calibration_path=MODELS_DIR / f"calibration_{model_suffix}.json",
    )


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ConfigurationError(f"Missing required environment variable: {name}")
    return value


def _normalize_timeframe(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in SUPPORTED_TIMEFRAMES:
        supported = ", ".join(sorted(SUPPORTED_TIMEFRAMES))
        raise ConfigurationError(
            f"Unsupported TIMEFRAME={value!r}. Supported values: {supported}"
        )
    return normalized
