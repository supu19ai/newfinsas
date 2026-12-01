-- Task 1.3: ClickHouse schema for UDIE module
-- Run against finsa_clickhouse via clickhouse-client

-- ───────────────────────────────────────────────
-- technical_candles: raw OHLCV tick store
-- Engine: MergeTree, partitioned by month, ordered by (uii, ts)
-- ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS default.technical_candles
(
    uii         String,
    ts          DateTime64(3, 'UTC'),  -- millisecond precision
    timeframe   String,               -- '1m','5m','1h','1d'
    open        Float64,
    high        Float64,
    low         Float64,
    close       Float64,
    volume      Float64,
    vwap        Float64 DEFAULT 0.0,
    num_trades  UInt32  DEFAULT 0
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(ts)
ORDER BY (uii, timeframe, ts)
SETTINGS index_granularity = 8192;

-- ───────────────────────────────────────────────
-- SMA 50 Materialized View
-- Computes on ingest, no query-time window functions needed
-- ───────────────────────────────────────────────
CREATE MATERIALIZED VIEW IF NOT EXISTS default.mv_sma50
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(ts)
ORDER BY (uii, timeframe, ts)
AS
SELECT
    uii,
    timeframe,
    ts,
    avgState(close) AS sma50_state
FROM default.technical_candles
GROUP BY uii, timeframe, ts;

-- ───────────────────────────────────────────────
-- SMA 200 Materialized View
-- ───────────────────────────────────────────────
CREATE MATERIALIZED VIEW IF NOT EXISTS default.mv_sma200
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(ts)
ORDER BY (uii, timeframe, ts)
AS
SELECT
    uii,
    timeframe,
    ts,
    avgState(close) AS sma200_state
FROM default.technical_candles
GROUP BY uii, timeframe, ts;

-- ───────────────────────────────────────────────
-- Bollinger Bands Materialized View
-- Stores mean and variance state for stdDev computation
-- ───────────────────────────────────────────────
CREATE MATERIALIZED VIEW IF NOT EXISTS default.mv_bbands
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(ts)
ORDER BY (uii, timeframe, ts)
AS
SELECT
    uii,
    timeframe,
    ts,
    avgState(close)    AS bb_mean_state,
    varSampState(close) AS bb_var_state
FROM default.technical_candles
GROUP BY uii, timeframe, ts;

-- ───────────────────────────────────────────────
-- signals: output from alpha factory (write by strategy engine)
-- ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS default.alpha_signals
(
    uii         String,
    ts          DateTime64(3, 'UTC'),
    strategy    String,
    signal      Float64,     -- -1.0 to +1.0 (short to long)
    confidence  Float64,
    metadata    String       -- JSON blob
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(ts)
ORDER BY (uii, strategy, ts)
SETTINGS index_granularity = 8192;
