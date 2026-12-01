-- Sprint 3: execution layer tables

-- Open & closed trades (paper trading)
CREATE TABLE IF NOT EXISTS platform.trades (
    id              BIGSERIAL       PRIMARY KEY,
    uii             VARCHAR(64)     NOT NULL REFERENCES platform.asset_registry(uii),
    strategy        VARCHAR(64)     NOT NULL,
    signal          SMALLINT        NOT NULL,   -- +1 long, -1 short
    qty             NUMERIC(18, 6)  NOT NULL,   -- shares / contracts
    avg_price       NUMERIC(18, 6)  NOT NULL,   -- entry fill price
    exit_price      NUMERIC(18, 6),             -- NULL until closed
    notional        NUMERIC(18, 2)  NOT NULL,   -- entry notional USD
    pnl_gross       NUMERIC(18, 2),             -- gross P&L at close
    pnl_net         NUMERIC(18, 2),             -- after commission + slippage
    commission      NUMERIC(10, 4)  NOT NULL DEFAULT 0,
    slippage_cost   NUMERIC(10, 4)  NOT NULL DEFAULT 0,
    regime          VARCHAR(32),                -- market regime at open
    ts_open         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    ts_close        TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_trades_uii      ON platform.trades(uii);
CREATE INDEX IF NOT EXISTS idx_trades_strategy ON platform.trades(strategy);
CREATE INDEX IF NOT EXISTS idx_trades_ts_open  ON platform.trades(ts_open);

-- Proposed trades log (before sizing)
CREATE TABLE IF NOT EXISTS platform.proposed_trades (
    id              BIGSERIAL       PRIMARY KEY,
    uii             VARCHAR(64)     NOT NULL,
    strategy        VARCHAR(64)     NOT NULL,
    signal          SMALLINT        NOT NULL,
    confidence      NUMERIC(6, 4),
    regime          VARCHAR(32),
    ts_proposed     TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Risk gate audit log
CREATE TABLE IF NOT EXISTS platform.risk_gate_log (
    id              BIGSERIAL       PRIMARY KEY,
    uii             VARCHAR(64)     NOT NULL,
    strategy        VARCHAR(64)     NOT NULL,
    notional        NUMERIC(18, 2)  NOT NULL,
    approved        BOOLEAN         NOT NULL,
    reason          TEXT,
    adjusted_qty    NUMERIC(18, 6),
    ts              TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Daily P&L summary (materialised via end-of-day job)
CREATE TABLE IF NOT EXISTS platform.daily_pnl (
    id              BIGSERIAL       PRIMARY KEY,
    trade_date      DATE            NOT NULL,
    strategy        VARCHAR(64)     NOT NULL,
    num_trades      INTEGER         NOT NULL DEFAULT 0,
    gross_pnl       NUMERIC(18, 2)  NOT NULL DEFAULT 0,
    net_pnl         NUMERIC(18, 2)  NOT NULL DEFAULT 0,
    total_commission NUMERIC(14, 4) NOT NULL DEFAULT 0,
    total_slippage  NUMERIC(14, 4)  NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    UNIQUE (trade_date, strategy)
);
