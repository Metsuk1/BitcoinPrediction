import argparse
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler

from .config import MODELS_DIR, Settings, get_settings
from .data_loader import load_candles
from .preprocessing import FEATURE_COLUMNS, build_feature_frame
from .train_lstm import evaluate_predictions


THRESHOLD_PAIRS = ((0.55, 0.45), (0.58, 0.42), (0.60, 0.40), (0.65, 0.35))
DEFAULT_INITIAL_TRAIN_RATIO = 0.50


@dataclass(frozen=True)
class PreparedBacktestData:
    feature_values: np.ndarray
    target_returns: np.ndarray
    label_indices: np.ndarray
    label_times: tuple[str, ...]
    feature_columns: tuple[str, ...]


@dataclass(frozen=True)
class WalkForwardSplit:
    fold: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int


def run_walk_forward_backtest(
    settings: Settings | None = None,
    folds: int = 5,
    initial_train_ratio: float = DEFAULT_INITIAL_TRAIN_RATIO,
    test_size: int | None = None,
    step_size: int | None = None,
    fee_bps: float = 0.0,
    epochs: int | None = None,
    batch_size: int | None = None,
    verbose: int | None = None,
    output_path: Path | None = None,
) -> dict:
    settings = settings or get_settings()
    candles = load_candles(settings)
    prepared = prepare_backtest_data(
        candles=candles,
        sequence_length=settings.sequence_length,
        target_threshold=settings.target_threshold,
    )
    splits = make_walk_forward_splits(
        sample_count=len(prepared.label_indices),
        initial_train_ratio=initial_train_ratio,
        test_size=test_size,
        step_size=step_size,
        max_folds=folds,
    )

    fold_reports = []
    all_probabilities = []
    all_returns = []
    all_labels = []
    all_times = []

    for split in splits:
        fold_data = build_fold_arrays(
            prepared=prepared,
            split=split,
            sequence_length=settings.sequence_length,
            target_threshold=settings.target_threshold,
        )
        probabilities = train_and_predict_fold(
            x_train=fold_data["x_train"],
            x_train_xgb=fold_data["x_train_xgb"],
            y_train=fold_data["y_train"],
            x_test=fold_data["x_test"],
            x_test_xgb=fold_data["x_test_xgb"],
            y_test=fold_data["y_test"],
            sequence_length=settings.sequence_length,
            feature_count=len(prepared.feature_columns),
            epochs=epochs or settings.lstm_epochs,
            batch_size=batch_size or settings.lstm_batch_size,
            verbose=settings.lstm_verbose if verbose is None else verbose,
        )
        fold_report = {
            "fold": split.fold,
            "train_samples": int(len(fold_data["x_train"])),
            "test_samples": int(len(fold_data["x_test"])),
            "test_start": fold_data["test_times"][0],
            "test_end": fold_data["test_times"][-1],
            "metrics": evaluate_predictions(
                y_true=fold_data["y_test"],
                probabilities=probabilities,
                target_returns=fold_data["test_returns"],
                target_threshold=settings.target_threshold,
            ),
            "profitability": threshold_profitability_report(
                probabilities=probabilities,
                target_returns=fold_data["test_returns"],
                threshold_pairs=THRESHOLD_PAIRS,
                fee_bps=fee_bps,
            ),
        }
        fold_reports.append(fold_report)

        all_probabilities.append(probabilities)
        all_returns.append(fold_data["test_returns"])
        all_labels.append(fold_data["y_test"])
        all_times.extend(fold_data["test_times"])

    combined_probabilities = np.concatenate(all_probabilities)
    combined_returns = np.concatenate(all_returns)
    combined_labels = np.concatenate(all_labels)
    report = {
        "symbol": settings.symbol,
        "timeframe": settings.timeframe,
        "candle_table": settings.candle_table,
        "sequence_length": settings.sequence_length,
        "target_threshold": settings.target_threshold,
        "folds": len(fold_reports),
        "fee_bps": fee_bps,
        "feature_count": len(prepared.feature_columns),
        "feature_columns": list(prepared.feature_columns),
        "test_start": all_times[0] if all_times else None,
        "test_end": all_times[-1] if all_times else None,
        "overall_metrics": evaluate_predictions(
            y_true=combined_labels,
            probabilities=combined_probabilities,
            target_returns=combined_returns,
            target_threshold=settings.target_threshold,
        ),
        "overall_profitability": threshold_profitability_report(
            probabilities=combined_probabilities,
            target_returns=combined_returns,
            threshold_pairs=THRESHOLD_PAIRS,
            fee_bps=fee_bps,
        ),
        "fold_reports": fold_reports,
    }

    output_path = output_path or MODELS_DIR / f"backtest_{settings.timeframe}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return report


