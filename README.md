# BitcoinPrediction

Monorepo for BTCUSDT market data ingestion, storage, and next 4h ML forecasting.

## Services

- `Bybit_service` publishes Bybit market ticker events to Kafka topic `market.tickers`.
- `Storage_service` consumes Kafka and stores ticker data in PostgreSQL table `market_ticks`. It also imports hourly BTC candles into `btc_hourly_candles` and 4h BTC candles into `btc_4h_candles`.
- `ML_Prediction_service/ml-service` reads PostgreSQL only. It trains an LSTM signal model on 4h BTC candles, estimates volatility with GARCH/rolling returns, and serves `GET /forecast`.

Runtime flow:

```text
Bybit_service -> Kafka -> Storage_service -> PostgreSQL -> ml-service
```

## How It Works

The system is split into ingestion, storage, and forecasting layers.

`Bybit_service` connects to Bybit market data sources and publishes normalized ticker events to Kafka. For the current MVP, the important topic is:

```text
market.tickers
```

Ticker event shape:

```json
{
  "symbol": "BTCUSDT",
  "price": "68452.10",
  "volume": "12345.678",
  "source": "BYBIT",
  "assetType": "CRYPTO",
  "timestamp": "2026-04-23T08:30:15Z"
}
```

`Storage_service` consumes `market.tickers` and writes BTCUSDT ticks to PostgreSQL table `market_ticks`. It also imports historical hourly candles from CSV into `btc_hourly_candles`.
It can also import historical 4h candles from CSV into `btc_4h_candles`.

`ml-service` never reads Kafka directly. It only reads PostgreSQL:

```text
btc_4h_candles     -> historical 4h candles for LSTM and GARCH
market_ticks       -> latest real-time BTCUSDT price
```

This keeps the ML API simple: Kafka can restart or lag independently, while `/forecast` only depends on the current database state.

## Database Tables

`btc_4h_candles` is used for model training and volatility estimation by default. The ML service reads:

```sql
SELECT open_time, open_price, high_price, low_price, close_price, volume,
       quote_volume, trades, taker_buy_base, taker_buy_quote
FROM btc_4h_candles
ORDER BY open_time ASC;
```

Validation in `ml-service`:

- parses `open_time` as timestamp
- drops duplicates by `open_time`
- rejects missing or invalid `close_price`
- logs a warning if there are fewer than 1000 rows
- returns an error if there are fewer than the trained sequence length of engineered feature rows for forecasting

`market_ticks` is used for the latest current price:

```sql
SELECT symbol, price, timestamp
FROM market_ticks
WHERE symbol = 'BTCUSDT'
ORDER BY timestamp DESC
LIMIT 1;
```

If no market tick exists yet, `ml-service` falls back to the latest 4h `close_price`.

## ML Logic

The model predicts reliable BUY/SELL/HOLD signals for the next BTCUSDT 4h candle.

Training data:

- source: `btc_4h_candles`
- features: returns, local activity z-scores, volatility features, RSI, and MACD
- window: last `60` four-hour engineered feature rows by default
- target: `UP` if next 4h log return is above `+0.002`, `DOWN` if below `-0.002`; neutral candles are excluded from binary training
- split: 70% train, 30% test
- shuffle: disabled

LSTM architecture:

```text
Input shape: (60, feature_count)
LSTM/Dropout/LSTM/Dropout/Dense
Dense(1, activation="sigmoid")
```

The output is `prob_up`, the probability that the next 4h candle clears the upward target threshold.

GARCH logic:

- uses 4h `close_price`
- computes log returns: `ln(P_t / P_{t-1})`
- multiplies returns by `100` before fitting for numerical stability
- fits `GARCH(1,1)` with Student's t-distribution
- forecasts next-step volatility
- divides sigma by `100` after forecasting
- falls back to rolling standard deviation if GARCH fitting fails

Forecast formula:

```text
prob_down = 1 - prob_up
HOLD expected_return = 0
BUY/SELL expected_return = calibrated bucket average return
fallback expected_return = (2 * prob_up - 1) * sigma

lower = current_price * exp(expected_return - 2.0 * sigma)
upper = current_price * exp(expected_return + 2.0 * sigma)
```

