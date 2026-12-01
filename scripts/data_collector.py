"""
Sprint 6 — Data Collector
APScheduler loop that harvests OHLCV data on a schedule and writes job/stats
records to PostgreSQL so the UI can display collection status.

Schedules:
  - 1d  : Mon–Fri 18:30 IST / 17:00 ET (EOD after both markets close)
  - 1h  : every 60 min during market hours
  - 15m : every 15 min during market hours

Manual trigger via Redis pub/sub channel "dc:run_now":
  redis-cli publish dc:run_now '{"uii":"EQ.US.AAPL","timeframe":"1d","source":"yfinance"}'

Usage:
  pip install apscheduler
  python scripts/data_collector.py
"""

import json
import logging
import sys
import threading
import time
from datetime import datetime, timezone, timedelta

import psycopg2
import psycopg2.extras
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from clickhouse_driver import Client as CHClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("dc")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
CH_HOST = "localhost"
CH_PORT = 19000
PG_DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
REDIS_HOST = "localhost"
REDIS_PORT = 6379

UII_TO_TICKER = {
    "EQ.US.AAPL":     "AAPL",
    "EQ.US.MSFT":     "MSFT",
    "EQ.US.TSLA":     "TSLA",
    "EQ.IN.SBIN":     "SBIN.NS",
    "EQ.IN.RELIANCE": "RELIANCE.NS",
    "EQ.IN.INFY":     "INFY.NS",
    "CR.XX.BTC":      "BTC-USD",
    "CR.XX.ETH":      "ETH-USD",
}

PERIOD_MAP = {
    "1d":  "2y",
    "1h":  "60d",
    "15m": "7d",
}

TIMEFRAMES_EOD    = ["1d"]
TIMEFRAMES_HOURLY = ["1h"]
TIMEFRAMES_15M    = ["15m"]

ALL_UIIS = list(UII_TO_TICKER.keys())


# ---------------------------------------------------------------------------
# Market hours guard
# ---------------------------------------------------------------------------

def _now_in(tz_name: str) -> datetime:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(tz_name))


def is_market_open(market: str) -> bool:
    if market == "IN":
        now = _now_in("Asia/Kolkata")
        if now.weekday() >= 5:
            return False
        open_t  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
        close_t = now.replace(hour=15, minute=30, second=0, microsecond=0)
        return open_t <= now <= close_t
    if market == "US":
        now = _now_in("America/New_York")
        if now.weekday() >= 5:
            return False
        open_t  = now.replace(hour=9,  minute=30, second=0, microsecond=0)
        close_t = now.replace(hour=16, minute=0,  second=0, microsecond=0)
        return open_t <= now <= close_t
    return True  # crypto / unknown: always open


def _market_for(uii: str) -> str:
    parts = uii.split(".")
    return parts[1] if len(parts) >= 2 else "XX"


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def _ch() -> CHClient:
    return CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")


def _pg():
    conn = psycopg2.connect(PG_DSN)
    conn.autocommit = True
    return conn


def _get_source_id(source_name: str) -> int | None:
    conn = _pg()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM platform.data_sources WHERE name = %s AND is_active",
                (source_name,),
            )
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()