def prepare_backtest_data(
    candles: pd.DataFrame,
    sequence_length: int,
    target_threshold: float,
    feature_columns: Sequence[str] = FEATURE_COLUMNS,
) -> PreparedBacktestData:
    feature_frame = build_feature_frame(candles)
    feature_frame["next_log_return"] = np.log(
        feature_frame["close_price"].shift(-1) / feature_frame["close_price"]
    )
    feature_frame = feature_frame.dropna(subset=["next_log_return"]).reset_index(drop=True)
    label_indices = np.arange(sequence_length - 1, len(feature_frame))
    if len(label_indices) < 3:
        raise ValueError("At least three non-neutral samples are required for backtest")

    if "open_time" in feature_frame.columns:
        times = pd.to_datetime(feature_frame.loc[label_indices, "open_time"])
        label_times = tuple(value.isoformat() for value in times)
    else:
        label_times = tuple(str(index) for index in label_indices)

    return PreparedBacktestData(
        feature_values=feature_frame.loc[:, list(feature_columns)].to_numpy(dtype=float),
        target_returns=feature_frame["next_log_return"].to_numpy(dtype=float),
        label_indices=label_indices.astype(int),
        label_times=label_times,
        feature_columns=tuple(feature_columns),
    )


def make_walk_forward_splits(
    sample_count: int,
    initial_train_ratio: float = DEFAULT_INITIAL_TRAIN_RATIO,
    test_size: int | None = None,
    step_size: int | None = None,
    max_folds: int = 5,
) -> list[WalkForwardSplit]:
    if sample_count < 3:
        raise ValueError("sample_count must be at least 3")
    if not 0 < initial_train_ratio < 1:
        raise ValueError("initial_train_ratio must be between 0 and 1")
    if max_folds < 1:
        raise ValueError("max_folds must be positive")

    initial_train_size = int(sample_count * initial_train_ratio)
    initial_train_size = max(1, min(initial_train_size, sample_count - 1))
    remaining = sample_count - initial_train_size
    if remaining < 1:
        raise ValueError("Not enough samples after the initial train window")

    test_size = test_size or max(1, remaining // max_folds)
    step_size = step_size or test_size
    if test_size < 1 or step_size < 1:
        raise ValueError("test_size and step_size must be positive")

    splits = []
    test_start = initial_train_size
    fold = 1
    while test_start < sample_count and fold <= max_folds:
        test_end = min(test_start + test_size, sample_count)
        if test_end <= test_start:
            break
        splits.append(
            WalkForwardSplit(
                fold=fold,
                train_start=0,
                train_end=test_start,
                test_start=test_start,
                test_end=test_end,
            )
        )
        test_start += step_size
        fold += 1
    return splits


def build_fold_arrays(
    prepared: PreparedBacktestData,
    split: WalkForwardSplit,
    sequence_length: int,
    target_threshold: float,
) -> dict:
    train_label_indices = prepared.label_indices[split.train_start : split.train_end]
    test_label_indices = prepared.label_indices[split.test_start : split.test_end]
    train_feature_end = int(train_label_indices[-1]) + 1
    scaler = MinMaxScaler(feature_range=(0, 1))
    scaler.fit(prepared.feature_values[:train_feature_end])
    scaled = scaler.transform(prepared.feature_values)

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

    x_train, x_train_xgb, y_train, train_returns = sequences_for_labels(
        scaled,
        xgb_features,
        prepared.target_returns,
        train_label_indices,
        sequence_length,
        target_threshold,
    )
    x_test, x_test_xgb, y_test, test_returns = sequences_for_labels(
        scaled,
        xgb_features,
        prepared.target_returns,
        test_label_indices,
        sequence_length,
        target_threshold,
    )
    return {
        "x_train": x_train,
        "x_train_xgb": x_train_xgb,
        "y_train": y_train,
        "train_returns": train_returns,
        "x_test": x_test,
        "x_test_xgb": x_test_xgb,
        "y_test": y_test,
        "test_returns": test_returns,
        "test_times": prepared.label_times[split.test_start : split.test_end],
    }


def sequences_for_labels(
    scaled_features: np.ndarray,
    xgb_features: np.ndarray,
    target_returns: np.ndarray,
    label_indices: np.ndarray,
    sequence_length: int,
    target_threshold: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_values = []
    x_xgb_values = []
    y_values = []
    return_values = []
    for label_idx in label_indices:
        start_idx = int(label_idx) - sequence_length + 1
        end_idx = int(label_idx) + 1
        x_values.append(scaled_features[start_idx:end_idx])
        x_xgb_values.append(xgb_features[label_idx])
        next_return = float(target_returns[label_idx])
        if next_return > target_threshold:
            y_values.append(2.0)
        elif next_return < -target_threshold:
            y_values.append(0.0)
        else:
            y_values.append(1.0)
        return_values.append(next_return)
    return (
        np.asarray(x_values, dtype=np.float32),
        np.asarray(x_xgb_values, dtype=np.float32),
        np.asarray(y_values, dtype=np.float32),
        np.asarray(return_values, dtype=np.float32),
    )


def train_and_predict_fold(
    x_train: np.ndarray,
    x_train_xgb: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    x_test_xgb: np.ndarray,
    y_test: np.ndarray,
    sequence_length: int,
    feature_count: int,
    epochs: int,
    batch_size: int,
    verbose: int,
) -> np.ndarray:
    from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
    from .train_lstm import build_model
    import xgboost as xgb

    # Split train into train and validation to prevent future leakage
    split_idx = int(len(x_train) * 0.85)
    split_idx = max(1, split_idx)
    
    x_train_sub = x_train[:split_idx]
    y_train_sub = y_train[:split_idx]
    x_val_sub = x_train[split_idx:]
    y_val_sub = y_train[split_idx:]
    
    x_train_xgb_sub = x_train_xgb[:split_idx]
    x_val_xgb_sub = x_train_xgb[split_idx:]

    print("Training fold LSTM...")
    model = build_model(sequence_length=sequence_length, feature_count=feature_count)
    callbacks = [
        EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True),
        ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=3, min_lr=1e-6),
    ]
    model.fit(
        x_train_sub,
        y_train_sub,
        epochs=epochs,
        batch_size=batch_size,
        validation_data=(x_val_sub, y_val_sub),
        shuffle=False,
        callbacks=callbacks,
        verbose=verbose,
    )
    
    print("Training fold XGBoost...")
    xgb_model = xgb.XGBClassifier(
        n_estimators=1000,
        learning_rate=0.01,
        max_depth=6,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="multi:softprob",
        num_class=3,
        eval_metric="mlogloss",
        early_stopping_rounds=50,
        random_state=42
    )
    xgb_model.fit(
        x_train_xgb_sub,
        y_train_sub,
        eval_set=[(x_train_xgb_sub, y_train_sub), (x_val_xgb_sub, y_val_sub)],
        verbose=False
    )

    # Predict test
    lstm_probs_test = model.predict(x_test, verbose=0)
    xgb_probs_test = xgb_model.predict_proba(x_test_xgb)
    
    # Soft Voting Ensemble
    final_probs = (lstm_probs_test + xgb_probs_test) / 2.0
    return final_probs.astype(float)


