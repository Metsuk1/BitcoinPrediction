# ml-service

Python microservice for BTCUSDT next 4h candle signal and interval forecasting.

The MVP uses:

- PostgreSQL historical candles from `btc_4h_candles` by default
- latest real-time price from `market_ticks`
- LSTM binary signal model for the next 4h candle using engineered candle features
- GARCH(1,1) with Student's t-distribution for next-candle volatility
- fallback rolling standard deviation if GARCH fitting fails

## Structure

```text
ml-service/
  src/
    config.py
    data_loader.py
    preprocessing.py
    train_lstm.py
    garch_model.py
    forecast.py
    api.py
    main.py
  models/
  requirements.txt
  .env.example
  README.md
```

## Setup

```bash
cd ml-service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill `.env` with PostgreSQL credentials:

```text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=your_database
DB_USER=your_user
DB_PASSWORD=your_password
TIMEFRAME=4h
SEQUENCE_LENGTH=60
TARGET_THRESHOLD=0.002
BUY_THRESHOLD=0.60
SELL_THRESHOLD=0.40
BACKTEST_FOLDS=5
BACKTEST_INITIAL_TRAIN_RATIO=0.50
BACKTEST_FEE_BPS=0.0
```

Supported `TIMEFRAME` values:

- `4h` -> `btc_4h_candles`
- `1h` -> `btc_hourly_candles`

## Train

```bash
python -m src.train_lstm
```

This writes:

- `models/lstm_model_4h.h5`
- `models/scaler_4h.pkl`
- `models/features_4h.json`
- `models/metrics_4h.json`
- `models/calibration_4h.json`

## Walk-Forward Backtest

```bash
python -m src.backtest --folds 5 --fee-bps 10
```

The backtest retrains the LSTM on expanding time windows and tests on the next
unseen window. It writes:

- `models/backtest_4h.json`

The report includes per-fold and overall ML metrics plus signal profitability
for `0.55/0.45`, `0.58/0.42`, `0.60/0.40`, and `0.65/0.35` thresholds:

- signal coverage
- BUY/SELL counts
- gross and net return per signal
- cumulative return
- win rate
- profit factor
- max drawdown
- Sharpe per signal

## Run API

```bash
python -m src.main
```

Then call:

```bash
curl http://localhost:8000/forecast
```

## Forecast response

```json
{
  "symbol": "BTCUSDT",
  "timeframe": "4h",
  "current_price": 76877.5,
  "current_price_source": "market_ticks",
  "timestamp": "2026-04-30T12:00:00",
  "prob_up": 0.58,
  "prob_down": 0.42,
  "signal": "HOLD",
  "signal_confidence": "neutral",
  "feature_count": 23,
  "expected_return": 0.0,
  "interval_center": 76877.5,
  "volatility": 0.035,
  "volatility_model": "garch_t",
  "confidence": 0.95,
  "lower_bound": 72000,
  "upper_bound": 82000,
  "target_threshold": 0.002
}
```

## Error behavior

- fewer than the trained sequence length of engineered feature rows for forecast: HTTP 422
- missing model, scaler, or feature metadata: HTTP 503
- PostgreSQL connection/query failure: HTTP 503
- GARCH failure: rolling standard deviation fallback
- fewer than 1000 candle rows: warning in service logs

## Notes

- The LSTM uses returns, local activity, volatility, RSI, and MACD features.
- With `TIMEFRAME=4h`, sequences are 60 four-hour candles long by default.
- The binary target excludes neutral candles: `UP` when next 4h log return is above `+0.002`, `DOWN` when below `-0.002`.
- Train/test split is time ordered, no shuffle.
- The feature scaler is fitted only on the train-period input rows and is reused for forecast.
- `features_4h.json` stores the feature order, sequence length, and target threshold required by forecast.
- `metrics_4h.json` stores majority baseline, ROC-AUC, PR-AUC, precision, recall, F1, and signal threshold reports.
- `calibration_4h.json` stores probability buckets used to shift BUY/SELL interval centers.
- HOLD forecasts keep `expected_return=0` and `interval_center=current_price`; BUY/SELL forecasts use calibrated expected return when available, otherwise `(2 * prob_up - 1) * sigma`.
- GARCH uses log returns multiplied by 100 before fitting and divides the forecast sigma by 100 after fitting.
- Duplicate candles are dropped by `open_time`.
- Missing `close_price` values are rejected.
