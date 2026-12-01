# Session Work Log — Autonomous Trading & Investing Platform

---

## Session 1 — Project Kickoff & Sprint 1 (2026-11-29 to 2026-11-30)

### Objectives
- Understand project requirements from `Initial documents/` (Local Development.docx + High Level Design)
- Complete Sprint 1: Tasks 1.1 through 1.4

---

### Work Log

#### Phase 1 — Project Understanding
- Read Local Development.docx and High Level Design document in full
- Extracted: 4-module build sequence, UII format, Kafka topic names, technology choices
- Key insight: local dev must be resource-constrained (3% CPU per container) due to running on a developer workstation alongside Zscaler VPN
- Port conflict identified: Zscaler's `ZSATunnel` process holds host port 9000 → ClickHouse TCP remapped to 19000

---

#### Task 1.1 — Docker Infrastructure

**Goal:** Provision PostgreSQL, ClickHouse, Redpanda, Redis via docker-compose.yml with CPU/memory caps.

**Key decisions:**
- Compose spec format (no `version:` key) required for `deploy.resources.limits` on Docker Desktop
- ClickHouse healthcheck cannot use `curl` (not in image); switched to `clickhouse-client --query 'SELECT 1'`
- CPU cap: 0.03 (3%) per container. ClickHouse startup at this cap: ~3 minutes
- Memory caps: CH=2G, Redpanda=1G, PG=512M, Redis=128M

**Result:** All 4 services healthy. `docker compose ps` shows `(healthy)` for all.

---

#### Task 1.2 — PostgreSQL Schema

**Goal:** Create `platform` schema with 3 tables; seed 9 instruments.

**Files created:**
- `scripts/sql/01_schema.sql` — schema + tables
- `scripts/sql/02_seed.sql` — 9 instruments + 8 yfinance metadata entries

**Key design choices:**
- UII as VARCHAR(64) PRIMARY KEY across all tables — no surrogate keys for the main registry
- `fundamental_reports` uses UNIQUE(uii, report_date, period_type) for idempotent upserts
- `metadata` table uses PRIMARY KEY(uii, key) + ON CONFLICT DO UPDATE — acts as a typed KV store
- FO contract (NIFTY26NOV26000CE) seeded without yfinance ticker — no yfinance mapping available

**Applied via:**
```bash
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/01_schema.sql
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/02_seed.sql
```

**Verified:** `SELECT COUNT(*) FROM platform.asset_registry` → 9

---

#### Task 1.3 — ClickHouse Schema + Redpanda Topics

**Goal:** Create `technical_candles`, `alpha_signals`, 3 Materialized Views, 5 Redpanda topics.

**Files created:**
- `scripts/sql/03_clickhouse_schema.sql`

**ClickHouse design:**
- `MergeTree` with `PARTITION BY toYYYYMM(ts)` and `ORDER BY (uii, timeframe, ts)`
- 3 MVs using `AggregatingMergeTree` + `avgState(close)` — these are row-level accumulators in Sprint 1; rolling N-period SMA computation moved to Sprint 2 via Faust stream processor

**Redpanda topics created via rpk:**
```bash
docker exec -it finsa_redpanda rpk topic create market-data alpha-signals proposed-trades sized-trades closed-trades --partitions 3 --replicas 1
```

**Applied via:**
```bash
docker exec -i finsa_clickhouse clickhouse-client --multiquery < scripts/sql/03_clickhouse_schema.sql
```

**Note:** Schema apply ran slowly under 3% CPU (120s timeout hit). Tables persisted on `clickhouse_data` named volume and survived container recreation.

---

#### Task 1.4 — Python Harvester

**Goal:** yfinance → ClickHouse `technical_candles` + Redpanda `market-data`.

**File created:** `scripts/harvester.py`

**Problems encountered and fixed:**

1. **yfinance 1.x MultiIndex columns**
   - Error: `float() argument must be a string or a real number, not 'Series'`
   - Root cause: yfinance 1.8.0 returns `MultiIndex` columns by default for `download()`
   - Fix: `yf.download(ticker, ..., multi_level_index=False)`

2. **Missing Python dependencies**
   - yfinance 1.8 needs: pandas, pytz, bs4, peewee, websockets, protobuf, tzlocal
   - Installed: `pip install pandas pytz beautifulsoup4 peewee websockets protobuf tzlocal`
   - lxml failed on Python 3.14 (no libxml2 headers for Windows); yfinance falls back gracefully

3. **ClickHouse auth failure from host (Code 516)**
   - Error: `DB::Exception: default: Authentication failed`
   - Root cause: ClickHouse image restricts default user to `127.0.0.1`/`::1`; Docker bridge IPs rejected
   - Fix A: Created `clickhouse/users.d/allow_default_network.xml` with `<ip>::/0</ip>`
   - Fix B: Added bind mount `./clickhouse/users.d:/etc/clickhouse-server/users.d:ro` to docker-compose.yml
   - Fix C: Recreated container: `docker compose up -d clickhouse`
   - Fix D: Added `user='default', password=''` explicitly to `CHClient()` constructor

