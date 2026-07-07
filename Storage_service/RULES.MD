I have an existing Java Spring Boot Bybit parser that publishes normalized market data events to Kafka.

I need you to implement a new Java Spring Boot microservice called storage-service.

Goal:
The service must consume real-time BTCUSDT ticker messages from Kafka and store them in PostgreSQL.
It must also support importing historical BTC daily candles from a CSV file.

Kafka message format from topic market.tickers:
{
"symbol": "BTCUSDT",
"price": "68452.10",
"volume": "12345.678",
"source": "BYBIT",
"assetType": "CRYPTO",
"timestamp": "2026-04-23T08:30:15Z"
}

Historical CSV columns:
Date, Price, Open, High, Low, Vol., Change %

Mapping for CSV:
Date -> date
Price -> closePrice
Open -> openPrice
High -> highPrice
Low -> lowPrice
Vol. -> volume
Change % -> changePercent

Requirements:

1. Use Java Spring Boot.
2. Use Spring Kafka.
3. Use Spring Data JPA.
4. Use PostgreSQL.
5. Create two database tables:

Table 1: btc_daily_candles
Fields:
- date DATE primary key
- open_price NUMERIC
- high_price NUMERIC
- low_price NUMERIC
- close_price NUMERIC
- volume NUMERIC
- change_percent NUMERIC

Table 2: market_ticks
Fields:
- id BIGSERIAL primary key
- symbol VARCHAR(20)
- price NUMERIC
- volume NUMERIC
- source VARCHAR(20)
- asset_type VARCHAR(20)
- timestamp TIMESTAMPTZ

6. Create entity classes:
- BtcDailyCandle
- MarketTick

7. Create DTO for Kafka:
- MarketDataDto
  Fields:
- symbol
- price
- volume
- source
- assetType
- timestamp

8. Create Kafka consumer:
- listen to topic market.tickers
- deserialize JSON into MarketDataDto
- save only messages where symbol = BTCUSDT
- save the data into market_ticks table

9. Create CSV import service:
- read CSV file from path: data/btc_4y.csv
- parse columns: Date, Price, Open, High, Low, Vol., Change %
- convert volume values like 57.97K, 1.2M, 3.4B into numbers
- convert Change % like -2.24% into decimal number -2.24
- save rows into btc_daily_candles table
- ignore duplicates by date or update existing rows

10. Add REST endpoint:
    POST /api/import/btc-daily-candles
    This endpoint should trigger CSV import.

11. Add repositories:
- BtcDailyCandleRepository
- MarketTickRepository

12. Add application.yml:
- Kafka bootstrap servers
- Kafka consumer group id
- PostgreSQL connection
- Hibernate ddl-auto update

13. Add Docker support:
- Dockerfile
- docker-compose.yml with PostgreSQL and storage-service

14. Add README.md:
- how to run PostgreSQL
- how to run the service
- how to import CSV
- how Kafka topic should look

15. Use clean layered architecture:
    controller/
    service/
    kafka/
    dto/
    entity/
    repository/
    config/

16. Add logging:
- when Kafka message is received
- when market tick is saved
- when CSV import starts and finishes
- how many rows were imported

Do not overcomplicate.
Do not implement ML yet.
This service is only for storage:
Kafka market.tickers -> market_ticks
CSV historical BTC candles -> btc_daily_candles