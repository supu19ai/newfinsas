-- Task 1.2: PostgreSQL schema for the UDIE module
-- Run once against finsa_postgres container

CREATE SCHEMA IF NOT EXISTS platform;

-- ───────────────────────────────────────────────
-- asset_registry: one row per tradeable instrument
-- UII format: AssetClass.Country.Symbol
--   EQ.IN.SBIN  — Indian equity
--   CR.XX.BTC   — Cross-listed crypto
--   FO.IN.NIFTY26NOV26000CE — Indian futures/options
-- ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS platform.asset_registry (
    uii             VARCHAR(64)  PRIMARY KEY,
    name            VARCHAR(128) NOT NULL,
    asset_class     VARCHAR(16)  NOT NULL,         -- EQ, CR, FO, FI, FX
    country_code    VARCHAR(4)   NOT NULL,         -- IN, US, XX (cross-listed)
    exchange        VARCHAR(32),
    currency        VARCHAR(8)   NOT NULL DEFAULT 'USD',
    primary_sector  VARCHAR(64),
    sub_industry    VARCHAR(64),
    parent_index    VARCHAR(64),
    sector_weight   DECIMAL(10,6) CHECK (sector_weight <= 1.0),
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    listed_at       DATE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_asset_registry_asset_class
    ON platform.asset_registry (asset_class);

CREATE INDEX IF NOT EXISTS idx_asset_registry_country
    ON platform.asset_registry (country_code);

-- ───────────────────────────────────────────────
-- fundamental_reports: periodic financial snapshots
-- ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS platform.fundamental_reports (
    id              BIGSERIAL    PRIMARY KEY,
    uii             VARCHAR(64)  NOT NULL REFERENCES platform.asset_registry(uii),
    report_date     DATE         NOT NULL,
    period_type     VARCHAR(8)   NOT NULL CHECK (period_type IN ('Q', 'A')),  -- Quarterly/Annual
    revenue         NUMERIC(20,4),
    net_income      NUMERIC(20,4),
    eps             NUMERIC(10,4),
    pe_ratio        NUMERIC(10,4),
    market_cap      NUMERIC(24,4),
    debt_to_equity  NUMERIC(10,4),
    roe             NUMERIC(10,6),    -- Return on equity (fraction)
    source          VARCHAR(32)  NOT NULL DEFAULT 'yfinance',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    UNIQUE (uii, report_date, period_type)
);

CREATE INDEX IF NOT EXISTS idx_fundamental_reports_uii_date
    ON platform.fundamental_reports (uii, report_date DESC);

-- ───────────────────────────────────────────────
-- metadata: flexible KV store for instrument attributes
-- (analyst ratings, data vendor mappings, etc.)
-- ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS platform.metadata (
    uii         VARCHAR(64)  NOT NULL REFERENCES platform.asset_registry(uii),
    key         VARCHAR(64)  NOT NULL,
    value       TEXT,
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (uii, key)
);

CREATE INDEX IF NOT EXISTS idx_metadata_key
    ON platform.metadata (key);