**End-to-end verification:**
```
7 AAPL candles → ClickHouse technical_candles ✓
7 AAPL candles → Redpanda market-data topic ✓ (confirmed via rpk topic consume)
```

---

#### Documentation Phase

**Goal:** Create HANDOFF.md, Architecture.md, design.md, prd.md, UI.md, testcases-result.md, sessionwork.md.

**Files created:**
- `HANDOFF.md` — operational handoff doc with run commands, known issues, file tree
- `Architecture.md` — system architecture, data flows, port map, UII spec, tech choices
- `design.md` — design decisions, storage design rationale, auth fix explanation
- `prd.md` — functional + non-functional requirements, sprint roadmap
- `UI.md` — CLI interface (Sprint 1), planned Streamlit dashboard (Sprint 3)
- `testcases-result.md` — 23 test cases, all passed
- `sessionwork.md` — this file

---

### Decisions Made This Session

| Decision | Rationale |
|----------|-----------|
| Compose spec format (no `version:` key) | Required for `deploy.resources.limits` on Docker Desktop |
| ClickHouse host port 19000 (not 9000) | Zscaler VPN occupies host 9000 |
| `users.d` override for ClickHouse auth | Standard image restricts default user to localhost; Docker bridge connections fail without override |
| `multi_level_index=False` in yf.download | yfinance 1.x breaking change; flattens MultiIndex columns |
| AggregatingMergeTree MVs (row-level in Sprint 1) | Placeholder for ingest-time computation pattern; true rolling window computation deferred to Faust in Sprint 2 |
| Polars over Pandas for backtesting | 10–50× faster on column operations; lazy execution graph |
| Faust over Flink for stream processing | Simpler local deployment; Python-native Kafka consumer |
| JSON (not MessagePack) for Kafka messages | Debuggable via `rpk topic consume`; performance not yet a concern |

---

### Open Items Going into Sprint 2 (carried to Sprint 3)

1. Harvester idempotency — duplicate rows on re-run; needs `ReplacingMergeTree` or dedup query
2. Materialized Views — need Faust rolling window for true N-period SMA/BBands
3. `fundamental_reports` population — table created but not yet populated from yfinance
4. FO instrument data — schema supports it but yfinance has limited options chain history
5. lxml build on Python 3.14 — no functional impact today; watch for yfinance updates

---

## Session 2 — Sprint 2: Alpha Factory (2026-11-30)

### Objectives
- Task 2.1: Feast local feature store (file-based offline + Redis online)
- Task 2.2: Polars vectorized backtester — SMA50x200 crossover
- Task 2.3: Performance analytics — Sharpe, Sortino, MaxDD, Calmar
- Task 2.4: Alpha signal publisher → ClickHouse alpha_signals + Redpanda alpha-signals
- Update all 6 MD files with Sprint 2 work

---

### Work Log

#### Task 2.1 — Feast Feature Store

**Files created:**
- `feast_repo/feature_store.yaml` — file-based offline store + Redis online store
- `feast_repo/features.py` — entity `instrument` (join_key: uii), FeatureViews: `sma_cross_features`, `bbands_features`
- `scripts/feature_pipeline.py` — ClickHouse → Polars computation → Parquet snapshots
- `scripts/sql/04_strategy_schema.sql` — PostgreSQL `platform.strategy_performance` table

**Key design decisions:**
- Offline store: Parquet files in `data/features/` (not `ClickHouseOfflineStore`) — `feast-clickhouse` plugin has no Python 3.14/Windows wheels
- Online store: Redis at localhost:6379 for sub-millisecond inference reads
- Polars 2.x breaking change: `min_periods` → `min_samples`; applied in both feature_pipeline.py and backtester.py

**Verified:** 507 rows fetched for EQ.US.AAPL 2y; two Parquet files written to `data/features/`

---

#### Task 2.2 — Polars Vectorized Backtester

**File created:** `scripts/backtester.py`

**Strategy:** SMA50x200 crossover — position = +1 when sma50 > sma200, -1 when sma50 < sma200, forward-filled through NaN gaps. First 200 rows dropped (sma200 not yet warm).

**Problems encountered and fixed:**

1. **UnicodeEncodeError on Windows**
   - Error: `'charmap' codec can't encode character '─' in position 0`
   - Root cause: Box-drawing char `─` (U+2500) not in Windows cp1252 code page
   - Fix: `sep = "-" * len(header)` — plain ASCII dash

