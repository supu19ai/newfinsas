# Product Requirements Document — Autonomous Trading & Investing Platform

**Version:** 0.5  
**Last updated:** 2026-12-01  
**Status:** Sprints 1–5 delivered; Sprint 6 planned

---

## 1. Product Vision

An autonomous, self-improving trading and investing platform that:
1. Ingests multi-asset financial data from public and licensed sources
2. Engineers alpha signals using quantitative methods
3. Runs vectorized backtests to validate signal quality
4. Executes simulated trades through a strategy engine with risk controls
5. Adapts strategy parameters via reinforcement learning based on realized outcomes

The platform operates locally in development and is designed to scale to cloud deployment without architecture changes.

---

## 2. User

**Primary user:** A quantitative researcher / developer building, testing, and operating systematic trading strategies.

**Key pain points solved:**
- Eliminate manual data collection and normalization
- Replace Excel-based backtesting with vectorized, reproducible code
- Enforce consistent risk rules across all strategies automatically
- Surface strategy performance degradation before it becomes a drawdown

---

## 3. Functional Requirements

### Module 1 — UDIE (Data Ingestion Engine) — DELIVERED

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M1-01 | Ingest daily OHLCV candles for US equities, Indian equities, and crypto via yfinance | P0 | Done |
| M1-02 | Normalize all instruments to UII format; store vendor mappings in metadata table | P0 | Done |
| M1-03 | Persist OHLCV in ClickHouse `technical_candles`, partitioned by month, ordered by `(uii, timeframe, ts)` | P0 | Done |
| M1-04 | Compute SMA50, SMA200, Bollinger Bands at ingest time via ClickHouse Materialized Views | P1 | Done (MV skeleton; rolling window fix in Sprint 2) |
| M1-05 | Stream every ingest event to Redpanda `market-data` topic with UII as message key | P0 | Done |
| M1-06 | Store instrument master data in PostgreSQL `asset_registry` table | P0 | Done |
| M1-07 | Store fundamental reports (revenue, EPS, P/E, market cap) in `fundamental_reports` table | P1 | Done (table created; population scheduled Sprint 2) |
| M1-08 | Support ingest of futures/options instruments (UII format `FO.{country}.{symbol}`) | P2 | Done (schema supports; yfinance data for FO not yet fetched) |

### Module 1 — Data Collection Management (M1-DM) — Sprint 6

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M1-DM-01 | Source registry: manage data providers (yfinance, NSEPy, Twelve Data, EODHD) with per-source config (API key, rate limits, enabled flag) stored in `platform.data_sources` | P0 | Planned |
| M1-DM-02 | Continuous collection loop via APScheduler: 1d EOD (18:30 IST / 17:00 ET cron), 1h interval (market hours), 15m interval (market hours); survives restarts | P0 | Planned |
| M1-DM-03 | Collection job log in `platform.collection_jobs`: one row per run, tracks uii, timeframe, source, rows fetched, rows written, duration_ms, status (success/error), error_msg | P0 | Planned |
| M1-DM-04 | Rolling stats per asset/timeframe/source in `platform.collection_stats`: last_fetched_at, total_rows, gap_count, success_rate_7d | P1 | Planned |
| M1-DM-05 | Gap detection: compare expected row count (trading-days × intervals) vs actual rows in ClickHouse; surface per-UII coverage percentage | P1 | Planned |
| M1-DM-06 | Manual trigger via API: `POST /data/collection/run` accepts uii + timeframe + source; runs harvester synchronously; returns job result | P1 | Planned |
| M1-DM-07 | Phase 2 source: NSEPy for India FO (Futures & Options) data — `FO.IN.*` instruments currently have no yfinance data | P2 | Planned |
| M1-DM-08 | Phase 3 source: Twelve Data or EODHD via source registry config — adds intraday global coverage | P2 | Planned |

### Module 2 — Alpha Factory — DELIVERED (Sprint 2)

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M2-01 | Register `technical_candles` as a Feast offline data source | P0 | Done |
| M2-02 | Define feature views: SMA crossover, Bollinger Band width, RSI | P0 | Done (SMA crossover + BBands implemented; RSI deferred to Sprint 3) |
| M2-03 | Materialize features to Redis online store for sub-millisecond access | P0 | Done (Feast materialize_incremental to Redis; requires feast apply before use) |
| M2-04 | Implement vectorized event-driven backtester using Polars | P0 | Done |
| M2-05 | Compute performance metrics: Sharpe, Sortino, Maximum Drawdown, Calmar | P0 | Done |
| M2-06 | Persist backtest results to PostgreSQL `strategy_performance` table | P1 | Done |
| M2-07 | Publish alpha signals to ClickHouse `alpha_signals` and Redpanda `alpha-signals` | P0 | Done |

