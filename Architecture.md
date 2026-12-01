# System Architecture — Autonomous Trading & Investing Platform

**Version:** 0.5 (Sprint 6 planned)  
**Last updated:** 2026-12-01

---

## 1. System Overview

The platform is a four-module pipeline that evolves financial data into autonomous trading decisions. Each module is independently deployable and communicates asynchronously through Redpanda (Kafka-compatible). Synchronous pre-trade risk checks use gRPC.

```
┌────────────────────────────────────────────────────────────────────┐
│                        UDIE Module (Sprint 1)                      │
│  yfinance ──► Harvester ──► Redpanda: market-data                  │
│                         └──► ClickHouse: technical_candles         │
│  PostgreSQL: asset_registry, fundamental_reports, metadata         │
└────────────────────┬───────────────────────────────────────────────┘
                     │ market-data topic
┌────────────────────▼───────────────────────────────────────────────┐
│                     Alpha Factory (Sprint 2)                       │
│  Feast feature store ──► Polars backtester ──► Performance metrics │
│                                           └──► Redpanda: alpha-signals│
└────────────────────┬───────────────────────────────────────────────┘
                     │ alpha-signals topic
┌────────────────────▼───────────────────────────────────────────────┐
│                  Execution & Risk (Sprint 3)                       │
│  Strategy engine ──► Position sizer ──► gRPC risk check            │
│                                    └──► Redpanda: proposed-trades  │
│                                    └──► Redpanda: sized-trades     │
└────────────────────┬───────────────────────────────────────────────┘
                     │ closed-trades topic
┌────────────────────▼───────────────────────────────────────────────┐
│               Research & Adaptation (Sprint 4)                     │
│  HMM/GMM regime classifier ──► Brinson-Fachler attribution         │
│  PPO RL meta-agent ──► strategy parameter updates                  │
└────────────────────────────────────────────────────────────────────┘
```

---

## 2. Module 1 — UDIE (Unified Data Ingestion Engine)

### Responsibility
Ingest raw market data from external sources, normalize it to UII-keyed format, persist to analytical and operational stores, and stream it downstream.

### Components

#### 2.1 Harvester (`scripts/harvester.py`)
- **Input:** yfinance API (REST/WebSocket)
- **Output:** ClickHouse `default.technical_candles` + Redpanda `market-data` topic
- **Key design:** UII-to-ticker mapping table allows swapping data vendors without touching downstream code
- **Runs:** On-demand today; will be scheduled via cron or Faust in Sprint 2

#### 2.2 PostgreSQL (`finsa_postgres:5432`)
- **Role:** Operational (OLTP) store for instrument metadata and fundamentals
- **Tables:**
  - `platform.asset_registry` — master instrument registry; UII is the primary key across all systems
  - `platform.fundamental_reports` — periodic P&L snapshots (quarterly/annual)
  - `platform.metadata` — vendor symbol mappings, analyst ratings, arbitrary KV pairs
- **Access pattern:** Low-volume reads/writes; not on the hot path

#### 2.3 ClickHouse (`finsa_clickhouse:8123/19000`)
- **Role:** Analytical (OLAP) store for time-series market data and computed signals
- **Tables:**
  - `default.technical_candles` — raw OHLCV, partitioned by month, ordered by `(uii, timeframe, ts)`
  - `default.alpha_signals` — output from Alpha Factory
- **Materialized Views (run on ingest, not at query time):**
  - `mv_sma50` / `mv_sma200` — `AggregatingMergeTree` accumulating `avgState(close)`
  - `mv_bbands` — accumulates `avgState(close)` and `varSampState(close)` for Bollinger Band width
- **Port note:** Host port 9000 occupied by Zscaler VPN → remapped to **19000**

#### 2.4 Redpanda (`finsa_redpanda:19092`)
- **Role:** Async message bus between all modules
- **Topics:**

| Topic | Producer | Consumer |
|-------|----------|----------|
| `market-data` | Harvester | Alpha Factory (Sprint 2) |
| `alpha-signals` | Alpha Factory | Strategy engine (Sprint 3) |
| `proposed-trades` | Strategy engine | Risk checker (Sprint 3) |
| `sized-trades` | Risk checker | Execution layer (Sprint 3) |
| `closed-trades` | Execution layer | Research module (Sprint 4) |

