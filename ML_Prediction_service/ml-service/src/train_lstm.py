import json
import math

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from .config import MODELS_DIR, get_settings
from .data_loader import load_candles
from .preprocessing import build_training_data


def build_model(sequence_length: int = 30, feature_count: int = 1):
    from tensorflow.keras.layers import Dense, Dropout, LSTM
    from tensorflow.keras.models import Sequential
    from tensorflow.keras.optimizers import Adam

    model = Sequential(
        [
            LSTM(64, return_sequences=True, input_shape=(sequence_length, feature_count)),
            Dropout(0.25),
            LSTM(32),
            Dropout(0.25),
            Dense(16, activation="relu"),
            Dense(3, activation="softmax"),
        ]
    )
    model.compile(
        optimizer=Adam(learning_rate=0.001),
        loss="sparse_categorical_crossentropy",
        metrics=[
            "accuracy",
        ],
    )
    return model


def train() -> dict:
    from tensorflow.keras.callbacks import (
        EarlyStopping,
        ModelCheckpoint,
        ReduceLROnPlateau,
    )

    settings = get_settings()
    candles = load_candles(settings)
    data = build_training_data(
        candles,
        sequence_length=settings.sequence_length,
        train_split=settings.train_split,
        target_threshold=settings.target_threshold,
    )

    feature_count = len(data.feature_columns)
    model = build_model(settings.sequence_length, feature_count)
    
    # Split train into train and val to keep test set strictly unseen
    split_idx = int(len(data.x_train) * 0.85)
    split_idx = max(1, split_idx)
    x_train_sub = data.x_train[:split_idx]
    y_train_sub = data.y_train[:split_idx]
    x_val_sub = data.x_train[split_idx:]
    y_val_sub = data.y_train[split_idx:]
    
    validation_data = (x_val_sub, y_val_sub) if len(x_val_sub) > 0 else None

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    monitor = "val_loss" if validation_data is not None else "loss"
    callbacks = [
        EarlyStopping(monitor=monitor, patience=8, restore_best_weights=True),
        ReduceLROnPlateau(monitor=monitor, factor=0.5, patience=4, min_lr=1e-6),
        ModelCheckpoint(
            filepath=settings.lstm_model_path,
            monitor=monitor,
            save_best_only=True,
        ),
    ]

    history = model.fit(
        x_train_sub,
        y_train_sub,
        epochs=settings.lstm_epochs,
        batch_size=settings.lstm_batch_size,
        validation_data=validation_data,
        shuffle=False,
        callbacks=callbacks,
        verbose=settings.lstm_verbose,
    )

    joblib.dump(data.scaler, settings.scaler_path)
    settings.feature_metadata_path.write_text(
        json.dumps(
            {
                "feature_columns": list(data.feature_columns),
                "sequence_length": settings.sequence_length,
                "feature_count": feature_count,
                "symbol": settings.symbol,
                "timeframe": settings.timeframe,
                "candle_table": settings.candle_table,
                "target_threshold": settings.target_threshold,
                "buy_threshold": settings.buy_threshold,
                "sell_threshold": settings.sell_threshold,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    model.save(settings.lstm_model_path)

    test_probabilities = model.predict(data.x_test, verbose=0)
    evaluation = evaluate_predictions(
        y_true=data.y_test,
        probabilities=test_probabilities,
        target_returns=data.test_target_returns,
        target_threshold=settings.target_threshold,
    )
    calibration = build_calibration(
        probabilities=test_probabilities,
        target_returns=data.test_target_returns,
    )

    metrics = {
        "symbol": settings.symbol,
        "timeframe": settings.timeframe,
        "candle_table": settings.candle_table,
        "target_threshold": settings.target_threshold,
        "samples_train": int(len(data.x_train)),
        "samples_test": int(len(data.x_test)),
        "feature_count": feature_count,
        "feature_columns": list(data.feature_columns),
        "model_path": str(settings.lstm_model_path),
        "scaler_path": str(settings.scaler_path),
        "feature_metadata_path": str(settings.feature_metadata_path),
        "metrics_path": str(settings.metrics_path),
        "calibration_path": str(settings.calibration_path),
        "final_loss": float(history.history["loss"][-1]),
        **evaluation,
    }
    if "accuracy" in history.history:
        metrics["final_accuracy"] = float(history.history["accuracy"][-1])
    if "val_loss" in history.history:
        metrics["final_val_loss"] = float(history.history["val_loss"][-1])
    if "val_accuracy" in history.history:
        metrics["final_val_accuracy"] = float(history.history["val_accuracy"][-1])

    settings.metrics_path.write_text(
        json.dumps(metrics, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    settings.calibration_path.write_text(
        json.dumps(calibration, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    return metrics


def evaluate_predictions(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    target_returns: np.ndarray,
    target_threshold: float,
) -> dict:
    y_true_int = y_true.astype(int)
    y_pred = np.argmax(probabilities, axis=1)
    
    classes, counts = np.unique(y_true_int, return_counts=True)
    majority_class = classes[np.argmax(counts)] if len(classes) > 0 else 0
    majority_pred = np.full_like(y_true_int, majority_class)

    metrics = {
        "majority_baseline_accuracy": _safe_metric(accuracy_score, y_true_int, majority_pred),
        "raw_accuracy": _safe_metric(accuracy_score, y_true_int, y_pred),
        "precision_macro": _safe_metric(
            precision_score, y_true_int, y_pred, average="macro", zero_division=0
        ),
        "recall_macro": _safe_metric(
            recall_score, y_true_int, y_pred, average="macro", zero_division=0
        ),
        "f1_macro": _safe_metric(
            f1_score, y_true_int, y_pred, average="macro", zero_division=0
        ),
        "threshold_report": [],
    }

    for threshold in [0.50, 0.55, 0.60, 0.65]:
        metrics["threshold_report"].append(
            _threshold_row(
                probabilities=probabilities,
                target_returns=target_returns,
                buy_threshold=threshold,
                sell_threshold=threshold,
                target_threshold=target_threshold,
            )
        )
    return metrics


def build_calibration(
    probabilities: np.ndarray,
    target_returns: np.ndarray,
    bucket_size: float = 0.10,
) -> dict:
    prob_up_array = np.asarray(probabilities[:, 2], dtype=float)
    target_returns = np.asarray(target_returns, dtype=float)
    buckets = []
    bucket_count = int(round(1.0 / bucket_size))
    for index in range(bucket_count):
        lower = round(index * bucket_size, 10)
        upper = round((index + 1) * bucket_size, 10)
        if index == bucket_count - 1:
            mask = (prob_up_array >= lower) & (prob_up_array <= upper)
        else:
            mask = (prob_up_array >= lower) & (prob_up_array < upper)
        returns = target_returns[mask]
        buckets.append(
            {
                "prob_min": lower,
                "prob_max": upper,
                "count": int(len(returns)),
                "avg_next_return": _nullable_mean(returns),
                "observed_up_rate": _nullable_mean((returns > 0).astype(float)),
            }
        )
    return {"bucket_size": bucket_size, "buckets": buckets}


def _threshold_row(
    probabilities: np.ndarray,
    target_returns: np.ndarray,
    buy_threshold: float,
    sell_threshold: float,
    target_threshold: float,
) -> dict:
    prob_down = probabilities[:, 0]
    prob_up = probabilities[:, 2]
    buy_mask = prob_up >= buy_threshold
    sell_mask = prob_down >= sell_threshold
    signal_mask = buy_mask | sell_mask
    sample_count = len(probabilities)
    return {
        "buy_threshold": buy_threshold,
        "sell_threshold": sell_threshold,
        "buy_count": int(buy_mask.sum()),
        "sell_count": int(sell_mask.sum()),
        "signal_coverage": float(signal_mask.sum() / sample_count) if sample_count else 0.0,
        "buy_win_rate": _nullable_mean((target_returns[buy_mask] > target_threshold).astype(float)),
        "sell_win_rate": _nullable_mean((target_returns[sell_mask] < -target_threshold).astype(float)),
        "buy_avg_next_4h_return": _nullable_mean(target_returns[buy_mask]),
        "sell_avg_next_4h_return": _nullable_mean(target_returns[sell_mask]),
    }


def _safe_metric(metric_fn, *args, **kwargs) -> float | None:
    try:
        value = float(metric_fn(*args, **kwargs))
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def _nullable_mean(values: np.ndarray) -> float | None:
    if len(values) == 0:
        return None
    value = float(np.mean(values))
    if not math.isfinite(value):
        return None
    return value


if __name__ == "__main__":
    print(train())