2. **PostgreSQL auth failure**
   - Error: `FATAL: password authentication failed for user "finsa"`
   - Root cause: docker-compose POSTGRES_PASSWORD env var is `finsa123` (default), not `finsa`
   - Fix: `PG_DSN = "... password=finsa123"`

3. **Wrong container name**
   - Error: `No such container: newfinsas-postgres-1`
   - Root cause: docker-compose.yml sets `container_name: finsa_postgres` explicitly
   - Fix: Use `finsa_postgres`, not auto-generated names

---

#### Task 2.3 — Performance Analytics

**Metrics implemented and verified on EQ.US.AAPL (507 rows, 2y daily, SMA50x200):**

| Metric | Value | Formula |
|--------|-------|---------|
| Sharpe | 1.32 | `(excess_mean / excess_std) * sqrt(252)` |
| Sortino | 1.87 | `(excess_mean / downside_std) * sqrt(252)` |
| MaxDD | -13.80% | min of `(cum_prod - running_max) / running_max` |
| Calmar | 3.24 | `annualized_return / abs(MaxDD)` |
| WinRate | 52.12% | `days with positive strategy_return / total days` |

**Persist:** `ON CONFLICT (strategy, uii, period_start, period_end) DO UPDATE` — idempotent upserts.

---

#### Task 2.4 — Alpha Signal Publisher

**ClickHouse:** INSERT into `default.alpha_signals` (uii, ts, strategy, signal, confidence, metadata).  
**Redpanda:** `producer.send("alpha-signals", value=payload, key=row["uii"].encode())` — UII as Kafka key for per-instrument ordering.  
**Confidence:** `|sma50 - sma200| / |sma200|` — relative distance between MAs, capped at 1.0.

**Verified:** EQ.US.AAPL signal published → ClickHouse row with signal=1, confidence=0.1225; Redpanda alpha-signals topic confirms "Published 1 alpha signals".

---

### Decisions Made This Session

| Decision | Rationale |
|----------|-----------|
| Feast file-based offline store | feast-clickhouse plugin incompatible with Python 3.14/Windows; Parquet snapshots are equivalent for local dev |
| Polars `min_samples` (not `min_periods`) | Polars 2.x renamed the parameter; `min_periods` raises TypeError |
| ASCII separator in print_table | Windows cp1252 terminal crashes on U+2500 box-drawing chars |
| `ON CONFLICT DO UPDATE` for strategy_performance | Backtester re-runs must be idempotent; upsert on UNIQUE(strategy, uii, period_start, period_end) |
| UII as Kafka message key for alpha-signals | Guarantees per-instrument ordering; consumer always sees signals in ts order |
| PG password `finsa123` | docker-compose.yml POSTGRES_PASSWORD default is `finsa123`, verified in env var |
| Container name `finsa_postgres` | Explicit `container_name:` in docker-compose.yml overrides auto-generated names |

---

### Open Items Going into Sprint 3

1. Harvest additional instruments with 2y data: MSFT, TSLA, BTC, ETH, SBIN, RELIANCE, INFY
2. Run `feast apply` in `feast_repo/` then `feast materialize_incremental` for Redis online store
3. SMA rolling window via Faust — ClickHouse MVs are row-level accumulators only
4. `fundamental_reports` population from yfinance
5. RSI feature view (M2-02 deferred from Sprint 2)
6. Harvester idempotency — `ReplacingMergeTree` or dedup query on re-run

---

## Session 3 — Sprint 3: Execution & Risk Core (2026-11-30)

### Objectives
- Task 3.1: Pre-trade risk gate with gRPC + HTTP fallback
- Task 3.2: Strategy engine with regime-gated strategy registry
- Task 3.3: Position sizer with Volatility Targeting, Fractional Kelly, Risk Parity
- Task 3.4: Execution simulator with slippage/commission and PostgreSQL persistence
- Task 3.5: PostgreSQL execution schema (4 new tables)

---

### Work Log

#### Task 3.1 — Pre-trade Risk Gate

**Files created:**
- `scripts/proto/risk_gate.proto` — gRPC service definition with `CheckOrder` and `GetLimits` RPCs
- `scripts/risk_gate.py` — risk gate implementation + gRPC server + HTTP fallback + self-test

**Risk gate check order (all 4 must pass):**

| Check | Type | Action on Fail |
|-------|------|---------------|
| 1. Concentration check | raw notional vs PORTFOLIO_NAV | Hard reject if > 25% |
| 2. Max single-order notional | order notional vs max_order_notional | Reduce qty; never reject |
| 3. Daily loss limit | cumulative daily PnL vs daily_loss_limit | Hard reject |
| 4. Max position notional per instrument | position notional vs max_position_notional | Reduce qty; hard reject if zero headroom |

**Self-test result:** All pass

---