#### 2.5 Redis (`finsa_redis:6379`)
- **Role:** Online feature store (sub-millisecond reads for live inference) and strategy state cache
- **Used by:** Alpha Factory (Sprint 2) for real-time feature serving via Feast; Research module (Sprint 4) for strategy registry and RL-assigned weights
- **Keys (Sprint 4):**
  - `strategy_registry` — JSON snapshot of strategy state/weights; authoritative over in-memory seed
  - `strategy_weights` — `{"SMA50x200": float, "BBands-MeanRevert": float}`; written by RL meta-agent, read by strategy engine every 30s

---

## 3. Module 2 — Alpha Factory (Sprint 2)

### Delivered Components (Sprint 2)
- **Feast (file-based offline + Redis online):** `feast_repo/feature_store.yaml` + `feast_repo/features.py`. Offline store uses Parquet snapshots in `data/features/` (not ClickHouseOfflineStore — avoids Python 3.14/Windows plugin incompatibility). Online store: Redis at localhost:6379. Two FeatureViews: `sma_cross_features` (close, sma50, sma200, sma_cross_signal) and `bbands_features` (bb_upper, bb_lower, bb_width, bb_z_score). Feature pipeline: `scripts/feature_pipeline.py` reads ClickHouse, computes features with Polars, writes Parquet.
- **Polars backtester (`scripts/backtester.py`):** Vectorized SMA50x200 crossover strategy. Position = +1 when sma50 > sma200, -1 otherwise, forward-filled through NaN gaps. Uses `rolling_mean(N, min_samples=N).over("uii")` — Polars 2.x renamed `min_periods` to `min_samples`.
- **Performance analytics:** Sharpe (1.32), Sortino (1.87), MaxDD (-13.80%), Calmar (3.24) for EQ.US.AAPL on 507 rows (2y daily data). Risk-free rate: 5% annual = 0.05/252 daily. Results persisted to PostgreSQL `platform.strategy_performance` with `ON CONFLICT DO UPDATE`.
- **Signal publisher:** Writes latest signal per instrument to ClickHouse `default.alpha_signals` and Redpanda `alpha-signals` topic. UII used as Kafka message key for per-instrument ordering guarantees.

---

## 4. Module 3 — Execution & Risk (Sprint 3)

### Sprint 3 Kafka Pipeline

```
alpha-signals topic
        |
        v
  strategy_engine.py  (Kafka consumer)
  Strategy Registry with regime gating
  Publishes: proposed-trades
        |
        v
  position_sizer.py   (Kafka consumer)
  Volatility Targeting / Fractional Kelly / Risk Parity
  Publishes: sized-trades
        |
        v
  execution_sim.py    (Kafka consumer)
  Simulated fills with slippage + commission
  gRPC risk gate check (in-process or HTTP)
  Publishes: closed-trades
  Persists: platform.trades, platform.daily_pnl (PostgreSQL)
        |
        v
  closed-trades topic
```

Additionally, `risk_gate.py` runs as a standalone gRPC server (port 50051) and validates
every order before it enters `sized-trades`. `execution_sim.py` imports the risk gate
in-process for zero-latency checks and falls back to HTTP if the import is unavailable.

### Sprint 3 Script Table

| Script | Role |
|--------|------|
| `scripts/risk_gate.py` | Pre-trade risk gate: 4 ordered checks (concentration, max order notional, daily loss, max position notional). gRPC server on :50051 with HTTP fallback. |
| `scripts/strategy_engine.py` | Kafka consumer for `alpha-signals` and `market-regimes`. Strategy Registry with regime gating. Publishes to `proposed-trades`. |
| `scripts/position_sizer.py` | Kafka consumer for `proposed-trades`. Three-way sizing (Volatility Targeting, Fractional Kelly, Risk Parity); most conservative wins. Publishes to `sized-trades`. |
| `scripts/execution_sim.py` | Kafka consumer for `sized-trades`. Simulated fills with slippage and commission. Integrates risk gate. Persists to PostgreSQL. Publishes to `closed-trades`. |
| `scripts/proto/risk_gate.proto` | gRPC service definition: `CheckOrder` and `GetLimits` RPCs. |
| `scripts/sql/05_execution_schema.sql` | 4 new PostgreSQL tables: `platform.trades`, `platform.proposed_trades`, `platform.risk_gate_log`, `platform.daily_pnl`. |

