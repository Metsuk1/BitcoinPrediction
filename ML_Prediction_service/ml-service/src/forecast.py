from datetime import date, datetime
import json
import math
from pathlib import Path
from typing import Any

import joblib

from .config import Settings, get_settings
from .data_loader import DatabaseError, get_current_price, load_candles
from .garch_model import estimate_next_volatility
from .preprocessing import (
    DataUnavailableError,
    build_latest_sequence,
    extract_close_prices,
)


class ModelNotAvailableError(RuntimeError):
    """Raised when trained artifacts are missing."""


def forecast(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    candles = load_candles(settings)
    close_prices = extract_close_prices(candles)

    model = _load_lstm_model(settings.lstm_model_path)
    scaler = _load_scaler(settings.scaler_path)
    feature_metadata = _load_feature_metadata(settings.feature_metadata_path)
    feature_columns = feature_metadata["feature_columns"]
    sequence_length = int(feature_metadata.get("sequence_length", settings.sequence_length))
    target_threshold = float(
        feature_metadata.get("target_threshold", settings.target_threshold)
    )
    latest_lstm, latest_xgb = build_latest_sequence(
        candles,
        scaler,
        sequence_length=sequence_length,
        feature_columns=feature_columns,
    )

    # 1. LSTM Prediction
    lstm_probs = model.predict(latest_lstm, verbose=0)[0]
    
    # 2. XGBoost Prediction
    xgb_model_path = settings.lstm_model_path.parent / "xgboost_model.json"
    if not xgb_model_path.exists():
        raise ModelNotAvailableError("Missing XGBoost model. Run python -m src.train_xgboost")
    import xgboost as xgb
    xgb_model = xgb.XGBClassifier()
    xgb_model.load_model(xgb_model_path)
    xgb_probs = xgb_model.predict_proba(latest_xgb)[0]
    
    # 3. Ensemble (Soft Voting Averaging)
    final_probs = (lstm_probs + xgb_probs) / 2.0

    prob_down = float(final_probs[0])
    prob_flat = float(final_probs[1])
    prob_up = float(final_probs[2])

    sigma, volatility_model = estimate_next_volatility(close_prices)
    current_price = get_current_price(settings, candles)

    signal = _signal(prob_down, prob_up, settings.buy_threshold, settings.sell_threshold)
    if signal == "HOLD":
        expected_return = 0.0
    else:
        expected_return = _calibrated_expected_return(
            settings.calibration_path,
            prob_up,
        )
        if expected_return is None:
            # Empirical adjustment for crypto's leptokurtic and negatively skewed distribution.
            # Cascading liquidations make downside tails heavier than upside short-squeezes.
            upside_multiplier = 1.15
            downside_multiplier = 1.30
            expected_return = (prob_up * upside_multiplier - prob_down * downside_multiplier) * sigma

    interval_center = current_price.price * math.exp(expected_return)
    lower_bound = current_price.price * math.exp(
        expected_return - settings.t_critical * sigma
    )
    upper_bound = current_price.price * math.exp(
        expected_return + settings.t_critical * sigma
    )

    return {
        "symbol": settings.symbol,
        "timeframe": settings.timeframe,
        "current_price": round(current_price.price, 8),
        "current_price_source": current_price.source,
        "timestamp": _serialize_timestamp(current_price.timestamp),
        "prob_up": round(prob_up, 6),
        "prob_down": round(prob_down, 6),
        "feature_count": len(feature_columns),
        "expected_return": round(expected_return, 8),
        "interval_center": round(interval_center, 8),
        "volatility": round(sigma, 8),
        "volatility_model": volatility_model,
        "confidence": settings.confidence,
        "lower_bound": round(lower_bound, 8),
        "upper_bound": round(upper_bound, 8),
        "signal": signal,
        "signal_confidence": _signal_confidence(
            prob_down,
            prob_up,
            settings.buy_threshold,
            settings.sell_threshold,
        ),
        "target_threshold": target_threshold,
    }


def _load_lstm_model(model_path: Path):
    if not model_path.exists():
        raise ModelNotAvailableError(
            f"Missing model file: {model_path}. Run python -m src.train_lstm first."
        )

    from tensorflow.keras.models import load_model

    return load_model(model_path)


def _load_scaler(scaler_path: Path):
    if not scaler_path.exists():
        raise ModelNotAvailableError(
            f"Missing scaler file: {scaler_path}. Run python -m src.train_lstm first."
        )
    return joblib.load(scaler_path)


def _load_feature_metadata(metadata_path: Path) -> dict[str, Any]:
    if not metadata_path.exists():
        raise ModelNotAvailableError(
            f"Missing feature metadata file: {metadata_path}. "
            "Run python -m src.train_lstm first."
        )

    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ModelNotAvailableError(
            f"Invalid feature metadata file: {metadata_path}"
        ) from exc

    columns = metadata.get("feature_columns")
    if not isinstance(columns, list) or not columns:
        raise ModelNotAvailableError(
            f"Feature metadata file does not contain feature_columns: {metadata_path}"
        )
    if not all(isinstance(column, str) and column for column in columns):
        raise ModelNotAvailableError(
            f"Feature metadata file contains invalid feature column names: {metadata_path}"
        )
    metadata["feature_columns"] = tuple(columns)
    return metadata


def _calibrated_expected_return(
    calibration_path: Path,
    prob_up: float,
) -> float | None:
    if not calibration_path.exists():
        return None
    try:
        calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    buckets = calibration.get("buckets")
    if not isinstance(buckets, list):
        return None

    for bucket in buckets:
        if not isinstance(bucket, dict):
            continue
        lower = bucket.get("prob_min")
        upper = bucket.get("prob_max")
        avg_return = bucket.get("avg_next_return")
        if not all(isinstance(value, (int, float)) for value in [lower, upper]):
            continue
        if not isinstance(avg_return, (int, float)):
            continue
        if lower <= prob_up <= upper:
            return float(avg_return)
    return None


def _signal(prob_down: float, prob_up: float, buy_threshold: float, sell_threshold: float) -> str:
    if prob_up >= buy_threshold:
        return "BUY"
    if prob_down >= sell_threshold:
        return "SELL"
    return "HOLD"


def _signal_confidence(
    prob_down: float,
    prob_up: float,
    buy_threshold: float,
    sell_threshold: float,
) -> str:
    if prob_up < buy_threshold and prob_down < sell_threshold:
        return "neutral"
    if prob_up >= 0.65 or prob_down >= 0.65:
        return "strong"
    return "standard"


def _serialize_timestamp(value: datetime | date | str) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