#### Task 3.2 — Strategy Engine

**File created:** `scripts/strategy_engine.py`

**Design:** Kafka consumer for `alpha-signals` and `market-regimes` topics. Strategy Registry (in-memory dict) gates each strategy on market regime before publishing to `proposed-trades`.

| Strategy | Status | Suitable Regimes |
|----------|--------|-----------------|
| SMA50x200 | ACTIVE | Bull-Quiet, Bull-Volatile, UNKNOWN |
| BBands-MeanRevert | INACTIVE | Bear-Quiet, Bear-Volatile |

**Self-test result:** All pass

---

#### Task 3.3 — Position Sizer

**File created:** `scripts/position_sizer.py`

**Kafka consumer:** `proposed-trades` topic → publishes to `sized-trades`

**Sizing hierarchy (most conservative wins):**

| Method | Formula |
|--------|---------|
| Volatility Targeting | `notional = (TARGET_RISK_PCT * NAV) / (ann_vol / sqrt(252))` |
| Fractional Kelly ceiling | `0.5 * max(f*, 0) * NAV`; `b = 1 + sharpe / sqrt(252)` |
| Risk Parity cap | single-asset notional <= 20% of NAV |

**Key parameters:** TARGET_RISK_PCT=1%, KELLY_FRACTION=0.5, MAX_SINGLE_WEIGHT=20%, ANNUALISED_VOL_WINDOW=20 days

**Self-test result:** All pass

---

#### Task 3.4 — Execution Simulator

**File created:** `scripts/execution_sim.py`

**Kafka consumer:** `sized-trades` → publishes to `closed-trades`; persists to PostgreSQL `platform.trades` and `platform.daily_pnl`

**P&L formulas:**

| Formula | Expression |
|---------|-----------|
| fill_price | `market_price * (1 + signal * SLIPPAGE_BPS / 10000)` |
| commission | `max(notional * COMMISSION_BPS / 10000, MIN_COMMISSION)` |
| pnl_gross | `direction * qty * (exit_price - entry_price)` |
| pnl_net | `pnl_gross - total_commission - slippage_cost` |

**Risk gate integration:** In-process import of `risk_gate.py` for zero-latency checks; falls back to HTTP call if import fails.

**Self-test result:** All pass

---

#### Task 3.5 — Execution Schema

**File created:** `scripts/sql/05_execution_schema.sql`

**Applied via:**
```bash
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/05_execution_schema.sql
```

**Tables created:**

| Table | Purpose |
|-------|---------|
| `platform.trades` | Completed trade records with entry/exit prices, PnL gross/net, commission |
| `platform.proposed_trades` | Orders from strategy engine before sizing and risk checks |
| `platform.risk_gate_log` | Audit log of every risk gate decision (pass/reject/reduce) |
| `platform.daily_pnl` | Aggregated daily P&L by instrument for daily loss limit tracking |

---

### Self-Test Summary

| Script | Tests | Result |
|--------|-------|--------|
| `risk_gate.py` | Concentration hard reject, max order reduce, daily loss reject, max position reduce | All pass |
| `strategy_engine.py` | Regime gating, inactive strategy suppression, signal passthrough | All pass |
| `position_sizer.py` | Vol targeting sizing, Kelly ceiling, risk parity cap, most-conservative selection | All pass |
| `execution_sim.py` | Fill price calculation, commission floor, PnL formulas, risk gate integration | All pass |

---

### Decisions Made This Sprint

| Decision | Rationale |
|----------|-----------|
| gRPC fallback to HTTP | Avoids hard dependency on `grpcio` during dev; HTTP fallback allows testing the full pipeline without grpcio installed |
| In-process risk gate import in execution_sim | Zero-latency check without network round-trip; HTTP fallback preserves correctness if import is unavailable |
| Concentration check on raw notional before order reduction | Catches absurdly large orders before they get downsized and slip through the concentration limit |
| Fixed PORTFOLIO_NAV (1M) as concentration denominator | Running total_notional is not meaningful as portfolio value; a fixed NAV gives stable, predictable concentration limits |
| `global GRPC_PORT` declaration before first use in function | Python raises SyntaxError if a name is used before its `global` declaration inside a function; declaration must precede all uses |

---

### Open Items Going into Sprint 4

1. HMM-based Market Regime Service — publishes to `market-regimes` topic; strategy engine currently treats absent regime as UNKNOWN
2. Brinson-Fachler attribution post-trade analysis — decompose PnL into allocation, selection, and interaction effects
3. PPO RL Meta-Agent — reinforcement learning agent for strategy weight adaptation based on backtest outcomes
4. Redis-backed Strategy Registry — replace in-memory dict; enables hot-reload of strategy parameters without restart
5. Live portfolio NAV from portfolio service — replace hardcoded $1M with real-time portfolio valuation
6. FIX protocol adapter — replace simulated execution with live order routing
7. Strategy scanner for BBands-MeanRevert implementation — currently INACTIVE placeholder