### Key Design Parameters

| Parameter | Value |
|-----------|-------|
| `max_order_notional` | $50,000 |
| `max_position_notional` | $200,000 |
| `daily_loss_limit` | $10,000 |
| `max_concentration` | 25% of PORTFOLIO_NAV |
| `PORTFOLIO_NAV` | $1,000,000 (fixed) |
| `TARGET_RISK_PCT` | 1% |
| `KELLY_FRACTION` | 0.5 |
| `MAX_SINGLE_WEIGHT` | 20% of NAV |
| `ANNUALISED_VOL_WINDOW` | 20 days |
| `SLIPPAGE_BPS` | 5 |
| `COMMISSION_BPS` | 2 |
| `MIN_COMMISSION` | $1.00 |

### Strategy Registry (Sprint 3 — in-memory)

| Strategy | Status | Suitable Regimes |
|----------|--------|-----------------|
| SMA50x200 | ACTIVE | Bull-Quiet, Bull-Volatile, UNKNOWN |
| BBands-MeanRevert | INACTIVE (placeholder) | Bear-Quiet, Bear-Volatile |

> Sprint 4 upgraded this to Redis-primary with in-memory fallback. See Module 4 section.

---

## 5. Module 4 — Research & Adaptation (Sprint 4)

### Delivered Components (Sprint 4)

#### 5.1 HMM Market Regime Classifier (`scripts/regime_classifier.py`)
- **Input:** ClickHouse `default.technical_candles` — last 60 daily closes per instrument
- **Algorithm:** 4-state Gaussian HMM via `hmmlearn`; states sorted by (mean_return, mean_vol) and mapped to Bull-Quiet / Bull-Volatile / Bear-Quiet / Bear-Volatile
- **Fallback (no hmmlearn):** 2×2 threshold classifier — return>0 → Bull/Bear, ann_vol>median → Volatile/Quiet
- **Output:** Publishes to `market-regimes` Kafka topic; upserts `platform.regime_current`; appends `platform.regime_log`
- **Run interval:** 60 seconds (`run_loop`); single pass available via `run_once`

#### 5.2 Brinson-Fachler Post-Trade Attribution (`scripts/brinson_attribution.py`)
- **Input:** `platform.trades` WHERE `ts_close BETWEEN start_date AND end_date AND pnl_net IS NOT NULL`
- **Decomposition:** allocation = (w_p - w_b)*(R_bi - R_b), selection = w_b*(R_pi - R_bi), interaction = (w_p - w_b)*(R_pi - R_bi)
- **Benchmark:** Equal-weight (1/N) — R_bi = R_pi per asset in single-portfolio mode, so allocation captures weight deviation × return spread vs mean
- **Output dimensions:** by_strategy, by_regime, by_asset; persisted to `platform.attribution` as JSONB

#### 5.3 PPO RL Meta-Agent (`scripts/rl_meta_agent.py`)
- **Observation space:** Box(8,) — 4-dim regime one-hot + sma_sharpe + bbands_sharpe + portfolio_drawdown + padding
- **Action space:** Box(2,) — [w_sma, w_bbands] softmax-normalized strategy weights
- **Backend:** Stable-Baselines3 PPO when installed; manual REINFORCE (2×8 theta matrix, Adam-like update) when not
- **Reward:** sum(pnl_net) over last 5 closed trades; −0.1 penalty if max_drawdown > 5%
- **Output:** Writes `{"SMA50x200": w1, "BBands-MeanRevert": w2}` to Redis key `strategy_weights`
- **Checkpoint:** `data/rl_checkpoints/ppo_meta_agent.zip` (SB3) or `data/rl_checkpoints/manual_policy_theta.npy` (fallback)

