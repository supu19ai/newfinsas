-- Sprint 6: Data Collection Management schema
-- Apply with: docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/07_data_collection_schema.sql

SET search_path = platform;

-- Data source registry
CREATE TABLE IF NOT EXISTS platform.data_sources (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(64) UNIQUE NOT NULL,
    provider    VARCHAR(32) NOT NULL,
    api_key     TEXT,
    rate_limit  INT NOT NULL DEFAULT 5,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    config      JSONB NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Job audit log: one row per collection attempt
CREATE TABLE IF NOT EXISTS platform.collection_jobs (
    id           BIGSERIAL PRIMARY KEY,
    source_id    INT REFERENCES platform.data_sources(id),
    uii          VARCHAR(64) NOT NULL,
    timeframe    VARCHAR(8) NOT NULL,
    status       VARCHAR(16) NOT NULL CHECK (status IN ('success', 'error', 'skipped')),
    rows_fetched INT NOT NULL DEFAULT 0,
    rows_written INT NOT NULL DEFAULT 0,
    duration_ms  INT,
    error_msg    TEXT,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at  TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_collection_jobs_started ON platform.collection_jobs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_collection_jobs_uii ON platform.collection_jobs (uii, timeframe);

-- Rolling stats per asset/timeframe/source
CREATE TABLE IF NOT EXISTS platform.collection_stats (
    uii             VARCHAR(64) NOT NULL,
    timeframe       VARCHAR(8) NOT NULL,
    source_id       INT REFERENCES platform.data_sources(id),
    last_fetched_at TIMESTAMPTZ,
    total_rows      BIGINT NOT NULL DEFAULT 0,
    gap_count       INT NOT NULL DEFAULT 0,
    success_rate    NUMERIC(5,2) NOT NULL DEFAULT 100.0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (uii, timeframe, source_id)
);

-- Seed default sources
INSERT INTO platform.data_sources (name, provider, rate_limit, is_active, config) VALUES
    ('yfinance', 'yfinance', 5, TRUE,  '{"period_map": {"1d": "2y", "1h": "60d", "15m": "7d"}}'),
    ('nsepy',    'nsepy',    2, FALSE, '{"exchange": "NSE"}')
ON CONFLICT (name) DO NOTHING;
