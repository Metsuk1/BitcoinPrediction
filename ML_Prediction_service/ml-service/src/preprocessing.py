from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler


class DataUnavailableError(ValueError):
    """Raised when there is not enough candle history to build a forecast."""


FEATURE_COLUMNS = (
    "log_return",
    "return_3",
    "return_6",
    "return_12",
    "volume_change",
    "quote_volume_change",
    "trades_change",
    "volume_zscore_24",
    "quote_volume_zscore_24",
    "trades_zscore_24",
    "taker_buy_ratio",
    "high_low_range",
    "open_close_return",
    "true_range_pct",
    "atr_14_pct",
    "atr_14_zscore_100",
    "realized_vol_6",
    "realized_vol_12",
    "realized_vol_24",
    "rsi_14",
    "macd_line",
    "macd_signal",
    "macd_hist",
)

TARGET_THRESHOLD = 0.002

RAW_FEATURE_COLUMNS = (
    "open_price",
    "high_price",
    "low_price",
    "close_price",
    "volume",
    "quote_volume",
    "trades",
    "taker_buy_base",
    "taker_buy_quote",
)


@dataclass(frozen=True)
class TrainingData:
    x_train: np.ndarray
    y_train: np.ndarray
    x_test: np.ndarray
    y_test: np.ndarray
    x_train_xgb: np.ndarray
    x_test_xgb: np.ndarray
    scaler: MinMaxScaler
    feature_columns: tuple[str, ...]
    target_threshold: float
    train_target_returns: np.ndarray
    test_target_returns: np.ndarray


def extract_close_prices(candles: pd.DataFrame) -> np.ndarray:
    if "close_price" not in candles.columns:
        raise DataUnavailableError("Column close_price is missing")

    closes = pd.to_numeric(candles["close_price"], errors="coerce")
    if closes.isna().any():
        raise DataUnavailableError("close_price contains missing or invalid values")

    return closes.to_numpy(dtype=float)