def _log_job(source_id, uii, timeframe, status, rows_fetched, rows_written, duration_ms, error_msg=None):
    conn = _pg()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO platform.collection_jobs
                    (source_id, uii, timeframe, status, rows_fetched, rows_written, duration_ms, error_msg, finished_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """, (source_id, uii, timeframe, status, rows_fetched, rows_written, duration_ms, error_msg))
    finally:
        conn.close()


def _upsert_stats(source_id, uii, timeframe, rows_written, error_occurred):
    conn = _pg()
    try:
        with conn.cursor() as cur:
            if error_occurred:
                cur.execute("""
                    INSERT INTO platform.collection_stats
                        (uii, timeframe, source_id, total_rows, gap_count, success_rate, updated_at)
                    VALUES (%s, %s, %s, 0, 0, 0.0, NOW())
                    ON CONFLICT (uii, timeframe, source_id) DO UPDATE
                        SET success_rate = GREATEST(0, collection_stats.success_rate - 10),
                            updated_at = NOW()
                """, (uii, timeframe, source_id))
            else:
                cur.execute("""
                    INSERT INTO platform.collection_stats
                        (uii, timeframe, source_id, last_fetched_at, total_rows, success_rate, updated_at)
                    VALUES (%s, %s, %s, NOW(), %s, 100.0, NOW())
                    ON CONFLICT (uii, timeframe, source_id) DO UPDATE
                        SET last_fetched_at = NOW(),
                            total_rows = EXCLUDED.total_rows,
                            success_rate = LEAST(100.0,
                                (collection_stats.success_rate * 9 + 100.0) / 10.0),
                            updated_at = NOW()
                """, (uii, timeframe, source_id, rows_written))
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Fetch + write
# ---------------------------------------------------------------------------

def _fetch_yfinance(uii: str, timeframe: str) -> list[dict]:
    import yfinance as yf
    from datetime import timezone as tz

    ticker = UII_TO_TICKER.get(uii)
    if not ticker:
        raise ValueError(f"No yfinance ticker for {uii}")

    period = PERIOD_MAP.get(timeframe, "1y")
    log.info("Fetch yfinance %s %s period=%s", uii, timeframe, period)
    df = yf.download(ticker, period=period, interval=timeframe,
                     auto_adjust=True, progress=False, multi_level_index=False)
    if df.empty:
        return []

    rows = []
    for ts, row in df.iterrows():
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=tz.utc)
        rows.append({
            "uii":       uii,
            "ts":        ts.astimezone(tz.utc),
            "timeframe": timeframe,
            "open":      float(row["Open"]),
            "high":      float(row["High"]),
            "low":       float(row["Low"]),
            "close":     float(row["Close"]),
            "volume":    float(row["Volume"]),
        })
    return rows


def _write_clickhouse(rows: list[dict]) -> int:
    if not rows:
        return 0
    ch = _ch()
    try:
        ch.execute(
            "INSERT INTO default.technical_candles "
            "(uii, ts, timeframe, open, high, low, close, volume) VALUES",
            [
                (r["uii"], r["ts"], r["timeframe"],
                 r["open"], r["high"], r["low"], r["close"], r["volume"])
                for r in rows
            ],
        )
    finally:
        ch.disconnect()
    return len(rows)


def collect(uii: str, timeframe: str, source_name: str = "yfinance") -> None:
    log.info("collect start: %s %s via %s", uii, timeframe, source_name)
    source_id = _get_source_id(source_name)
    if source_id is None:
        log.warning("Source %s not found or inactive — skipping", source_name)
        return

    t0 = time.monotonic()
    error_msg = None
    rows_fetched = 0
    rows_written = 0
    status = "success"
    try:
        if source_name == "yfinance":
            rows = _fetch_yfinance(uii, timeframe)
        else:
            log.warning("Unknown source %s", source_name)
            rows = []

        rows_fetched = len(rows)
        rows_written = _write_clickhouse(rows)
        log.info("collect done: %s %s — %d rows", uii, timeframe, rows_written)
    except Exception as exc:
        log.error("collect error: %s %s — %s", uii, timeframe, exc, exc_info=True)
        error_msg = str(exc)[:500]
        status = "error"

    duration_ms = int((time.monotonic() - t0) * 1000)
    _log_job(source_id, uii, timeframe, status, rows_fetched, rows_written, duration_ms, error_msg)
    _upsert_stats(source_id, uii, timeframe, rows_written, error_occurred=(status == "error"))


# ---------------------------------------------------------------------------
# Scheduled jobs
# ---------------------------------------------------------------------------

def job_eod():
    """EOD: collect 1d candles for all UIIs (no market-hours guard needed)."""
    log.info("=== EOD job start ===")
    for uii in ALL_UIIS:
        try:
            collect(uii, "1d")
        except Exception as exc:
            log.error("EOD job error for %s: %s", uii, exc)


def job_hourly():
    """Hourly: collect 1h candles during market hours only."""
    log.info("=== Hourly job start ===")
    for uii in ALL_UIIS:
        market = _market_for(uii)
        if market not in ("XX",) and not is_market_open(market):
            log.debug("Market closed for %s (%s) — skipping", uii, market)
            continue
        try:
            collect(uii, "1h")
        except Exception as exc:
            log.error("Hourly job error for %s: %s", uii, exc)


def job_15m():
    """15-min: collect 15m candles during market hours only."""
    log.info("=== 15m job start ===")
    for uii in ALL_UIIS:
        market = _market_for(uii)
        if market not in ("XX",) and not is_market_open(market):
            log.debug("Market closed for %s (%s) — skipping", uii, market)
            continue
        try:
            collect(uii, "15m")
        except Exception as exc:
            log.error("15m job error for %s: %s", uii, exc)


# ---------------------------------------------------------------------------
# Redis pub/sub manual trigger
# ---------------------------------------------------------------------------

def _redis_listener():
    try:
        import redis as redis_lib
        r = redis_lib.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
        ps = r.pubsub()
        ps.subscribe("dc:run_now")
        log.info("Redis listener ready on dc:run_now")
        for msg in ps.listen():
            if msg["type"] != "message":
                continue
            try:
                payload = json.loads(msg["data"])
                uii = payload.get("uii", "")
                tf  = payload.get("timeframe", "1d")
                src = payload.get("source", "yfinance")
                if uii:
                    log.info("Manual trigger: %s %s %s", uii, tf, src)
                    threading.Thread(
                        target=collect, args=(uii, tf, src), daemon=True
                    ).start()
            except Exception as exc:
                log.error("Redis listener parse error: %s", exc)
    except Exception as exc:
        log.warning("Redis listener unavailable: %s", exc)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    log.info("Data Collector starting — PID %d", __import__("os").getpid())

    # Start Redis manual-trigger listener in background thread
    t = threading.Thread(target=_redis_listener, daemon=True)
    t.start()

    scheduler = BlockingScheduler(timezone="UTC")

    # EOD: 18:30 IST = 13:00 UTC  /  17:00 ET = 22:00 UTC (summer) → use 13:00 UTC (covers both)
    scheduler.add_job(
        job_eod,
        CronTrigger(day_of_week="mon-fri", hour=13, minute=0, timezone="UTC"),
        id="eod",
        name="EOD 1d collection",
        max_instances=1,
        misfire_grace_time=600,
    )

    # Hourly during market hours (IST 09:15–15:30 = UTC 03:45–10:00; ET 09:30–16:00 = UTC 13:30–20:00)
    scheduler.add_job(
        job_hourly,
        IntervalTrigger(minutes=60),
        id="hourly",
        name="Hourly 1h collection",
        max_instances=1,
        misfire_grace_time=120,
    )

    # 15-min
    scheduler.add_job(
        job_15m,
        IntervalTrigger(minutes=15),
        id="15m",
        name="15-min collection",
        max_instances=1,
        misfire_grace_time=60,
    )

    log.info("Scheduler starting — 3 jobs registered")
    log.info("  EOD job  : Mon-Fri 13:00 UTC (1d candles)")
    log.info("  Hourly   : every 60 min (1h candles, market hours guard)")
    log.info("  15-min   : every 15 min (15m candles, market hours guard)")
    log.info("  Run now  : redis-cli publish dc:run_now '{\"uii\":\"EQ.US.AAPL\",\"timeframe\":\"1d\",\"source\":\"yfinance\"}'")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Shutting down scheduler")


if __name__ == "__main__":
    main()
