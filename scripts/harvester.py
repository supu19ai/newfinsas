"""
Task 1.4 — UDIE Python Harvester
Fetches OHLCV candles via yfinance, writes to:
  - ClickHouse: default.technical_candles
  - Redpanda:   market-data topic (JSON)

Usage:
  pip install yfinance clickhouse-driver kafka-python psycopg2-binary
  python scripts/harvester.py [--uii EQ.US.AAPL] [--period 7d] [--interval 1d]
"""

import argparse
import json
import logging
import sys
from datetime import timezone

import yfinance as yf
from clickhouse_driver import Client as CHClient
from kafka import KafkaProducer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ── config ────────────────────────────────────────────────────────────────────
CH_HOST = "localhost"
CH_PORT = 19000          # remapped; host :9000 owned by Zscaler
KAFKA_BOOTSTRAP = "localhost:19092"

# Maps UII → yfinance ticker (mirrors platform.metadata table)
UII_TO_TICKER = {
    "EQ.US.AAPL":    "AAPL",
    "EQ.US.MSFT":    "MSFT",
    "EQ.US.TSLA":    "TSLA",
    "EQ.IN.SBIN":    "SBIN.NS",
    "EQ.IN.RELIANCE":"RELIANCE.NS",
    "EQ.IN.INFY":    "INFY.NS",
    "CR.XX.BTC":     "BTC-USD",
    "CR.XX.ETH":     "ETH-USD",
}

# ── fetch ─────────────────────────────────────────────────────────────────────

def fetch_candles(uii: str, period: str, interval: str) -> list[dict]:
    ticker = UII_TO_TICKER.get(uii)
    if not ticker:
        raise ValueError(f"No yfinance ticker for {uii}")

    log.info("Fetching %s (%s) period=%s interval=%s", uii, ticker, period, interval)
    df = yf.download(ticker, period=period, interval=interval,
                     auto_adjust=True, progress=False, multi_level_index=False)
    if df.empty:
        log.warning("No data returned for %s", ticker)
        return []

    rows = []
    for ts, row in df.iterrows():
        # yfinance returns tz-aware or tz-naive depending on interval
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        rows.append({
            "uii":        uii,
            "ts":         ts.astimezone(timezone.utc),
            "timeframe":  interval,
            "open":       float(row["Open"]),
            "high":       float(row["High"]),
            "low":        float(row["Low"]),
            "close":      float(row["Close"]),
            "volume":     float(row["Volume"]),
        })
    log.info("Fetched %d candles for %s", len(rows), uii)
    return rows

# ── write ─────────────────────────────────────────────────────────────────────

def write_clickhouse(rows: list[dict], ch: CHClient) -> None:
    if not rows:
        return
    ch.execute(
        "INSERT INTO default.technical_candles "
        "(uii, ts, timeframe, open, high, low, close, volume) VALUES",
        [
            (r["uii"], r["ts"], r["timeframe"],
             r["open"], r["high"], r["low"], r["close"], r["volume"])
            for r in rows
        ],
    )
    log.info("Wrote %d rows to ClickHouse", len(rows))


def write_kafka(rows: list[dict], producer: KafkaProducer) -> None:
    if not rows:
        return
    for r in rows:
        payload = {**r, "ts": r["ts"].isoformat()}
        producer.send("market-data", value=payload, key=r["uii"].encode())
    producer.flush()
    log.info("Published %d messages to Redpanda market-data", len(rows))

# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="UDIE harvester")
    parser.add_argument("--uii",      default="EQ.US.AAPL",
                        help="UII to harvest (or 'all')")
    parser.add_argument("--period",   default="30d",
                        help="yfinance period string, e.g. 7d, 30d, 1y")
    parser.add_argument("--interval", default="1d",
                        help="yfinance interval string, e.g. 1m, 1h, 1d")
    parser.add_argument("--kafka-only", action="store_true",
                        help="Skip ClickHouse write (useful for testing)")
    args = parser.parse_args()

    uii_list = list(UII_TO_TICKER.keys()) if args.uii == "all" else [args.uii]

    ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        value_serializer=lambda v: json.dumps(v).encode(),
        request_timeout_ms=10000,
    )

    total = 0
    for uii in uii_list:
        try:
            rows = fetch_candles(uii, args.period, args.interval)
            if not args.kafka_only:
                write_clickhouse(rows, ch)
            write_kafka(rows, producer)
            total += len(rows)
        except Exception as e:
            log.error("Failed %s: %s", uii, e)

    producer.close()
    log.info("Harvester done. Total candles: %d", total)


if __name__ == "__main__":
    main()
