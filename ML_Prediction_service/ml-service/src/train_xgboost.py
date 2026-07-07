import json
from pathlib import Path
import joblib
import numpy as np
import xgboost as xgb
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

from .config import MODELS_DIR, get_settings
from .data_loader import load_candles
from .preprocessing import build_training_data
from .train_lstm import _safe_metric, _threshold_row

def train_xgboost() -> dict:
    settings = get_settings()
    candles = load_candles(settings)
    data = build_training_data(
        candles,
        sequence_length=settings.sequence_length,
        train_split=settings.train_split,
        target_threshold=settings.target_threshold,
    )

    feature_count = data.x_train_xgb.shape[1]
    
    # Define XGBoost model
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

    split_idx = int(len(data.x_train_xgb) * 0.85)
    split_idx = max(1, split_idx)
    x_train_xgb_sub = data.x_train_xgb[:split_idx]
    y_train_sub = data.y_train[:split_idx]
    x_val_xgb_sub = data.x_train_xgb[split_idx:]
    y_val_sub = data.y_train[split_idx:]

    eval_set = [(x_train_xgb_sub, y_train_sub)]
    if len(x_val_xgb_sub) > 0:
        eval_set.append((x_val_xgb_sub, y_val_sub))

    print("Training XGBoost...")
    xgb_model.fit(
        x_train_xgb_sub,
        y_train_sub,
        eval_set=eval_set,
        verbose=100
    )

    # Save model
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    xgb_model_path = MODELS_DIR / "xgboost_model.json"
    xgb_model.save_model(xgb_model_path)

    test_probabilities = xgb_model.predict_proba(data.x_test_xgb)
    
    # Evaluate
    y_true_int = data.y_test
    y_pred = np.argmax(test_probabilities, axis=1)
    
    metrics = {
        "model": "xgboost",
        "symbol": settings.symbol,
        "timeframe": settings.timeframe,
        "samples_train": int(len(data.x_train_xgb)),
        "samples_test": int(len(data.x_test_xgb)),
        "raw_accuracy": _safe_metric(accuracy_score, y_true_int, y_pred),
        "precision_macro": _safe_metric(precision_score, y_true_int, y_pred, average="macro", zero_division=0),
        "recall_macro": _safe_metric(recall_score, y_true_int, y_pred, average="macro", zero_division=0),
        "f1_macro": _safe_metric(f1_score, y_true_int, y_pred, average="macro", zero_division=0),
        "threshold_report": []
    }

    for threshold in [0.50, 0.55, 0.60, 0.65]:
        metrics["threshold_report"].append(
            _threshold_row(
                probabilities=test_probabilities,
                target_returns=data.test_target_returns,
                buy_threshold=threshold,
                sell_threshold=threshold,
                target_threshold=settings.target_threshold,
            )
        )

    metrics_path = MODELS_DIR / "xgboost_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, allow_nan=False), encoding="utf-8")

    return metrics

if __name__ == "__main__":
    print(train_xgboost())