#### 5.4 Redis-backed Strategy Registry (upgraded `scripts/strategy_engine.py`)
- Redis key `strategy_registry` (JSON) is authoritative; in-memory dict is seed/fallback
- Registry synced from Redis at startup; saved to Redis after every regime state change
- RL weights refreshed from Redis key `strategy_weights` every 30 seconds in consume loop
- `build_proposed_trade` applies RL weight; falls back to registry weight, then 1.0

#### 5.5 Sprint 4 SQL Schema (`scripts/sql/06_research_schema.sql`)
- 5 new tables in `platform` schema: `regime_log`, `regime_current`, `attribution`, `rl_actions`, `strategy_registry`
- `strategy_registry` is an audit trail / PostgreSQL fallback for the Redis-primary registry

### Sprint 4 Kafka Topics Added

| Topic | Producer | Consumer |
|-------|----------|----------|
| `market-regimes` | regime_classifier.py | strategy_engine.py |

### Strategy Registry (Sprint 4 — Redis-backed)

| Strategy | Status | Suitable Regimes | Weight |
|----------|--------|-----------------|--------|
| SMA50x200 | ACTIVE | Bull-Quiet, Bull-Volatile, UNKNOWN | 0.7 (RL-tunable) |
| BBands-MeanRevert | INACTIVE | Bear-Quiet, Bear-Volatile | 0.3 (RL-tunable) |

---

## 6. Data Flow Diagram

```
External Data Sources
    yfinance (REST)
         │
         ▼
   Harvester (Python)
    ├──► ClickHouse.technical_candles  ◄──┐
    │                                     │  Materialized Views
    │    ClickHouse.mv_sma50             │  (computed on ingest)
    │    ClickHouse.mv_sma200            │
    │    ClickHouse.mv_bbands            │
    │                                     │
    └──► Redpanda: market-data
              │
              ▼
         Faust consumer (Sprint 2)
              │
              ├──► Feast (offline → ClickHouse, online → Redis)
              │
              ▼
         Polars Backtester
              │
              ├──► PostgreSQL: strategy_performance
              │
              └──► Redpanda: alpha-signals
                        │
                        ▼
                  Strategy Engine (Faust)
                        │
                        ▼
                  Position Sizer
                        │
                        ▼ (gRPC)
                  Pre-trade Risk Check
                        │
                        ▼
              Redpanda: sized-trades
                        │
                        ▼
              Simulated Execution Layer
                        │
                        ▼
              Redpanda: closed-trades
                        │
                        ▼
              Research / RL Module
```

---

## 7. Infrastructure Port Map

| Service | Host Port | Container Port | Protocol | Notes |
|---------|-----------|----------------|----------|-------|
| PostgreSQL | 5432 | 5432 | TCP | — |
| ClickHouse HTTP | 8123 | 8123 | HTTP | Used by verify script |
| ClickHouse TCP | **19000** | 9000 | TCP | Remapped; host 9000 = Zscaler |
| Redpanda Kafka | 19092 | 9092 | TCP | External listener |
| Redpanda Schema Registry | 18081 | 8081 | HTTP | — |
| Redpanda Admin API | 9644 | 9644 | HTTP | Healthcheck endpoint |
| Redis | 6379 | 6379 | TCP | — |
| gRPC / HTTP Risk Gate | **50051** | — | gRPC / HTTP | risk_gate.py; HTTP fallback when grpcio not installed |

---

## 8. Module 1 — Data Collection Management (Sprint 6)

### Overview

Sprint 6 adds a persistent, scheduled data collection layer alongside the existing on-demand harvester. The goal is continuous OHLCV coverage across all registered instruments without manual intervention.

### 8.1 New PostgreSQL Tables (`scripts/sql/07_data_collection_schema.sql`)

