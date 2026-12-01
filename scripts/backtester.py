"""
Sprint 2 — Tasks 2.2 + 2.3 + 2.4
Polars vectorized backtester — SMA50x200 crossover strategy.

Pipeline:
  ClickHouse technical_candles
    → compute SMA50/SMA200/BBands signals (Polars)
    → simulate trades (vectorized position series)
    → compute performance metrics (Sharpe, Sortino, MaxDD, Calmar)
    → persist to PostgreSQL strategy_performance
    → publish signals to ClickHouse alpha_signals + Redpanda alpha-signals

Usage:
    python scripts/backtester.py --uii EQ.US.AAPL
    python scripts/backtester.py --uii all
    python scripts/backtester.py --uii EQ.US.AAPL --no-publish
"""
import argparse
import json
import logging
from datetime import datetime, timezone
from math import sqrt

import polars as pl
import psycopg2
from clickhouse_driver import Client as CHClient
from kafka import KafkaProducer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

CH_HOST = "localhost"
CH_PORT = 19000
PG_DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
KAFKA_BOOTSTRAP = "localhost:19092"

ALL_UIIS = [
    "EQ.US.AAPL", "EQ.US.MSFT", "EQ.US.TSLA",
    "EQ.IN.SBIN", "EQ.IN.RELIANCE", "EQ.IN.INFY",
    "CR.XX.BTC", "CR.XX.ETH",
]

STRATEGY = "SMA50x200"
TRADING_DAYS_PER_YEAR = 252
RISK_FREE_DAILY = 0.05 / TRADING_DAYS_PER_YEAR  # 5% annual


# ── Data fetch ────────────────────────────────────────────────────────────────

def fetch_candles(uii_list: list[str]) -> pl.DataFrame:
    ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
    placeholders = ", ".join(f"'{u}'" for u in uii_list)
    rows, cols = ch.execute(
        f"""
        SELECT uii, ts, timeframe, close, volume
        FROM default.technical_candles
        WHERE uii IN ({placeholders}) AND timeframe = '1d'
        ORDER BY uii, ts
        """,
        with_column_types=True,
    )
    if not rows:
        raise RuntimeError(f"No candle data found for {uii_list}. Run harvester first.")
    col_names = [c[0] for c in cols]
    df = pl.DataFrame(rows, schema=col_names, orient="row")
    return df.with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))


# ── Signal computation ────────────────────────────────────────────────────────

def compute_signals(df: pl.DataFrame) -> pl.DataFrame:
    """Add SMA50, SMA200, signal column per instrument."""
    return (
        df.sort(["uii", "ts"])
        .with_columns([
            pl.col("close").rolling_mean(50, min_samples=50).over("uii").alias("sma50"),
            pl.col("close").rolling_mean(200, min_samples=200).over("uii").alias("sma200"),
        ])
        .with_columns([
            pl.when(pl.col("sma50") > pl.col("sma200"))
            .then(1.0)
            .when(pl.col("sma50") < pl.col("sma200"))
            .then(-1.0)
            .otherwise(None)
            .alias("raw_signal")
        ])
        # forward-fill signal through NaN (carry position until crossover)
        .with_columns(pl.col("raw_signal").forward_fill().over("uii").alias("position"))
        .with_columns([
            pl.col("close").pct_change().over("uii").alias("daily_return"),
        ])
        .with_columns([
            (pl.col("position").shift(1).over("uii") * pl.col("daily_return")).alias("strategy_return"),
        ])
        .drop_nulls(subset=["sma200"])  # first 200 rows have no signal
    )


# ── Performance analytics ─────────────────────────────────────────────────────

def sharpe(returns: pl.Series) -> float:
    excess = returns - RISK_FREE_DAILY
    std = excess.std()
    if std is None or std == 0:
        return 0.0
    return float((excess.mean() / std) * sqrt(TRADING_DAYS_PER_YEAR))


def sortino(returns: pl.Series) -> float:
    excess = returns - RISK_FREE_DAILY
    downside = excess.filter(excess < 0)
    std = downside.std()
    if std is None or std == 0:
        return 0.0
    return float((excess.mean() / std) * sqrt(TRADING_DAYS_PER_YEAR))


def max_drawdown(returns: pl.Series) -> float:
    cum = (1 + returns).cum_prod()
    running_max = cum.cum_max()
    dd = (cum - running_max) / running_max
    return float(dd.min() or 0.0)


def calmar(returns: pl.Series) -> float:
    ann_ret = float((1 + returns.mean()) ** TRADING_DAYS_PER_YEAR - 1)
    mdd = abs(max_drawdown(returns))
    return ann_ret / mdd if mdd != 0 else 0.0


def compute_metrics(df: pl.DataFrame, uii: str) -> dict:
    sub = df.filter(pl.col("uii") == uii).drop_nulls(subset=["strategy_return"])
    ret = sub["strategy_return"]
    n = len(ret)
    if n < 2:
        return {}

    pos_changes = (
        sub.with_columns(pl.col("position").diff().over("uii").alias("pos_change"))
        .filter(pl.col("pos_change").abs() > 0.5)
    )
    num_trades = len(pos_changes)
    wins = sub.filter(pl.col("strategy_return") > 0)
    win_rate = len(wins) / n if n > 0 else 0.0
    ann_ret = float((1 + ret.mean()) ** TRADING_DAYS_PER_YEAR - 1)
    total_ret = float((1 + ret).cum_prod().tail(1)[0]) - 1

    return {
        "uii": uii,
        "strategy": STRATEGY,
        "period_start": str(sub["ts"].min())[:10],
        "period_end": str(sub["ts"].max())[:10],
        "total_return": round(total_ret, 6),
        "annualized_return": round(ann_ret, 6),
        "sharpe_ratio": round(sharpe(ret), 6),
        "sortino_ratio": round(sortino(ret), 6),
        "max_drawdown": round(max_drawdown(ret), 6),
        "calmar_ratio": round(calmar(ret), 6),
        "num_trades": num_trades,
        "win_rate": round(win_rate, 6),
    }