Signal logic:

```text
prob_up >= 0.60 -> BUY
prob_up <= 0.40 -> SELL
otherwise       -> HOLD
```

## Request Lifecycle

When `GET /forecast` is called:

1. `ml-service` loads 4h candles from `btc_4h_candles`.
2. It loads `models/lstm_model_4h.h5`, `models/scaler_4h.pkl`, `models/features_4h.json`, and optional `models/calibration_4h.json`.
3. It builds the latest 60-candle engineered feature sequence by default.
4. LSTM predicts `prob_up`.
5. GARCH estimates next-4h volatility.
6. It loads the latest BTCUSDT price from `market_ticks`.
7. It calculates calibrated expected return and probabilistic price interval.
8. It returns the next 4h forecast.

## First Setup

Create a root `.env` from the example:

```powershell
Copy-Item .env.example .env
```

Adjust credentials if needed. The defaults are usable for local Docker.

## Start Infrastructure

```powershell
docker compose up -d postgres pgadmin zookeeper kafka kafka-ui
```

Useful local URLs:

- PostgreSQL: `localhost:5435`
- pgAdmin: `http://localhost:5050`
- Kafka UI: `http://localhost:8090`

## Start Storage And Bybit Services

```powershell
docker compose up -d storage-service bybit-service
```

The storage service creates database tables through Hibernate.

## Import Hourly Candles

After `storage-service` is running, import the bundled hourly CSV:

```powershell
curl -X POST http://localhost:8080/api/import/btc-hourly-candles
```

Check count in PostgreSQL:

```sql
SELECT COUNT(*) FROM btc_hourly_candles;
```

## Import 4h Candles

After `storage-service` is running, import the bundled 4h CSV:

```powershell
curl -X POST http://localhost:8080/api/import/btc-4h-candles
```

Check count in PostgreSQL:

```sql
SELECT COUNT(*) FROM btc_4h_candles;
```

## Train ML Model

Run training after `btc_4h_candles` is populated:

```powershell
docker compose --profile train run --rm ml-train
```

Training writes these artifacts into the shared `ml-models` Docker volume:

- `models/lstm_model_4h.h5`
- `models/scaler_4h.pkl`
- `models/features_4h.json`
- `models/metrics_4h.json`
- `models/calibration_4h.json`

## Walk-Forward Backtest

Run a walk-forward backtest after `btc_4h_candles` is populated:

```powershell
docker compose --profile backtest run --rm ml-backtest
```

The backtest retrains on expanding historical windows, tests on the next unseen
window, and writes:

- `models/backtest_4h.json`

The report includes per-fold and overall ML metrics plus signal profitability
for several BUY/SELL thresholds: signal coverage, BUY/SELL counts, gross/net
return per signal, cumulative return, win rate, profit factor, max drawdown,
and Sharpe per signal. Set `BACKTEST_FEE_BPS` in `.env` to include transaction
cost in the net profitability numbers.

## Start ML API

```powershell
docker compose up -d ml-service
```

Check:

```powershell
curl http://localhost:8000/health
curl http://localhost:8000/forecast
```

The forecast response is for the next 4h candle and includes:

- `timeframe: "4h"`
- `prob_up`
- `prob_down`
- `volatility`
- `expected_return`
- `interval_center`
- `lower_bound`
- `upper_bound`
- `signal`
- `signal_confidence`
- `target_threshold`

## Normal Local Run Order

```powershell
docker compose up -d postgres pgadmin zookeeper kafka kafka-ui
docker compose up -d storage-service bybit-service
curl -X POST http://localhost:8080/api/import/btc-4h-candles
docker compose --profile train run --rm ml-train
docker compose up -d ml-service
```

## Notes

- `ml-service` does not consume Kafka directly.
- If `/forecast` returns `current_price_source: "btc_4h_candles"`, then `market_ticks` has no fresh `BTCUSDT` tick yet.
- Do not train the model on every API container start; use the `ml-train` profile job when retraining is needed.