---

## Session 4 — Sprint 4: Research & RL Module

**Date:** 2026-11-30  
**Objective:** Deliver Module 4 — Research & Adaptation: HMM regime classifier, Brinson-Fachler attribution, PPO RL meta-agent, Redis-backed strategy registry, and Sprint 4 SQL schema.

---

### Task 4.1 — HMM Market Regime Classifier

**File created:** `scripts/regime_classifier.py`

**Design:** 4-state Gaussian HMM via `hmmlearn`. States mapped to regime labels by sorting on (mean_return, mean_vol): low-return/low-vol = Bear-Quiet, low-return/high-vol = Bear-Volatile, high-return/low-vol = Bull-Quiet, high-return/high-vol = Bull-Volatile.

**Fallback classifier:** When `hmmlearn` is not installed, uses a 2×2 threshold rule — return > 0 selects Bull/Bear, vol > median_vol selects Volatile/Quiet. Confidence = 1.0 (deterministic).

**ClickHouse query:** `SELECT close FROM default.technical_candles WHERE uii='{uii}' AND timeframe='1d' ORDER BY ts DESC LIMIT 61` — 61 rows to compute 60 log returns.

**Key constants:**

| Constant | Value |
|----------|-------|
| `KAFKA_BOOTSTRAP` | `localhost:19092` |
| `CH_HOST` / `CH_PORT` | `localhost` / `19000` |
| `PG_DSN` | `host=localhost port=5432 dbname=platform user=finsa password=finsa123` |
| `REGIME_INTERVAL_S` | `60` |
| `HMM_LOOKBACK` | `60` |
| `HMM_STATES` | `4` |

**Published to:** Kafka topic `market-regimes`; PostgreSQL `platform.regime_current` (upsert) and `platform.regime_log` (append).

**Self-test result:** 4/4 PASS

---

### Task 4.2 — Brinson-Fachler Post-Trade Attribution

**File created:** `scripts/brinson_attribution.py`

**Design:** Reads `platform.trades` (closed trades only). Builds equal-weight benchmark (1/N assets). Decomposes total PnL into allocation, selection, and interaction effects per strategy, per regime, and per asset.

**Brinson-Fachler formulas:**

| Effect | Formula |
|--------|---------|
| Allocation | `(w_p - w_b) * (R_bi - R_b)` |
| Selection | `w_b * (R_pi - R_bi)` |
| Interaction | `(w_p - w_b) * (R_pi - R_bi)` |

**Single-portfolio note:** With no external benchmark, `R_bi = R_pi` per asset. Allocation effect becomes `(w_pi - w_bi) * (R_pi - R_b)` where `R_b` is the equal-weighted mean return across all assets — mathematically correct for a single-portfolio case.

**Output persisted to:** `platform.attribution` as JSONB (strategy/regime/asset breakdowns + totals).

**Self-test result:** 4/4 PASS

---

### Task 4.3 — PPO RL Meta-Agent

**File created:** `scripts/rl_meta_agent.py`

**Design:** Observation space `Box(8,)` — 4-dim regime one-hot + SMA Sharpe + BBands Sharpe + portfolio_drawdown + padding. Action space `Box(2,)` softmax-normalized strategy weights.

**Primary backend:** Stable-Baselines3 PPO with Gymnasium environment (`StrategyEnv`). Checkpoint saved to `data/rl_checkpoints/ppo_meta_agent.zip`.

**Fallback backend:** Manual REINFORCE (`_ManualPolicy`) — 2×8 theta matrix, `softmax(theta @ obs)` policy, Adam-like weight update. Used when `stable_baselines3` or `gymnasium` not installed.

**RL reward:** `sum(pnl_net)` over last 5 closed trades; `-0.1` penalty if `max_drawdown > 5%`.

**Redis output:** Writes `{strategy: weight}` JSON to Redis key `strategy_weights` after each inference call.

**Unicode fix:** Windows cp1252 codec cannot encode `->` (U+2192), `--` (U+2014), `...` (U+2026). All non-ASCII chars in print/log statements replaced with ASCII equivalents (`->`, `--`, `...`). Scripts now run without `-X utf8` flag on Windows.

**Self-test result:** 4/4 PASS (after Unicode fix)

---

### Task 4.4 — Redis-Backed Strategy Registry (strategy_engine.py upgrade)

**File upgraded:** `scripts/strategy_engine.py` (Sprint 3 → Sprint 4)