```sql
-- Source registry: one row per data provider
platform.data_sources
  id          SERIAL PRIMARY KEY
  name        VARCHAR(64) UNIQUE NOT NULL   -- e.g. "yfinance", "nsepy", "twelve_data"
  provider    VARCHAR(32) NOT NULL           -- canonical provider key
  api_key     TEXT                           -- NULL for free providers; stored encrypted (future)
  rate_limit  INT DEFAULT 5                  -- requests per minute
  is_active   BOOLEAN DEFAULT TRUE
  config      JSONB DEFAULT '{}'             -- provider-specific params
  created_at  TIMESTAMPTZ DEFAULT NOW()
  updated_at  TIMESTAMPTZ DEFAULT NOW()

-- Job audit log: one row per collection attempt
platform.collection_jobs
  id           BIGSERIAL PRIMARY KEY
  source_id    INT REFERENCES platform.data_sources(id)
  uii          VARCHAR(64) NOT NULL
  timeframe    VARCHAR(8) NOT NULL            -- '1d', '1h', '15m'
  status       VARCHAR(16) NOT NULL           -- 'success', 'error', 'skipped'
  rows_fetched INT DEFAULT 0
  rows_written INT DEFAULT 0
  duration_ms  INT
  error_msg    TEXT
  started_at   TIMESTAMPTZ DEFAULT NOW()
  finished_at  TIMESTAMPTZ

-- Rolling stats: updated after every job run
platform.collection_stats
  uii           VARCHAR(64) NOT NULL
  timeframe     VARCHAR(8) NOT NULL
  source_id     INT REFERENCES platform.data_sources(id)
  last_fetched_at TIMESTAMPTZ
  total_rows    BIGINT DEFAULT 0
  gap_count     INT DEFAULT 0                 -- missing expected intervals
  success_rate  NUMERIC(5,2) DEFAULT 100.0   -- last 7 days success %
  PRIMARY KEY (uii, timeframe, source_id)
```

### 8.2 Data Collector (`scripts/data_collector.py`)

Runs as a standalone long-lived process alongside the harvester. Uses **APScheduler** with:

| Schedule | Trigger | Market | Timeframes |
|----------|---------|--------|-----------|
| EOD daily | Cron 18:30 IST / 17:00 ET Mon–Fri | US+India | 1d |
| Hourly intraday | Interval 60 min, 09:15–15:30 IST / 09:30–16:00 ET | US+India | 1h |
| 15-min intraday | Interval 15 min, 09:15–15:30 IST / 09:30–16:00 ET | US+India | 15m |

Flow per scheduled job:
1. Read active sources from `platform.data_sources`
2. For each active UII in `platform.asset_registry`, call harvester logic per source
3. Write candles to ClickHouse `default.technical_candles` (upsert by uii + timeframe + ts)
4. Insert row into `platform.collection_jobs`
5. Upsert `platform.collection_stats` (increment total_rows, recalculate success_rate_7d)
6. Publish collection event to Redpanda `data-collection-events` topic (optional — for UI live feed)

### 8.3 New API Endpoints (`scripts/api_server.py` additions)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/data/sources` | List all configured sources |
| `POST` | `/data/sources` | Add a new source |
| `PATCH` | `/data/sources/{id}` | Toggle active / update config |
| `GET` | `/data/collection/stats` | Per-UII coverage stats grouped by asset class / country |
| `GET` | `/data/collection/jobs` | Last 100 job runs with status + timing |
| `POST` | `/data/collection/run` | Manual trigger: `{uii, timeframe, source_id}` |

### 8.4 Data Sources — Phase Plan

| Phase | Source | Asset Classes | Auth | Cost | Notes |
|-------|--------|--------------|------|------|-------|
| 1 (Sprint 6) | yfinance | EQ.US, EQ.IN, CR.XX | None | Free | Existing harvester; wraps into scheduler |
| 1 (Sprint 6) | NSEPy | FO.IN | None | Free | India F&O OHLCV; no API key required |
| 2 (Sprint 7) | Twelve Data | EQ.US, EQ.IN, CR.XX | API key | 800 credits/day free | Global intraday; more reliable than yfinance for 15m |
| 2 (Sprint 7) | EODHD | Global | API key | $19/month | Most comprehensive; FI + FX coverage |

---

## 10. Universal Instrument Identifier (UII)

Format: `{AssetClass}.{Country}.{Symbol}`

| Asset Class | Country | Example |
|-------------|---------|---------|
| `EQ` — Equity | `IN` — India | `EQ.IN.SBIN` |
| `EQ` — Equity | `US` — USA | `EQ.US.AAPL` |
| `CR` — Crypto | `XX` — Cross-listed | `CR.XX.BTC` |
| `FO` — Futures/Options | `IN` — India | `FO.IN.NIFTY26NOV26000CE` |
| `FI` — Fixed Income | — | `FI.US.TLT` |
| `FX` — Forex | — | `FX.XX.EURUSD` |