### Module 3 — Execution & Risk — DELIVERED (Sprint 3)

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M3-01 | Consume `alpha-signals` via Faust; apply strategy rules; emit `proposed-trades` | P0 | Done |
| M3-02 | Position sizing: Volatility Targeting + Fractional Kelly Criterion | P0 | Done |
| M3-03 | Pre-trade risk gate (gRPC): notional limit, concentration limit, drawdown limit | P0 | Done |
| M3-04 | Approved trades emitted to `sized-trades` topic | P0 | Done |
| M3-05 | Simulated execution layer: fill at next-bar open with configurable slippage | P1 | Done |
| M3-06 | Closed trades written to `closed-trades` topic | P0 | Done |

### Module 4 — Research & Adaptation — DELIVERED (Sprint 4)

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M4-01 | HMM/GMM regime classifier on `technical_candles` — 4 states: Bull-Quiet, Bull-Volatile, Bear-Quiet, Bear-Volatile | P0 | Done |
| M4-02 | Brinson-Fachler attribution: decompose PnL into allocation, selection, interaction by strategy/regime/asset | P1 | Done |
| M4-03 | PPO RL meta-agent: adjusts strategy weights via Redis; SB3 PPO or manual REINFORCE fallback | P2 | Done |
| M4-04 | Regime labels published to `market-regimes` Kafka topic; strategy engine applies regime gating | P1 | Done |
| M4-05 | Redis-backed strategy registry: Redis primary, in-memory fallback; RL weights refreshed every 30s | P1 | Done |
| M4-06 | 5 new PostgreSQL tables: `regime_log`, `regime_current`, `attribution`, `rl_actions`, `strategy_registry` | P1 | Done |

---

## 4. Non-Functional Requirements

| ID | Requirement | Constraint |
|----|-------------|-----------|
| NFR-01 | All containers run within 3% CPU on the host | Hard limit — host is a single developer workstation |
| NFR-02 | Total container memory ≤ 3.75 GB | PG 512 MB + CH 2 GB + Redpanda 1 GB + Redis 128 MB |
| NFR-03 | Harvester completes a full 8-instrument ingest in < 60 seconds | yfinance rate limits are the bottleneck |
| NFR-04 | ClickHouse query for 30-day SMA on a single instrument returns in < 500 ms | With MergeTree on (uii, timeframe, ts) this is a single-partition scan |
| NFR-05 | All data keyed by UII; no vendor symbols in business logic | Enforced at schema level |
| NFR-06 | Infrastructure is fully declarative (docker-compose.yml); reproducible with one command | No manual setup steps beyond `docker compose up` |

---

## 5. Data Model Summary

### Asset Classes Supported

| Code | Description | Example UII |
|------|-------------|-------------|
| EQ | Equity | EQ.US.AAPL, EQ.IN.SBIN |
| CR | Cryptocurrency | CR.XX.BTC, CR.XX.ETH |
| FO | Futures & Options | FO.IN.NIFTY26NOV26000CE |
| FI | Fixed Income | FI.US.TLT (future) |
| FX | Forex | FX.XX.EURUSD (future) |

### Instruments Seeded

| UII | Name | Exchange |
|-----|------|----------|
| EQ.US.AAPL | Apple Inc. | NASDAQ |
| EQ.US.MSFT | Microsoft Corporation | NASDAQ |
| EQ.US.TSLA | Tesla Inc. | NASDAQ |
| EQ.IN.SBIN | State Bank of India | NSE |
| EQ.IN.RELIANCE | Reliance Industries | NSE |
| EQ.IN.INFY | Infosys Limited | NSE |
| CR.XX.BTC | Bitcoin | — |
| CR.XX.ETH | Ethereum | — |
| FO.IN.NIFTY26NOV26000CE | NIFTY 26000 CE Nov 2026 | NSE |

---

## 6. Out of Scope (Local Dev Phase)

- Live order execution via broker API (Interactive Brokers, Zerodha Kite)
- Real-time tick data (sub-minute candles require licensed feeds)
- Multi-user access or authentication
- Cloud deployment (AWS/GCP/Azure)
- Regulatory reporting or compliance

---

## 7. Sprint Roadmap

| Sprint | Module | Key Deliverable | Target |
|--------|--------|-----------------|--------|
| Sprint 1 | UDIE | Docker infra + PostgreSQL + ClickHouse + harvester | Done |
| Sprint 2 | Alpha Factory | Feast + Polars backtester + performance analytics | Done |
| Sprint 3 | Execution & Risk | Faust strategy engine + position sizing + gRPC risk | Done |
| Sprint 4 | Research | HMM regime classifier + Brinson attribution + PPO RL + Redis registry | Done |
| Sprint 5 | UI Dashboard | Next.js operational control panel — all 4 modules wired | Done |
| Sprint 6 | Data Collection Mgmt | Source registry + APScheduler loop + collection stats dashboard in Module 1 | Planned |

### Sprint 3 Deliverables (Implemented)