**Changes:**
- Added `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB`, `REDIS_KEY_REGISTRY`, `REDIS_KEY_WEIGHTS` constants
- `_get_redis()` — tries ping; returns `None` on any failure (script works identically without Redis)
- `_load_registry_from_redis(r)` — merges Redis state into in-memory dict (Redis wins on conflict)
- `_save_registry_to_redis(r)` — snapshots in-memory dict to Redis after regime changes
- `_load_weights_from_redis(r)` — reads `strategy_weights` key; returns `{}` on failure
- `build_proposed_trade()` — applies RL-assigned weight from `rl_weights` arg; falls back to registry weight, then 1.0
- Run loop refreshes RL weights from Redis every 30 seconds

**New Test 6:** `build_proposed_trade(alpha, rl_weights={"SMA50x200": 0.42})` → `weight == 0.42`

**Self-test result:** 6/6 PASS (5 Sprint 3 tests + 1 new Sprint 4 test)

---

### Task 4.5 — Sprint 4 SQL Schema

**File created:** `scripts/sql/06_research_schema.sql`

**Applied via:**
```bash
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/06_research_schema.sql
```

**Tables created:**

| Table | Purpose |
|-------|---------|
| `platform.regime_log` | Append-only log of every regime classification event |
| `platform.regime_current` | Latest regime per instrument (upsert by `uii`) |
| `platform.attribution` | Brinson-Fachler results as JSONB per analysis run |
| `platform.rl_actions` | RL agent observations, actions, and rewards per episode |
| `platform.strategy_registry` | Persistent strategy config (synced from/to Redis) |

**Seeds:** `strategy_registry` seeded with `SMA50x200` (ACTIVE, weight 0.7) and `BBands-MeanRevert` (INACTIVE, weight 0.3) via `ON CONFLICT DO NOTHING`.

---

### Self-Test Summary

| Script | Tests | Result |
|--------|-------|--------|
| `regime_classifier.py` | Fallback classify Bull-Quiet, Bear-Volatile, confidence=1.0, fetch_prices mock | 4/4 PASS |
| `brinson_attribution.py` | Equal-weight benchmark, allocation effect, selection effect, interaction effect | 4/4 PASS |
| `rl_meta_agent.py` | Manual policy predict, softmax normalization, reward sign, Redis write mock | 4/4 PASS |
| `strategy_engine.py` (Sprint 4) | 5 Sprint 3 tests + RL weight injection via rl_weights arg | 6/6 PASS |

---

### Decisions Made This Sprint

| Decision | Rationale |
|----------|-----------|
| HMM with 2×2 threshold fallback | `hmmlearn` has no guaranteed Windows wheel; threshold classifier gives identical interface and confidence=1.0 signal for deterministic operation without the dependency |
| Redis primary, in-memory seed/fallback | In-memory dict is always present so the script works without Redis; Redis is authoritative when available, merging on startup and saving on every regime change |
| Manual REINFORCE fallback for RL | `stable_baselines3` and `gymnasium` are optional; the manual policy provides the same interface (`predict`, `update`) so callers are unaffected by which backend is active |
| Brinson-Fachler single-portfolio mode | No external benchmark available; equal-weight (1/N) portfolio is the benchmark; `R_bi = R_pi` so allocation = `(w_p - w_b) * (R_pi - R_b)` — standard single-portfolio BF variant |
| ASCII-only print/log on Windows | Python default encoding is cp1252 on Windows; `->` (U+2192), `--` (U+2014), `...` (U+2026) raise `UnicodeEncodeError`; replaced globally rather than patching stdout encoding, to avoid side effects on file output |
| RL weights refreshed every 30s in run loop | RL inference runs asynchronously; a 30s polling interval avoids Redis round-trips on every trade while keeping weights reasonably fresh |

---

### Open Items Going into Sprint 5

1. Live portfolio NAV — replace hardcoded $1M in `position_sizer.py` with real-time portfolio valuation from `platform.trades`
2. FIX protocol adapter — replace simulated fills in `execution_sim.py` with live order routing (Interactive Brokers / Zerodha Kite)
3. BBands-MeanRevert strategy implementation — currently INACTIVE placeholder; needs signal logic and backtester run
4. Streamlit operational dashboard — `UI.md` §4-5 panels (Pipeline Status, Candle Chart, Signal Monitor, Regime Map, Attribution Waterfall, RL Agent Trace)
5. hmmlearn warm-start — persist fitted HMM parameters to PostgreSQL; reload on restart to avoid cold-start refit on every run
6. RL episode management — `StrategyEnv` currently runs in mock mode until real `closed-trades` data is available; wire to live PostgreSQL `platform.trades` reads

---

## Session 2 — Sprint 5 UI Dashboard (2026-12-01)

### Objectives
- Build complete operational control panel using Next.js 15 App Router
- Wire all 4 modules (14 sub-pages) to their respective components
- Expose all backend data via FastAPI bridge on port 8001
- Update all 6 development MD files to reflect current implementation state

