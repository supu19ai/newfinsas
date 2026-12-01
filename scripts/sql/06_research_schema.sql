-- Sprint 4: Research & RL module tables

-- Market regime log — one row per regime classification event
CREATE TABLE IF NOT EXISTS platform.regime_log (
    id              BIGSERIAL       PRIMARY KEY,
    uii             VARCHAR(64)     NOT NULL,
    regime          VARCHAR(32)     NOT NULL,     -- Bull-Quiet | Bull-Volatile | Bear-Quiet | Bear-Volatile
    confidence      NUMERIC(6, 4),                -- HMM posterior probability [0, 1]
    classifier      VARCHAR(16)     NOT NULL DEFAULT 'hmm',  -- hmm | fallback
    ts              TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_regime_log_uii ON platform.regime_log(uii);
CREATE INDEX IF NOT EXISTS idx_regime_log_ts  ON platform.regime_log(ts);

-- Latest regime per asset (materialised via upsert in classifier)
CREATE TABLE IF NOT EXISTS platform.regime_current (
    uii             VARCHAR(64)     PRIMARY KEY,
    regime          VARCHAR(32)     NOT NULL,
    confidence      NUMERIC(6, 4),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Brinson-Fachler attribution results
CREATE TABLE IF NOT EXISTS platform.attribution (
    id              BIGSERIAL       PRIMARY KEY,
    period_start    DATE            NOT NULL,
    period_end      DATE            NOT NULL,
    strategy_filter VARCHAR(64),                  -- NULL = all strategies
    total_pnl_net   NUMERIC(18, 2)  NOT NULL,
    total_pnl_gross NUMERIC(18, 2)  NOT NULL,
    portfolio_return NUMERIC(12, 8) NOT NULL,     -- fractional (e.g. 0.025 = 2.5%)
    attribution_json JSONB          NOT NULL,     -- full decomposition payload
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_attribution_period ON platform.attribution(period_start, period_end);

-- RL meta-agent action log
CREATE TABLE IF NOT EXISTS platform.rl_actions (
    id              BIGSERIAL       PRIMARY KEY,
    regime          VARCHAR(32),
    obs_json        JSONB           NOT NULL,     -- raw observation vector
    action_json     JSONB           NOT NULL,     -- {SMA50x200: w1, BBands-MeanRevert: w2}
    reward          NUMERIC(12, 4),               -- reward signal at decision time
    episode         INTEGER,
    ts              TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Strategy registry (Redis is primary; this is audit trail / fallback)
CREATE TABLE IF NOT EXISTS platform.strategy_registry (
    strategy        VARCHAR(64)     PRIMARY KEY,
    state           VARCHAR(16)     NOT NULL DEFAULT 'ACTIVE',   -- ACTIVE | INACTIVE
    suitable_regimes    TEXT[]      NOT NULL DEFAULT '{}',
    unsuitable_regimes  TEXT[]      NOT NULL DEFAULT '{}',
    weight          NUMERIC(6, 4)   NOT NULL DEFAULT 0.5,        -- RL-assigned weight
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Seed initial strategies
INSERT INTO platform.strategy_registry (strategy, state, suitable_regimes, unsuitable_regimes, weight)
VALUES
    ('SMA50x200',       'ACTIVE',   ARRAY['Bull-Quiet','Bull-Volatile','UNKNOWN'], ARRAY['Bear-Quiet','Bear-Volatile'], 0.7),
    ('BBands-MeanRevert','INACTIVE', ARRAY['Bear-Quiet','Bear-Volatile'],           ARRAY['Bull-Quiet','Bull-Volatile'], 0.3)
ON CONFLICT (strategy) DO NOTHING;
