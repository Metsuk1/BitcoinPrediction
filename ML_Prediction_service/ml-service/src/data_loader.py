from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import logging
from typing import Optional

import pandas as pd
try:
    import psycopg
    from psycopg.rows import dict_row
except ModuleNotFoundError:
    psycopg = None
    dict_row = None

from .config import Settings


logger = logging.getLogger(__name__)


class DatabaseError(RuntimeError):
    """Raised when PostgreSQL data cannot be loaded."""


@dataclass(frozen=True)
class LatestPrice:
    symbol: str
    price: float
    source: str
    timestamp: datetime | date | str


def load_candles(settings: Settings) -> pd.DataFrame:
    query = f"""
        SELECT
            open_time,
            open_price,
            high_price,
            low_price,
            close_price,
            volume,
            quote_volume,
            trades,
            taker_buy_base,
            taker_buy_quote
        FROM {settings.candle_table}
        ORDER BY open_time ASC;
    """

    try:
        with _connect(settings) as conn:
            rows = conn.execute(query).fetchall()
    except Exception as exc:
        raise DatabaseError(f"Failed to load {settings.candle_table}: {exc}") from exc

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["open_time"] = pd.to_datetime(df["open_time"], errors="coerce")
    if df["open_time"].isna().any():
        raise DatabaseError(f"{settings.candle_table} contains invalid open_time values")

    numeric_columns = [
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "quote_volume",
        "trades",
        "taker_buy_base",
        "taker_buy_quote",
    ]
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    required_columns = ["open_price", "high_price", "low_price", "close_price"]
    invalid_required = df[required_columns].isna().any()
    if invalid_required.any():
        missing = ", ".join(invalid_required[invalid_required].index)
        raise DatabaseError(f"{settings.candle_table} contains missing values: {missing}")

    df = (
        df.drop_duplicates(subset=["open_time"], keep="last")
        .sort_values("open_time", ascending=True)
        .reset_index(drop=True)
    )

    if len(df) < 1000:
        logger.warning("%s has fewer than 1000 rows: %s", settings.candle_table, len(df))

    return df


def load_hourly_candles(settings: Settings) -> pd.DataFrame:
    return load_candles(settings)


def load_latest_tick(settings: Settings) -> Optional[LatestPrice]:
    query = """
        SELECT symbol, price, timestamp
        FROM market_ticks
        WHERE symbol = %s
        ORDER BY timestamp DESC
        LIMIT 1;
    """

    try:
        with _connect(settings) as conn:
            row = conn.execute(query, (settings.symbol,)).fetchone()
    except Exception as exc:
        raise DatabaseError(f"Failed to load latest market tick: {exc}") from exc

    if not row:
        return None

    return LatestPrice(
        symbol=row["symbol"],
        price=_to_float(row["price"]),
        source="market_ticks",
        timestamp=row["timestamp"],
    )


def get_current_price(settings: Settings, candles: pd.DataFrame) -> LatestPrice:
    latest_tick = load_latest_tick(settings)
    if latest_tick:
        return latest_tick

    if candles.empty:
        raise DatabaseError(
            f"No market tick and no {settings.candle_table} fallback available"
        )

    latest_candle = candles.iloc[-1]
    return LatestPrice(
        symbol=settings.symbol,
        price=float(latest_candle["close_price"]),
        source=settings.candle_table,
        timestamp=latest_candle["open_time"].to_pydatetime(),
    )


def _connect(settings: Settings):
    if psycopg is None:
        raise DatabaseError(
            "Missing psycopg dependency. Install requirements.txt before connecting to PostgreSQL."
        )
    return psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        row_factory=dict_row,
    )


def _to_float(value: float | Decimal | int | str) -> float:
    return float(value)