UII is the primary key in `asset_registry` and the partition/sort key in `technical_candles`. All inter-service messages carry UII as the Kafka message key.

---

## 9. Technology Choices Summary

| Concern | Technology | Rationale |
|---------|-----------|-----------|
| Message bus | Redpanda | Kafka-compatible, C++, no ZooKeeper, dev-container mode — simpler than full Kafka |
| OLAP store | ClickHouse | Column-oriented, Materialized Views, best-in-class for time-series aggregations |
| OLTP store | PostgreSQL | Mature, ACID, ideal for instrument metadata and fundamentals |
| Feature store | Feast (local) | Offline (ClickHouse) + online (Redis) in one abstraction |
| DataFrame | Polars | 10–50× faster than Pandas on vectorized operations; lazy execution graph |
| Stream processing | Faust (Python) | Kafka-native Python library; simpler than local Flink — Sprint 2 |
| Risk checks | gRPC + HTTP fallback | Low-latency synchronous RPC; schema-enforced via protobuf; HTTP fallback avoids hard grpcio dep in dev — Sprint 3 |
| Position sizing | Volatility Targeting + Fractional Kelly + Risk Parity | Three-way sizing: most conservative wins; TARGET_RISK_PCT=1%, KELLY_FRACTION=0.5 — Sprint 3 |
| RL agent | PPO (Stable-Baselines3) | Well-understood, stable policy gradient; good for continuous action spaces — Sprint 4 |
| UI framework | Next.js 15 (App Router) | React server + client components; file-based routing; zero-config dev server — Sprint 5 |
| UI state | TanStack Query v5 + Zustand v5 | Query: polling + cache invalidation; Zustand: persisted nav state (selectedUii, currentModule) |
| UI charting | lightweight-charts v5 | Financial OHLCV charts with volume, SMA overlays, WebSocket live feed |
| UI tables | AG Grid Community v32 | High-performance grid with cell flash, custom renderers; `ag-theme-balham-dark` |

---

## 10. Module 5 — Operational Dashboard (Sprint 5 / Current)

### Overview

A single-page Next.js 15 application (`ui/`) exposes all backend data via a FastAPI bridge. The UI is an operational control panel for a quant developer — high data density, terminal aesthetic, no consumer-facing polish.

### UI Bridge — FastAPI (`scripts/api_server.py` on port 8001)

Wraps all data sources behind a unified REST API consumed by the Next.js frontend:

| Endpoint | Source | Consumer |
|----------|--------|----------|
| `GET /assets` | PostgreSQL `platform.asset_registry` | AssetRail |
| `GET /candles/{uii}` | ClickHouse `default.technical_candles` | CandleChart |
| `GET /indicators/{uii}` | ClickHouse indicator views | TechTable |
| `GET /regime/current` | PostgreSQL `platform.regime_current` | MacroCards, RegimeTelemetry |
| `GET /positions` | PostgreSQL `platform.trades` | PositionsTable |
| `GET /backtest/results` | PostgreSQL `platform.strategy_performance` | StrategyCatalog, BacktestKPI |
| `GET /alpha/signals` | ClickHouse `default.alpha_signals` | AlphaSignals |
| `GET /rl/actions` | PostgreSQL `platform.rl_actions` | RLTrace |
| `GET /rl/weights` | Redis key `rl_weights` | RLTrace |
| `GET /strategy/registry` | PostgreSQL `platform.strategy_registry` | StrategyRegistry |
| `GET /risk/gatelog` | PostgreSQL `platform.risk_gate_log` | RiskGate |
| `GET /risk/daily` | PostgreSQL `platform.daily_pnl` | RiskGate |
| `GET /attribution/latest` | PostgreSQL `platform.attribution` | Attribution |
| `GET /health` | Live ping each service | InfraHealth |
| `GET /kafka/lag` | Kafka AdminClient | InfraHealth |
| `PATCH /strategy/{name}/state` | Redis + PostgreSQL | StrategyRegistry toggle |
| `WS /ws/candles/{uii}` | ClickHouse live query | CandleChart live tick |