def threshold_profitability_report(
    probabilities: np.ndarray,
    target_returns: np.ndarray,
    threshold_pairs: Sequence[tuple[float, float]] = THRESHOLD_PAIRS,
    fee_bps: float = 0.0,
) -> list[dict]:
    return [
        signal_profitability(
            probabilities=probabilities,
            target_returns=target_returns,
            buy_threshold=buy_threshold,
            sell_threshold=sell_threshold,
            fee_bps=fee_bps,
        )
        for buy_threshold, sell_threshold in threshold_pairs
    ]


def signal_profitability(
    probabilities: np.ndarray,
    target_returns: np.ndarray,
    buy_threshold: float,
    sell_threshold: float,
    fee_bps: float = 0.0,
) -> dict:
    probabilities = np.asarray(probabilities, dtype=float)
    target_returns = np.asarray(target_returns, dtype=float)
    prob_down = probabilities[:, 0]
    prob_up = probabilities[:, 2]
    positions = np.zeros(len(probabilities), dtype=float)
    positions[prob_up >= buy_threshold] = 1.0
    positions[prob_down >= sell_threshold] = -1.0
    signal_mask = positions != 0
    signal_returns = positions[signal_mask] * target_returns[signal_mask]
    net_returns = signal_returns - (fee_bps / 10000.0)
    buy_mask = positions == 1.0
    sell_mask = positions == -1.0

    return {
        "buy_threshold": buy_threshold,
        "sell_threshold": sell_threshold,
        "fee_bps": fee_bps,
        "sample_count": int(len(probabilities)),
        "signal_count": int(signal_mask.sum()),
        "buy_count": int(buy_mask.sum()),
        "sell_count": int(sell_mask.sum()),
        "coverage": _ratio(signal_mask.sum(), len(probabilities)),
        "avg_gross_return_per_signal": _nullable_mean(signal_returns),
        "avg_net_return_per_signal": _nullable_mean(net_returns),
        "median_net_return_per_signal": _nullable_median(net_returns),
        "cumulative_log_return": _nullable_sum(net_returns),
        "cumulative_return": _nullable_cumulative_return(net_returns),
        "win_rate": _nullable_mean((net_returns > 0).astype(float)),
        "buy_win_rate": _nullable_mean(
            (target_returns[buy_mask] - fee_bps / 10000.0 > 0).astype(float)
        ),
        "sell_win_rate": _nullable_mean(
            ((-target_returns[sell_mask]) - fee_bps / 10000.0 > 0).astype(float)
        ),
        "profit_factor": _profit_factor(net_returns),
        "max_drawdown": _max_drawdown(net_returns),
        "sharpe_per_signal": _sharpe(net_returns),
    }