---

### Work Log

#### T-00 — Project setup & dependency audit

**Goal:** Verify Next.js app bootstrapped; install missing packages.

**Key decisions:**
- Next.js 15.5.29 on Node.js 24.22.2 — App Router used throughout
- TanStack React Query v5 (not v4; breaking API change — `useQuery` options object format differs)
- Zustand v5 with `persist` middleware for `selectedUii` + `currentModule`
- lightweight-charts v5 — breaking change: series added via `chart.addSeries(SeriesClass, opts)` not `chart.addCandlestickSeries()`
- AG Grid Community v32 — requires `ModuleRegistry.registerModules([AllCommunityModule])` before first render
- Recharts v2 — peer-dep conflict with React 19; resolved with `npm install --legacy-peer-deps`

**npm install:** Ran `npm install --legacy-peer-deps` in background (120s timeout hit; completed with exit code 0 via background task notification).

---

#### T-01 / T-02 — Layout shell (IconRail + MainViewport + ClientShell)

**Goal:** 48px icon rail with module flyout nav; Alt+1-4 keyboard shortcuts.

**Files built/modified:**
- `ui/components/layout/IconRail.tsx` — `export const MODULE_DEFS` (4 modules × sub-modules); hover-open flyout nav; active module highlight
- `ui/components/layout/MainViewport.tsx` — flex container for page content
- `ui/components/ClientShell.tsx` — `KeyboardShortcuts` sub-component (registers `keydown` listener; uses `MODULE_DEFS` from IconRail; `router.push(/${mod}/${sub})` on Alt+1-4)
- `ui/components/Providers.tsx` — TanStack Query `QueryClient` + `QueryClientProvider` wrapper

**Key design:** `KeyboardShortcuts` is a component (not a hook) because `useRouter` requires being inside the Next.js router context provided by `Providers`.

---

#### T-03 — lib/api.ts & lib/store.ts

**Goal:** Centralize all fetch functions; Zustand client state.

**Verified lib/api.ts complete** — all fetch functions present (fetchCandles, fetchIndicators, fetchRegime, fetchBacktestResults, fetchPositions, fetchAttribution, fetchRlActions, fetchRlWeights, fetchKafkaLag, fetchHealth, fetchStrategyRegistry, patchStrategyState). `BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001"`. No changes needed.

**lib/store.ts:** Zustand store with `selectedUii`, `currentModule`, `currentSubModule`, `setModule()`, `setSelectedUii()`. Persisted to `localStorage` key `finsa-ui-store`.

---

#### T-04 — FastAPI bridge: /rl/weights endpoint

**Goal:** Expose RL policy weights from Redis to the UI.

**Gap found:** `scripts/api_server.py` had `/rl/actions` but was missing `/rl/weights`. Added:
```python
@app.get("/rl/weights")
def rl_weights():
    r = _redis()
    if not r: return {}
    weights_json = r.get("rl_weights")
    if not weights_json: return {}
    return json.loads(weights_json)
```
All other endpoints (`/health`, `/positions`, `/regime/current`, `/backtest/results`, `/alpha/signals`, `/risk/gatelog`, `/risk/daily`, `/attribution/latest`, `/kafka/lag`, `/strategy/registry`, `/rl/actions`, WebSocket `/ws/candles/{uii}`) already existed.

---

#### T-05 through T-18 — Module pages (14 sub-pages wired)

**Goal:** Wire all page stubs to their components.

| Page | Components wired |
|------|-----------------|
| /module1/chart | AssetRail + CandleChart (uii from store) + MacroCards |
| /module1/indicators | AssetRail + TechTable (uii from store) |
| /module1/macro | MacroCards compact=true |
| /module2/strategies | StrategyCatalog |
| /module2/backtest | BacktestKPI |
| /module2/signals | AlphaSignals |
| /module2/sandbox | AlphaSandbox |
| /module3/positions | RegimeTelemetry + PositionsTable + RiskGate (3-col layout) |
| /module3/risk | RiskGate (no props — component signature has no props) |
| /module3/attribution | Attribution |
| /module3/rl | RLTrace |
| /module4/health | InfraHealth |
| /module4/kafka | InfraHealth (same component) |
| /module4/registry | StrategyRegistry |

**Bug fixed:** Initial `/module3/risk/page.tsx` passed `fullWidth` prop to `RiskGate`. Component signature is `function RiskGate()` with no props. Fixed immediately.

---

#### MD file updates (this session)