### UI Structure

```
ui/
├── app/
│   ├── layout.tsx                  # Root layout — ClientShell wrapper
│   ├── module1/                    # Data Observatory
│   │   ├── chart/page.tsx          # AssetRail + CandleChart + MacroCards rail
│   │   ├── indicators/page.tsx     # AssetRail + TechTable
│   │   └── macro/page.tsx          # MacroCards full width
│   ├── module2/                    # Alpha Factory
│   │   ├── strategies/page.tsx     # StrategyCatalog
│   │   ├── backtest/page.tsx       # BacktestKPI
│   │   ├── signals/page.tsx        # AlphaSignals
│   │   └── sandbox/page.tsx        # AlphaSandbox
│   ├── module3/                    # Execution & Risk
│   │   ├── positions/page.tsx      # RegimeTelemetry + PositionsTable + RiskGate
│   │   ├── risk/page.tsx           # RiskGate standalone
│   │   ├── attribution/page.tsx    # Attribution chart
│   │   └── rl/page.tsx             # RLTrace
│   └── module4/                    # Infra & Settings
│       ├── health/page.tsx         # InfraHealth (service cards + Kafka lag)
│       ├── kafka/page.tsx          # InfraHealth (Kafka focus)
│       └── registry/page.tsx       # StrategyRegistry
├── components/
│   ├── ClientShell.tsx             # App shell with Alt+1-4 keyboard shortcuts
│   ├── layout/
│   │   ├── IconRail.tsx            # 48px left icon rail; hover-open flyout
│   │   ├── FlyoutNav.tsx           # Sub-module flyout panel
│   │   └── MainViewport.tsx        # Content area
│   ├── module1/
│   │   ├── AssetRail.tsx           # Instrument picker with country + class filters
│   │   ├── CandleChart.tsx         # lightweight-charts OHLCV + SMA + Volume + WS
│   │   ├── TechTable.tsx           # AG Grid indicator table
│   │   └── MacroCards.tsx          # Regime cards; compact or rail mode
│   ├── module2/
│   │   ├── StrategyCatalog.tsx     # AG Grid backtest results
│   │   ├── BacktestKPI.tsx         # Strategy selector + KPI cards + equity curve
│   │   ├── AlphaSignals.tsx        # CSS grid signal feed
│   │   └── AlphaSandbox.tsx        # Read-only Python viewer + Run button
│   ├── module3/
│   │   ├── RegimeTelemetry.tsx     # 200px regime sidebar
│   │   ├── PositionsTable.tsx      # AG Grid open/closed positions
│   │   ├── RiskGate.tsx            # PnL gauge + gate decision log
│   │   ├── Attribution.tsx         # Recharts stacked bar attribution
│   │   └── RLTrace.tsx             # Weight bars + RL action log
│   ├── module4/
│   │   ├── InfraHealth.tsx         # Service health cards + Kafka lag grid
│   │   └── StrategyRegistry.tsx    # AG Grid with live ACTIVE/INACTIVE toggle
│   ├── ErrorBoundary.tsx           # Class component; Retry button
│   └── Skeleton.tsx                # Shimmer loading states
└── lib/
    ├── api.ts                      # All fetch helpers + types; BASE = :8001
    └── store.ts                    # Zustand persist (selectedUii, currentModule)
```

### Design Tokens

| Token | Value | Usage |
|-------|-------|-------|
| Canvas | `#121216` | Page background |
| Surface | `#181820` | Cards, panels |
| Border | `#262632` | All dividers |
| Primary | `#1B365D` | Active nav, hover states |
| Accent | `#3D6A9E` | Links, EQ color |
| PnL+ | `#2E7D32` | Positive values |
| PnL− | `#C62828` | Negative values, errors |
| Muted | `#9E9E9E` | Labels, secondary text |

### Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Alt+1` | Navigate to Module 1 → Chart View |
| `Alt+2` | Navigate to Module 2 → Strategy Catalog |
| `Alt+3` | Navigate to Module 3 → Positions & PnL |
| `Alt+4` | Navigate to Module 4 → Service Health |