def _ratio(numerator: int | np.integer, denominator: int) -> float:
    return float(numerator / denominator) if denominator else 0.0


def _nullable_mean(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    value = float(np.mean(values))
    return value if math.isfinite(value) else None


def _nullable_median(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    value = float(np.median(values))
    return value if math.isfinite(value) else None


def _nullable_sum(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    value = float(np.sum(values))
    return value if math.isfinite(value) else None


def _nullable_cumulative_return(values: np.ndarray) -> float | None:
    cumulative_log_return = _nullable_sum(values)
    if cumulative_log_return is None:
        return None
    return float(math.exp(cumulative_log_return) - 1.0)


def _profit_factor(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    gains = float(values[values > 0].sum())
    losses = float(values[values < 0].sum())
    if losses == 0:
        return None
    value = gains / abs(losses)
    return value if math.isfinite(value) else None


def _max_drawdown(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    equity = np.exp(np.cumsum(values))
    running_max = np.maximum.accumulate(equity)
    drawdowns = equity / running_max - 1.0
    value = float(drawdowns.min())
    return value if math.isfinite(value) else None


def _sharpe(values: np.ndarray) -> float | None:
    if len(values) < 2:
        return None
    std = float(np.std(values, ddof=1))
    if std == 0:
        return None
    value = float(np.mean(values) / std)
    return value if math.isfinite(value) else None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run walk-forward BTCUSDT backtest")
    parser.add_argument("--folds", type=int, default=_env_int("BACKTEST_FOLDS", 5))
    parser.add_argument(
        "--initial-train-ratio",
        type=float,
        default=_env_float("BACKTEST_INITIAL_TRAIN_RATIO", 0.50),
    )
    parser.add_argument("--test-size", type=int, default=_env_optional_int("BACKTEST_TEST_SIZE"))
    parser.add_argument("--step-size", type=int, default=_env_optional_int("BACKTEST_STEP_SIZE"))
    parser.add_argument("--fee-bps", type=float, default=_env_float("BACKTEST_FEE_BPS", 0.0))
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--verbose", type=int, default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = run_walk_forward_backtest(
        folds=args.folds,
        initial_train_ratio=args.initial_train_ratio,
        test_size=args.test_size,
        step_size=args.step_size,
        fee_bps=args.fee_bps,
        epochs=args.epochs,
        batch_size=args.batch_size,
        verbose=args.verbose,
        output_path=args.output,
    )
    print(json.dumps(report["overall_profitability"], indent=2, allow_nan=False))


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value else default


def _env_optional_int(name: str) -> int | None:
    value = os.getenv(name)
    return int(value) if value else None


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value else default


if __name__ == "__main__":
    main()