def build_feature_frame(candles: pd.DataFrame) -> pd.DataFrame:
    missing_columns = [
        column for column in RAW_FEATURE_COLUMNS if column not in candles.columns
    ]
    if missing_columns:
        joined = ", ".join(missing_columns)
        raise DataUnavailableError(f"Missing candle columns: {joined}")

    features = candles.copy()
    if "open_time" in features.columns:
        features = features.sort_values("open_time", ascending=True)

    for column in RAW_FEATURE_COLUMNS:
        features[column] = pd.to_numeric(features[column], errors="coerce")

    required_price_columns = ["open_price", "high_price", "low_price", "close_price"]
    invalid_prices = features[required_price_columns].isna().any()
    if invalid_prices.any():
        missing = ", ".join(invalid_prices[invalid_prices].index)
        raise DataUnavailableError(f"Candle price columns contain invalid values: {missing}")

    if (features[required_price_columns] <= 0).any().any():
        raise DataUnavailableError("Candle price columns must be positive")

    for column in ["volume", "quote_volume", "trades", "taker_buy_base", "taker_buy_quote"]:
        features[column] = features[column].fillna(0).clip(lower=0)

    features["log_return"] = np.log(
        features["close_price"] / features["close_price"].shift(1)
    )
    features["close_return"] = features["log_return"]
    features["return_3"] = np.log(features["close_price"] / features["close_price"].shift(3))
    features["return_6"] = np.log(features["close_price"] / features["close_price"].shift(6))
    features["return_12"] = np.log(features["close_price"] / features["close_price"].shift(12))
    features["volume_change"] = _log1p_change(features["volume"])
    features["quote_volume_change"] = _log1p_change(features["quote_volume"])
    features["trades_change"] = _log1p_change(features["trades"])
    features["volume_zscore_24"] = _rolling_zscore(features["volume"], window=24)
    features["quote_volume_zscore_24"] = _rolling_zscore(features["quote_volume"], window=24)
    features["trades_zscore_24"] = _rolling_zscore(features["trades"], window=24)
    features["taker_buy_ratio"] = np.divide(
        features["taker_buy_base"],
        features["volume"],
        out=np.zeros(len(features), dtype=float),
        where=features["volume"].to_numpy(dtype=float) > 0,
    )
    features["taker_buy_ratio"] = features["taker_buy_ratio"].clip(lower=0, upper=1)
    features["high_low_range"] = (
        features["high_price"] - features["low_price"]
    ) / features["close_price"]
    features["open_close_return"] = np.log(
        features["close_price"] / features["open_price"]
    )
    previous_close = features["close_price"].shift(1)
    true_range = pd.concat(
        [
            features["high_price"] - features["low_price"],
            (features["high_price"] - previous_close).abs(),
            (features["low_price"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    features["true_range_pct"] = true_range / features["close_price"]
    features["atr_14_pct"] = true_range.rolling(window=14, min_periods=14).mean() / features["close_price"]
    features["atr_14_zscore_100"] = _rolling_zscore(features["atr_14_pct"], window=100, min_periods=14)
    features["realized_vol_6"] = features["log_return"].rolling(window=6, min_periods=6).std(ddof=1)
    features["realized_vol_12"] = features["log_return"].rolling(window=12, min_periods=12).std(ddof=1)
    features["realized_vol_24"] = features["log_return"].rolling(window=24, min_periods=24).std(ddof=1)
    features["rsi_14"] = _rsi(features["close_price"], window=14)
    macd_line, macd_signal = _macd(features["close_price"])
    features["macd_line"] = macd_line
    features["macd_signal"] = macd_signal
    features["macd_hist"] = macd_line - macd_signal

    features = features.replace([np.inf, -np.inf], np.nan)
    features = features.dropna(subset=[*FEATURE_COLUMNS, "close_price"])
    return features.reset_index(drop=True)


def build_training_data(
    candles: pd.DataFrame,
    sequence_length: int = 60,
    train_split: float = 0.70,
    target_threshold: float = TARGET_THRESHOLD,
) -> TrainingData:
    feature_frame = build_feature_frame(candles)
    feature_frame["next_log_return"] = np.log(
        feature_frame["close_price"].shift(-1) / feature_frame["close_price"]
    )
    feature_frame = feature_frame.dropna(subset=["next_log_return"]).reset_index(drop=True)
    
    # We no longer drop neutral candles. All valid sequences are used.
    # We just need to make sure we have enough history for the sequence_length
    eligible_label_indices = np.arange(sequence_length - 1, len(feature_frame))

    if len(feature_frame) < sequence_length:
        raise DataUnavailableError(
            f"At least {sequence_length} engineered feature rows are required"
        )
    if len(eligible_label_indices) < 2:
        raise DataUnavailableError(
            "At least two target rows are required to train"
        )

    scaler = MinMaxScaler(feature_range=(0, 1))
    feature_values = feature_frame.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    target_returns = feature_frame["next_log_return"].to_numpy(dtype=float)

    sample_count = len(eligible_label_indices)
    split_idx = int(sample_count * train_split)
    split_idx = max(1, min(split_idx, sample_count - 1))

    train_feature_end = int(eligible_label_indices[split_idx - 1]) + 1
    scaler.fit(feature_values[:train_feature_end])
    scaled = scaler.transform(feature_values)

    scaled_df = pd.DataFrame(scaled, columns=FEATURE_COLUMNS)
    xgb_df = pd.concat([
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).mean().add_suffix('_mean'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).std(ddof=0).add_suffix('_std'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).min().add_suffix('_min'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).max().add_suffix('_max'),
        scaled_df.add_suffix('_last'),
        ((scaled_df - scaled_df.shift(sequence_length - 1)) / sequence_length).add_suffix('_slope')
    ], axis=1)
    xgb_features = xgb_df.to_numpy(dtype=np.float32)

    x_values = []
    x_xgb_values = []
    y_values = []
    target_return_values = []
    for label_idx in eligible_label_indices:
        start_idx = int(label_idx) - sequence_length + 1
        end_idx = int(label_idx) + 1
        x_values.append(scaled[start_idx:end_idx])
        x_xgb_values.append(xgb_features[label_idx])
        next_return = target_returns[label_idx]
        
        # 3-class mapping: 0=DOWN, 1=FLAT, 2=UP
        if next_return > target_threshold:
            y_values.append(2)
        elif next_return < -target_threshold:
            y_values.append(0)
        else:
            y_values.append(1)
            
        target_return_values.append(next_return)

    x = np.asarray(x_values, dtype=np.float32)
    x_xgb = np.asarray(x_xgb_values, dtype=np.float32)
    y = np.asarray(y_values, dtype=np.int32)
    sample_target_returns = np.asarray(target_return_values, dtype=np.float32)

    return TrainingData(
        x_train=x[:split_idx],
        y_train=y[:split_idx],
        x_test=x[split_idx:],
        y_test=y[split_idx:],
        x_train_xgb=x_xgb[:split_idx],
        x_test_xgb=x_xgb[split_idx:],
        scaler=scaler,
        feature_columns=FEATURE_COLUMNS,
        target_threshold=target_threshold,
        train_target_returns=sample_target_returns[:split_idx],
        test_target_returns=sample_target_returns[split_idx:],
    )


def build_latest_sequence(
    candles: pd.DataFrame,
    scaler: MinMaxScaler,
    sequence_length: int = 30,
    feature_columns: Sequence[str] = FEATURE_COLUMNS,
) -> tuple[np.ndarray, np.ndarray]:
    feature_frame = build_feature_frame(candles)
    if len(feature_frame) < sequence_length:
        raise DataUnavailableError(
            f"At least {sequence_length} engineered feature rows are required to forecast"
        )

    missing_features = [
        column for column in feature_columns if column not in feature_frame.columns
    ]
    if missing_features:
        joined = ", ".join(missing_features)
        raise DataUnavailableError(f"Missing engineered features: {joined}")

    values = feature_frame.loc[:, list(feature_columns)].to_numpy(dtype=float)
    scaled = scaler.transform(values)
    latest = scaled[-sequence_length:]
    
    scaled_df = pd.DataFrame(latest, columns=feature_columns)
    xgb_df = pd.concat([
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).mean().add_suffix('_mean'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).std(ddof=0).add_suffix('_std'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).min().add_suffix('_min'),
        scaled_df.rolling(window=sequence_length, min_periods=sequence_length).max().add_suffix('_max'),
        scaled_df.add_suffix('_last'),
        ((scaled_df - scaled_df.shift(sequence_length - 1)) / sequence_length).add_suffix('_slope')
    ], axis=1)
    
    latest_xgb = xgb_df.iloc[-1:].to_numpy(dtype=np.float32)
    latest_lstm = latest.reshape(1, sequence_length, len(feature_columns)).astype(np.float32)
    
    return latest_lstm, latest_xgb


def _log1p_change(values: pd.Series) -> pd.Series:
    non_negative = values.fillna(0).clip(lower=0)
    return np.log1p(non_negative) - np.log1p(non_negative.shift(1))


def _rolling_zscore(
    values: pd.Series,
    window: int,
    min_periods: int | None = None,
) -> pd.Series:
    min_periods = min_periods or window
    rolling_mean = values.rolling(window=window, min_periods=min_periods).mean()
    rolling_std = values.rolling(window=window, min_periods=min_periods).std(ddof=0)
    zscore = (values - rolling_mean) / rolling_std.replace(0, np.nan)
    return zscore.fillna(0.0)


def _rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window=window, min_periods=window).mean()
    loss = (-delta.clip(upper=0)).rolling(window=window, min_periods=window).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50.0)
    return rsi.fillna(50.0)


def _macd(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    ema_12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema_26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    macd_line = ema_12 - ema_26
    macd_signal = macd_line.ewm(span=9, adjust=False, min_periods=9).mean()
    return macd_line, macd_signal