# ── PostgreSQL persist ────────────────────────────────────────────────────────

def persist_metrics(metrics_list: list[dict]) -> None:
    conn = psycopg2.connect(PG_DSN)
    cur = conn.cursor()
    for m in metrics_list:
        cur.execute(
            """
            INSERT INTO platform.strategy_performance
                (strategy, uii, period_start, period_end, total_return,
                 annualized_return, sharpe_ratio, sortino_ratio,
                 max_drawdown, calmar_ratio, num_trades, win_rate)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (strategy, uii, period_start, period_end)
            DO UPDATE SET
                total_return=EXCLUDED.total_return,
                annualized_return=EXCLUDED.annualized_return,
                sharpe_ratio=EXCLUDED.sharpe_ratio,
                sortino_ratio=EXCLUDED.sortino_ratio,
                max_drawdown=EXCLUDED.max_drawdown,
                calmar_ratio=EXCLUDED.calmar_ratio,
                num_trades=EXCLUDED.num_trades,
                win_rate=EXCLUDED.win_rate,
                created_at=NOW()
            """,
            (
                m["strategy"], m["uii"], m["period_start"], m["period_end"],
                m["total_return"], m["annualized_return"], m["sharpe_ratio"],
                m["sortino_ratio"], m["max_drawdown"], m["calmar_ratio"],
                m["num_trades"], m["win_rate"],
            ),
        )
    conn.commit()
    cur.close()
    conn.close()


# ── Alpha signal publisher ────────────────────────────────────────────────────

def publish_signals(df: pl.DataFrame, ch: CHClient, producer: KafkaProducer) -> int:
    """Write latest signal per instrument to ClickHouse alpha_signals + Redpanda."""
    latest = (
        df.drop_nulls(subset=["position"])
        .sort(["uii", "ts"])
        .group_by("uii")
        .last()
        .select(["uii", "ts", "position", "sma50", "sma200"])
    )
    rows_ch = []
    count = 0
    for row in latest.iter_rows(named=True):
        ts = row["ts"]
        if hasattr(ts, "replace"):
            ts = ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts
        confidence = min(
            abs(float(row["sma50"] or 0) - float(row["sma200"] or 0))
            / max(abs(float(row["sma200"] or 1)), 1e-9),
            1.0,
        )
        meta = json.dumps({"sma50": row["sma50"], "sma200": row["sma200"]})
        rows_ch.append((row["uii"], ts, STRATEGY, float(row["position"]), confidence, meta))
        payload = {
            "uii": row["uii"],
            "ts": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
            "strategy": STRATEGY,
            "signal": float(row["position"]),
            "confidence": round(confidence, 4),
        }
        producer.send("alpha-signals", value=payload, key=row["uii"].encode())
        count += 1

    ch.execute(
        "INSERT INTO default.alpha_signals (uii, ts, strategy, signal, confidence, metadata) VALUES",
        rows_ch,
    )
    producer.flush()
    return count


# ── Main ──────────────────────────────────────────────────────────────────────

def print_table(metrics_list: list[dict]) -> None:
    if not metrics_list:
        print("No metrics computed.")
        return
    header = f"{'Instrument':<22} {'Sharpe':>7} {'Sortino':>8} {'MaxDD':>8} {'Calmar':>8} {'Trades':>7} {'WinRate':>8}"
    sep = "-" * len(header)
    print(f"\nStrategy: {STRATEGY}")
    print(sep)
    print(header)
    print(sep)
    for m in metrics_list:
        print(
            f"{m['uii']:<22} {m['sharpe_ratio']:>7.2f} {m['sortino_ratio']:>8.2f} "
            f"{m['max_drawdown']:>8.2%} {m['calmar_ratio']:>8.2f} "
            f"{m['num_trades']:>7} {m['win_rate']:>8.2%}"
        )
    print(sep)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uii", default="EQ.US.AAPL")
    parser.add_argument("--no-publish", action="store_true", help="Skip ClickHouse/Redpanda publish")
    parser.add_argument("--no-persist", action="store_true", help="Skip PostgreSQL persist")
    args = parser.parse_args()

    uii_list = ALL_UIIS if args.uii == "all" else [args.uii]

    log.info("Fetching candles for %s", uii_list)
    df = fetch_candles(uii_list)
    log.info("Fetched %d rows", len(df))

    df = compute_signals(df)
    log.info("Signals computed")

    metrics_list = []
    for uii in uii_list:
        m = compute_metrics(df, uii)
        if m:
            metrics_list.append(m)
            log.info("%s — Sharpe %.2f MaxDD %.2f%%", uii, m["sharpe_ratio"], m["max_drawdown"] * 100)

    print_table(metrics_list)

    if not args.no_persist and metrics_list:
        persist_metrics(metrics_list)
        log.info("Metrics persisted to PostgreSQL strategy_performance")

    if not args.no_publish:
        ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP,
            value_serializer=lambda v: json.dumps(v).encode(),
            request_timeout_ms=10000,
        )
        n = publish_signals(df, ch, producer)
        producer.close()
        log.info("Published %d alpha signals", n)


if __name__ == "__main__":
    main()
