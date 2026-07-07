# storage-service

Java Spring Boot service for storing normalized BTCUSDT market data.

It consumes real-time ticker messages from Kafka topic `market.tickers` and stores them in PostgreSQL table `market_ticks`.
It also imports historical BTC daily candles from `data/btc_4y.csv` into `btc_daily_candles`
BTC hourly candles from `data/btc_1h.csv` into `btc_hourly_candles`,
and BTC 4h candles from `data/BTCUSDT_4h_5years.csv` into `btc_4h_candles`.

## Run with Docker Compose

Put the CSV file at:

```text
data/btc_4y.csv
data/btc_1h.csv
data/BTCUSDT_4h_5years.csv
```

Start PostgreSQL, Kafka, and the service:

```bash
docker compose up --build
```

Defaults:

```text
PostgreSQL database: market_data
PostgreSQL user: postgres
PostgreSQL password: postgres
PostgreSQL host port: 5435
Kafka inside Docker: kafka:9092
Kafka from host: localhost:9092
Service URL: http://localhost:8080
```

## Run the Service Locally

Start only infrastructure:

```bash
docker compose up postgres kafka zookeeper
```

Run the app:

```bash
mvn spring-boot:run
```

Local defaults are already configured in `src/main/resources/application.yml`:

```text
SPRING_DATASOURCE_URL=jdbc:postgresql://localhost:5435/market_data
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
```

## Import BTC Daily Candles

CSV columns must be:

```text
Date, Price, Open, High, Low, Vol., Change %
```

Date format:

```text
M/d/yyyy
```

Examples:

```text
4/27/2026
4/7/2026
```

Trigger import:

```bash
curl -X POST http://localhost:8080/api/import/btc-daily-candles
```

Example response:

```json
{
  "importedRows": 1000
}
```

The importer supports quoted CSV values with comma thousands separators, for example `"76,877.50"`.
Volume suffixes are converted as `K = * 1000`, `M = * 1000000`, `B = * 1000000000`.
Change percent values like `-2.24%` are stored as `-2.24`.

Rows with an existing `Date` update the existing candle because `date` is the primary key.

## Import BTC Hourly Candles

Place the hourly CSV file at:

```text
data/btc_1h.csv
```

CSV columns must be:

```text
open_time, open, high, low, close, volume, close_time, quote_volume, trades, taker_buy_base, taker_buy_quote, ignore
```

Date format:

```text
M/d/yyyy H:mm
```

Examples:

```text
5/1/2022 17:00
12/31/2025 23:00
```

Trigger import:

```bash
curl -X POST http://localhost:8080/api/import/btc-hourly-candles
```

Example response:

```json
{
  "insertedRows": 1000,
  "updatedRows": 0,
  "skippedRows": 0
}
```

Rows with an existing `open_time` update the existing candle because `open_time` is the primary key.

## Import BTC 4h Candles

Place the 4h CSV file at:

```text
data/BTCUSDT_4h_5years.csv
```

CSV columns must be:

```text
open_time, open, high, low, close, volume, close_time, quote_volume, trades, taker_buy_base, taker_buy_quote, ignore
```

Trigger import:

```bash
curl -X POST http://localhost:8080/api/import/btc-4h-candles
```

Example response:

```json
{
  "insertedRows": 1000,
  "updatedRows": 0,
  "skippedRows": 0
}
```

Rows with an existing `open_time` update the existing candle because `open_time` is the primary key.

## Kafka Topic

Topic:

```text
market.tickers
```

Message format:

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

Only messages where `symbol` is `BTCUSDT` are saved.
