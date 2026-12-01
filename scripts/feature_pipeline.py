"""
Sprint 2 — Task 2.1
Feature pipeline: ClickHouse → Parquet → Feast materialization → Redis

Usage:
    python scripts/feature_pipeline.py --uii EQ.US.AAPL
    python scripts/feature_pipeline.py --uii all
"""
import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import polars as pl
from clickhouse_driver import Client as CHClient

CH_HOST = "localhost"
CH_PORT = 19000
DATA_DIR = Path(__file__).parent.parent / "data" / "features"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ALL_UIIS = [
    "EQ.US.AAPL", "EQ.US.MSFT", "EQ.US.TSLA",
    "EQ.IN.SBIN", "EQ.IN.RELIANCE", "EQ.IN.INFY",
    "CR.XX.BTC", "CR.XX.ETH",
]


def fetch_candles(uii_list: list[str]) -> pl.DataFrame:
    ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
    placeholders = ", ".join(f"'{u}'" for u in uii_list)
    rows, cols = ch.execute(
        f"""
        SELECT uii, ts, timeframe, open, high, low, close, volume
        FROM default.technical_candles
        WHERE uii IN ({placeholders})
        ORDER BY uii, timeframe, ts
        """,
        with_column_types=True,
    )
    col_names = [c[0] for c in cols]
    df = pl.DataFrame(rows, schema=col_names, orient="row")
    df = df.with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
    return df


def compute_sma_features(df: pl.DataFrame) -> pl.DataFrame:
    return (
        df.sort(["uii", "timeframe", "ts"])
        .with_columns([
            pl.col("close").rolling_mean(50, min_samples=1).over(["uii", "timeframe"]).alias("sma50"),
            pl.col("close").rolling_mean(200, min_samples=1).over(["uii", "timeframe"]).alias("sma200"),
        ])
        .with_columns([
            pl.when(
                pl.col("sma50") > pl.col("sma200")
            ).then(1.0).otherwise(-1.0).alias("sma_cross_signal")
        ])
        .select(["uii", "ts", "close", "sma50", "sma200", "sma_cross_signal"])
        .rename({"uii": "uii", "ts": "ts"})
    )


def compute_bbands_features(df: pl.DataFrame, window: int = 20) -> pl.DataFrame:
    return (
        df.sort(["uii", "timeframe", "ts"])
        .with_columns([
            pl.col("close").rolling_mean(window, min_samples=1).over(["uii", "timeframe"]).alias("bb_mean"),
            pl.col("close").rolling_std(window, min_samples=1).over(["uii", "timeframe"]).alias("bb_std"),
        ])
        .with_columns([
            (pl.col("bb_mean") + 2 * pl.col("bb_std")).alias("bb_upper"),
            (pl.col("bb_mean") - 2 * pl.col("bb_std")).alias("bb_lower"),
            (4 * pl.col("bb_std") / pl.col("bb_mean")).alias("bb_width"),
            ((pl.col("close") - pl.col("bb_mean")) / pl.col("bb_std")).alias("bb_z_score"),
        ])
        .select(["uii", "ts", "bb_upper", "bb_lower", "bb_width", "bb_z_score"])
    )


def materialize_to_redis(feature_store_dir: Path) -> None:
    try:
        from feast import FeatureStore
        fs = FeatureStore(repo_path=str(feature_store_dir))
        end = datetime.now(tz=timezone.utc)
        fs.materialize_incremental(end_date=end)
        print("Feast materialization to Redis complete.")
    except Exception as e:
        print(f"Feast materialize skipped (run 'feast apply' first): {e}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uii", default="all")
    parser.add_argument("--no-redis", action="store_true", help="Skip Redis materialization")
    args = parser.parse_args()

    uii_list = ALL_UIIS if args.uii == "all" else [args.uii]

    print(f"Fetching candles for: {uii_list}")
    df = fetch_candles(uii_list)
    print(f"Fetched {len(df)} rows")

    sma_df = compute_sma_features(df)
    bb_df = compute_bbands_features(df)

    sma_path = DATA_DIR / "technical_candles.parquet"
    bb_path = DATA_DIR / "bbands_features.parquet"

    sma_df.write_parquet(sma_path)
    bb_df.write_parquet(bb_path)
    print(f"Wrote {sma_path}")
    print(f"Wrote {bb_path}")

    if not args.no_redis:
        feast_dir = Path(__file__).parent.parent / "feast_repo"
        materialize_to_redis(feast_dir)


if __name__ == "__main__":
    main()
