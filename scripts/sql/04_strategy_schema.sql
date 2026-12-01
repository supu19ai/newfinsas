-- Sprint 2: strategy performance tracking
CREATE TABLE IF NOT EXISTS platform.strategy_performance (
    id              BIGSERIAL    PRIMARY KEY,
    strategy        VARCHAR(64)  NOT NULL,
    uii             VARCHAR(64)  NOT NULL REFERENCES platform.asset_registry(uii),
    period_start    DATE         NOT NULL,
    period_end      DATE         NOT NULL,
    total_return    NUMERIC(10,6),
    annualized_return NUMERIC(10,6),
    sharpe_ratio    NUMERIC(10,6),
    sortino_ratio   NUMERIC(10,6),
    max_drawdown    NUMERIC(10,6),
    calmar_ratio    NUMERIC(10,6),
    num_trades      INTEGER,
    win_rate        NUMERIC(10,6),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    UNIQUE (strategy, uii, period_start, period_end)
);
