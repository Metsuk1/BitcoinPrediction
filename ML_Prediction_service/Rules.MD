Create a Python microservice called ml-service.

Goal:
Train an LSTM model for BTCUSDT direction prediction and use a GARCH(1,1) model with Student's t-distribution to estimate volatility and produce a probabilistic price interval.

This service should:
- read historical Bitcoin daily candles from PostgreSQL
- train an LSTM model
- fit GARCH on log returns
- use latest real-time price from market_ticks
- return probabilistic forecast + price interval

-----------------------------------
DATABASE
-----------------------------------

PostgreSQL tables:

1) btc_daily_candles:
- date
- open_price
- high_price
- low_price
- close_price
- volume
- change_percent

2) market_ticks:
- symbol
- price
- volume
- source
- asset_type
- timestamp

Use environment variables:
DB_HOST
DB_PORT
DB_NAME
DB_USER
DB_PASSWORD

-----------------------------------
PROJECT STRUCTURE
-----------------------------------

ml-service/
  ├── src/
  │   ├── config.py
  │   ├── data_loader.py
  │   ├── preprocessing.py
  │   ├── train_lstm.py
  │   ├── garch_model.py
  │   ├── forecast.py
  │   ├── api.py
  │   └── main.py
  ├── models/
  ├── requirements.txt
  ├── .env.example
  └── README.md

-----------------------------------
DATA LOADER
-----------------------------------

- load btc_daily_candles sorted by date ASC
- load latest tick from market_ticks:

SELECT symbol, price, timestamp
FROM market_ticks
WHERE symbol = 'BTCUSDT'
ORDER BY timestamp DESC
LIMIT 1;

- fallback to latest close_price if no tick exists

-----------------------------------
PREPROCESSING
-----------------------------------

- use close_price only for MVP
- normalize with MinMaxScaler
- create sequences of 30 days
- binary target:
  target = 1 if close(t+1) > close(t) else 0

- split:
  70% train
  30% test
- no shuffle

-----------------------------------
LSTM MODEL
-----------------------------------

- Input shape: (30, 1)
- LSTM(50)
- Dense(1, activation='sigmoid')

compile:
- optimizer = Adam
- loss = binary_crossentropy
- metrics = accuracy

train:
- epochs = 20
- batch_size = 32

save:
- models/lstm_model.keras
- models/scaler.pkl

-----------------------------------
GARCH MODEL (VERY IMPORTANT)
-----------------------------------

- compute log returns:

r_t = ln(P_t / P_{t-1})

- IMPORTANT:
  multiply returns by 100 before fitting (numerical stability)

- use arch package:

model = arch_model(
    returns,
    vol='Garch',
    p=1,
    q=1,
    dist='t'
)

- fit model

- forecast next step volatility:

sigma = sqrt(forecast variance)

- divide sigma by 100 after forecasting

-----------------------------------
EXPECTED RETURN
-----------------------------------

expected_return μ_t is computed as:

μ_t = (prob_up - prob_down) * sigma

-----------------------------------
PRICE MODEL
-----------------------------------

future return:

r ~ t(μ_t, σ_t)

price transformation:

P = P0 * exp(r)

-----------------------------------
PRICE INTERVAL (CRITICAL)
-----------------------------------

Use Student's t-distribution critical value:

lower = P0 * exp(μ_t - t_critical * σ)
upper = P0 * exp(μ_t + t_critical * σ)

- use approx t_critical ≈ 2.0 for MVP

-----------------------------------
FORECAST PIPELINE
-----------------------------------

1. load last 30 close_price → LSTM → prob_up
2. prob_down = 1 - prob_up
3. load full history → GARCH → sigma
4. load current_price from market_ticks
5. compute μ_t
6. compute interval

-----------------------------------
SIGNAL
-----------------------------------

if prob_up >= 0.60 → BUY
if prob_up <= 0.40 → SELL
else → HOLD

-----------------------------------
API
-----------------------------------

GET /forecast

returns:

{
  "symbol": "BTCUSDT",
  "current_price": 76877.50,
  "current_price_source": "market_ticks",
  "timestamp": "...",
  "prob_up": 0.58,
  "prob_down": 0.42,
  "expected_return": 0.0056,
  "volatility": 0.035,
  "confidence": 0.95,
  "lower_bound": 72000,
  "upper_bound": 82000,
  "signal": "HOLD"
}

-----------------------------------
ERROR HANDLING
-----------------------------------

- if < 30 data points → error
- if GARCH fails → fallback to rolling std
- if model missing → return error
- DB connection errors

-----------------------------------
IMPORTANT RULES
-----------------------------------

- keep model simple (MVP)
- do NOT implement news
- do NOT implement KAN
- do NOT overcomplicate architecture

Goal:
Working LSTM + GARCH probabilistic forecasting pipeline.