- `scripts/strategy_engine.py` — Kafka consumer on `alpha-signals`; Strategy Registry with regime gating (Bull-Quiet activates SMA50x200, Bear-Volatile deactivates it); publishes to `proposed-trades`
- `scripts/position_sizer.py` — Volatility Targeting + Fractional Kelly (0.5× full Kelly) + Risk Parity headroom check; publishes to `sized-trades`
- `scripts/risk_gate.py` — Pre-trade risk gate with 4 checks (max order notional 50k, max position notional 200k, daily loss limit 10k, concentration ≤ 25% of 1M NAV); gRPC server on port 50051 with HTTP fallback
- `scripts/execution_sim.py` — Simulated fills with 5 bps slippage + 2 bps commission; PostgreSQL persistence; publishes to `closed-trades`
- `scripts/sql/05_execution_schema.sql` — 4 tables: `platform.trades`, `platform.proposed_trades`, `platform.risk_gate_log`, `platform.daily_pnl`
- All M3-01 through M3-06 requirements delivered; Module 3 status updated to DELIVERED

### Sprint 4 Deliverables (Implemented)

- `scripts/regime_classifier.py` — HMM Market Regime Service; 4-state Gaussian HMM via hmmlearn with 2×2 threshold fallback; publishes to `market-regimes` topic; upserts `platform.regime_current`; self-test 4/4 PASS
- `scripts/brinson_attribution.py` — Brinson-Fachler post-trade attribution; decomposes by strategy/regime/asset; persists to `platform.attribution` as JSONB; self-test 4/4 PASS
- `scripts/rl_meta_agent.py` — PPO RL meta-agent; SB3 PPO with manual REINFORCE fallback; writes strategy weights to Redis; self-test 4/4 PASS (Unicode chars replaced for Windows cp1252 compatibility)
- `scripts/strategy_engine.py` (upgraded) — Redis-backed registry; RL weights from Redis applied every 30s; new Test 6 for RL weight injection; 6/6 PASS
- `scripts/sql/06_research_schema.sql` — 5 tables: `platform.regime_log`, `platform.regime_current`, `platform.attribution`, `platform.rl_actions`, `platform.strategy_registry`; applied to finsa_postgres
- All M4-01 through M4-06 requirements delivered; Module 4 status updated to DELIVERED

### Sprint 5 — UI Dashboard (Implemented)

#### Module 5 — Operational Control Panel

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| M5-01 | Next.js App Router application on port 3000; 48px IconRail + MainViewport shell | P0 | Done |
| M5-02 | Module 1 — Data Observatory: CandleChart (lightweight-charts v5), AssetRail with class+country filters, TechTable (AG Grid), MacroCards regime panel | P0 | Done |
| M5-03 | Module 2 — Alpha Factory: StrategyCatalog (AG Grid), BacktestKPI (Recharts), AlphaSignals feed, AlphaSandbox code viewer | P0 | Done |
| M5-04 | Module 3 — Execution & Risk: PositionsTable (AG Grid, open/closed tabs), RegimeTelemetry sidebar, RiskGate with PnlGauge, Attribution stacked chart, RLTrace split panel | P0 | Done |
| M5-05 | Module 4 — Infra & Settings: InfraHealth cards (4 services), Kafka lag AG Grid, StrategyRegistry with ACTIVE/INACTIVE toggle | P0 | Done |
| M5-06 | FastAPI bridge (`scripts/api_server.py`) on port 8001; all backend data exposed as REST + WebSocket endpoints | P0 | Done |
| M5-07 | WebSocket live candle feed `/ws/candles/{uii}?timeframe=...` | P1 | Done |
| M5-08 | Keyboard shortcuts Alt+1-4 for module navigation | P2 | Done |
| M5-09 | TanStack React Query v5 for all data fetching; Zustand v5 with persist for client state | P0 | Done |
| M5-10 | Dark terminal aesthetic: canvas #121216, Roboto Mono data font, Inter UI font, asset-class color coding | P1 | Done |

#### Sprint 5 Deliverables

- `ui/` — Next.js 15 application (Node.js 24.22.2)
  - `app/` — 14 page files across 4 modules (all wired to components)
  - `components/layout/` — IconRail (with flyout nav + MODULE_DEFS export), MainViewport, ClientShell (keyboard shortcuts)
  - `components/module1/` — AssetRail, CandleChart, TechTable, MacroCards
  - `components/module2/` — StrategyCatalog, BacktestKPI, AlphaSignals, AlphaSandbox
  - `components/module3/` — PositionsTable, RegimeTelemetry, RiskGate (PnlGauge), Attribution, RLTrace
  - `components/module4/` — InfraHealth, StrategyRegistry
  - `lib/api.ts` — all fetch functions; BASE = `http://localhost:8001`
  - `lib/store.ts` — Zustand store with selectedUii + currentModule persist
- `scripts/api_server.py` (upgraded) — added `/rl/weights` endpoint (Redis `rl_weights` key)