| File | Change |
|------|--------|
| Architecture.md | Appended Module 10 (UI Bridge) — API endpoint table, UI directory tree, design tokens, keyboard shortcuts |
| UI.md | Full rewrite to v0.5 — all 4 modules documented with layout, components, polling intervals |
| design.md | Appended Sprint 5 section — Next.js App Router rationale, state management split, v5 API changes, AG Grid setup, keyboard shortcuts design |
| prd.md | Updated to v0.4; Sprint 5 added to roadmap; M5-01 through M5-10 requirements table; Sprint 5 deliverables |
| HANDOFF.md | Updated to Sprint 5 complete; Sprint 5 file tree + ports + how-to-start instructions; Sprint 6 backlog |
| sessionwork.md | Added this Session 2 entry |

---

### Outstanding Issues

| Issue | Status |
|-------|--------|
| ClickHouse zombie at 3% CPU | Candle/indicator data empty; `/health` returns `clickhouse: 'error: timed out'`; docker restart resolves |
| `/alpha/run` not implemented | FastAPI returns 501; UI handles gracefully |
| RL in mock mode | `StrategyEnv` uses synthetic data until `platform.trades` has real closed-trade rows |

---

## Session 3 — Sprint 5 Fixes + Sprint 6 Planning (2026-12-01)

### Objectives
- Fix AG Grid `ModuleRegistry` crash across all 5 component files
- Fix CandleChart duplicate-timestamp assertion error
- Resolve empty chart data for all assets/timeframes
- Plan and document Sprint 6: Data Collection Management

---

### Work Log

#### Fix 1 — AG Grid "mixing modules" error (all 5 files)

**Root cause:** `ModuleRegistry.registerModules([AllCommunityModule])` at module level during Next.js SSR build pass causes `TypeError: Cannot read properties of undefined (reading 'version')`. Adding a `typeof window !== "undefined"` guard still triggers "mixing modules and packages" because the bundled `ag-grid-react` package auto-registers all community modules; calling `registerModules` again causes the conflict.

**Fix (applied to 5 files):** Remove `AllCommunityModule`, `ModuleRegistry` imports and all registration calls entirely. Use only `import type { ColDef }` from `ag-grid-community`.

Files fixed: `TechTable.tsx`, `StrategyCatalog.tsx`, `PositionsTable.tsx`, `InfraHealth.tsx`, `StrategyRegistry.tsx`

---

#### Fix 2 — CandleChart duplicate timestamp assertion

**Error:** `Assertion failed: data must be asc ordered by time, index=244, time=1794960000, prev time=1794960000`

**Root cause:** ClickHouse returned rows with identical timestamps for the same UII/timeframe (duplicate inserts from repeated harvester runs).

**Fix** (`ui/components/module1/CandleChart.tsx` line 112):
```typescript
const sorted = [...data]
  .sort((a, b) => a.time - b.time)
  .filter((c, i, arr) => i === 0 || c.time !== arr[i - 1].time);
```

---

#### Fix 3 — Empty charts for all assets/timeframes

**Root cause 1:** ClickHouse CPU cap was 3% → container became unresponsive to queries.
**Fix:** Raised `cpus: "0.03"` → `cpus: "0.25"` in `docker-compose.yml`.

**Root cause 2:** Only EQ.US.AAPL 1d data was seeded (507 rows). No 1h, 15m, or non-AAPL data.
**Fix:** Ran harvester for all 8 symbols × 3 timeframes:
- 1d: 2yr history → 4,444 total rows
- 1h: 60-day history
- 15m: 7-day history

---

#### Sprint 6 Planning — Data Collection Management

**Research findings (data sources evaluated):**

| Source | Asset Classes | Auth | Cost | Verdict |
|--------|--------------|------|------|---------|
| yfinance | EQ/CR | None | Free | Phase 1 — wrap into scheduler |
| NSEPy | FO.IN | None | Free | Phase 1 — India F&O coverage |
| Twelve Data | Global EQ/CR | API key | 800 credits/day free | Phase 2 |
| Alpha Vantage | US only | API key | 25 req/day free | Rejected — too limited |
| Polygon.io | US + options | API key | 5 req/min free | Phase 2 (US-only) |
| EODHD | Global | API key | $19/month | Phase 2 (most complete) |

**Architecture decisions:**
- APScheduler over OS cron (Python-native, in-process, tracks job results)
- 3 schedules: EOD daily cron, 1h interval (market hours), 15m interval (market hours)
- PostgreSQL as source registry (live config changes without restart)
- `platform.collection_stats` upsert-based summary (not computed live from job log)

**MD files updated:** prd.md, design.md, Architecture.md, HANDOFF.md, UI.md, sessionwork.md

**Sprint 6 work remaining:**
1. `scripts/sql/07_data_collection_schema.sql` — 3 tables
2. `scripts/api_server.py` — 6 new endpoints
3. `scripts/data_collector.py` — APScheduler loop
4. `ui/components/module1/DataRetrieval.tsx` — 3-panel dashboard
5. `ui/app/module1/data/page.tsx` — route page
