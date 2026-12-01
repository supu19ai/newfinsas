# Technical Design Document — Autonomous Trading & Investing Platform

**Version:** 0.5 (Sprint 6 planned)  
**Last updated:** 2026-12-01

---

## 1. Design Principles

1. **UII first** — every table, topic, and log line is keyed by Universal Instrument Identifier. No vendor symbols in business logic.
2. **Ingest-time computation** — ClickHouse Materialized Views run aggregations on write, not on read. Query latency is constant regardless of history depth.
3. **Async everywhere, sync only at risk gates** — module-to-module communication is Kafka (Redpanda). The only synchronous path is the pre-trade risk gRPC call in Sprint 3, where blocking is deliberate.
4. **Resource caps are non-negotiable** — 3% CPU per container, hard memory limits. Local dev must not starve the host OS.
5. **Idiomatic Python** — no frameworks heavier than what the task requires. Faust for streams, Polars for DataFrames, plain `clickhouse-driver` for ClickHouse.

---

## 2. Universal Instrument Identifier (UII)

### Format
```
{AssetClass}.{Country}.{Symbol}
```

### Rules
- Asset class: `EQ` (equity), `CR` (crypto), `FO` (futures/options), `FI` (fixed income), `FX` (forex)
- Country: ISO 3166-1 alpha-2, or `XX` for globally-listed assets (crypto, forex)
- Symbol: uppercase, exchange-native (e.g. `SBIN` for NSE, `AAPL` for NASDAQ)
- Options/futures append contract details: `FO.IN.NIFTY26NOV26000CE`

### Why not ticker?
Tickers are exchange-local and change. `SBIN` on NSE is `SBIN.NS` in yfinance but `SBIN` in Bloomberg and `INE062A01020` in ISIN. UII provides a stable internal key; the `metadata` table holds vendor-specific symbol mappings.

### Vendor mapping pattern
```sql
-- Lookup yfinance ticker for a UII
SELECT value FROM platform.metadata WHERE uii = $1 AND key = 'yfinance_ticker';
```

---

## 3. Data Storage Design

### 3.1 PostgreSQL — Operational Store

Used for low-velocity, high-integrity data:
- **asset_registry**: master list; constraints enforce UII uniqueness
- **fundamental_reports**: `UNIQUE(uii, report_date, period_type)` prevents duplicate inserts
- **metadata**: `PRIMARY KEY(uii, key)` — acts as a typed key-value store; `ON CONFLICT DO UPDATE` for upserts

Schema is in `platform` namespace to allow future multi-tenant isolation.

### 3.2 ClickHouse — Analytical Store

#### Table design
```sql
-- technical_candles
ENGINE = MergeTree()
PARTITION BY toYYYYMM(ts)      -- monthly partitions; prune old data cheaply
ORDER BY (uii, timeframe, ts)   -- primary key; queries filter by uii + timeframe first
```

Partition by month means:
- Old data is pruned by dropping a partition (not by row-level DELETE)
- New data lands in the current month's part
- Cross-month range queries still work via part-level filtering

#### Materialized View design
```sql
-- mv_sma50 — per-row accumulator
ENGINE = AggregatingMergeTree()
ORDER BY (uii, timeframe, ts)
AS SELECT uii, timeframe, ts, avgState(close) AS sma50_state
FROM technical_candles GROUP BY uii, timeframe, ts;
```

**Current limitation**: Each MV row aggregates over rows with the same `(uii, timeframe, ts)`. For daily candles, that's one row per timestamp — `avgState` of a single value is the value itself. This is effectively a copy of the close price, not a rolling average.

**Sprint 2 fix**: Rolling N-period SMA via Faust stream processor:
```python
# Faust agent keeps a deque of the last N closes per instrument
@app.agent(market_data_topic)
async def compute_sma(stream):
    async for event in stream:
        window[event.uii].append(event.close)
        sma = mean(window[event.uii][-50:])
        await alpha_signals_topic.send(value=AlphaSignal(uii=event.uii, sma50=sma))
```

### 3.3 Redpanda — Message Bus

Topics use `uii` as the Kafka message key. This ensures:
- All messages for a given instrument land on the same partition
- Consumers see per-instrument ordering guarantees
- Compacted topics (future) keep only the latest state per instrument

Topic configuration (3 partitions, 1 replica for local dev):
- 3 partitions allows parallelism across 3 consumer instances
- 1 replica is acceptable for dev; production would use 3

---

## 4. Harvester Design (`scripts/harvester.py`)

### Responsibilities
1. Resolve UII → vendor ticker via `UII_TO_TICKER` table (hardcoded for Sprint 1; Sprint 2 reads from PostgreSQL)
2. Fetch OHLCV via yfinance
3. Normalize timestamps to UTC
4. Write to ClickHouse (upsert is not supported by MergeTree; deduplication guard is a Sprint 2 task)
5. Write to Redpanda with UII as the message key

### yfinance 1.x compatibility
yfinance 1.8+ changed `download()` to return MultiIndex columns by default:
```python
# Before (yfinance 0.x behavior):
df.columns  # ['Open', 'High', 'Low', 'Close', 'Volume']

# After (yfinance 1.x default):
df.columns  # MultiIndex [('Open', 'AAPL'), ('High', 'AAPL'), ...]

# Fix:
yf.download(ticker, ..., multi_level_index=False)
# Restores flat column names
```

### ClickHouse connection
```python
CHClient(host="localhost", port=19000, user="default", password="")
```
- Port 19000: Zscaler occupies host port 9000
- `password=""`: must pass empty string explicitly; omitting `password` parameter causes auth failure with some driver versions

### Kafka serialization
JSON with ISO-8601 timestamps. MessagePack is faster but JSON is debuggable via `rpk topic consume`.

---

## 5. ClickHouse Auth — Docker Bridge Problem

### Problem
The ClickHouse default Docker image ships with:
```xml
<!-- built-in restriction -->
<networks>
    <ip>::1</ip>
    <ip>127.0.0.1</ip>
</networks>
```
Connections from Python on the host enter the container via the Docker bridge IP (172.17.0.1 or similar), not from `127.0.0.1`. This triggers `Code 516: Authentication failed`.

### Solution
Mount a `users.d` override that widens the default user's allowed networks:
```xml
<!-- clickhouse/users.d/allow_default_network.xml -->
<clickhouse>
  <users>
    <default>
      <networks>
        <ip>::/0</ip>
        <ip>0.0.0.0/0</ip>
      </networks>
    </default>
  </users>
</clickhouse>
```
Files in `users.d/` are merged on top of the built-in config at startup.

---

## 6. Resource Caps

### Why 3% CPU per container
- 4 containers × 3% = 12% max CPU overhead on a Windows 11 host
- Leaves headroom for Docker Desktop / WSL2 overhead and the host OS
- ClickHouse startup at 3% takes ~3 minutes; acceptable for local dev

### Cap implementation
```yaml
# docker-compose.yml pattern
deploy:
  resources:
    limits:
      cpus: "0.03"
      memory: 2G
```

Note: `deploy.resources.limits` requires Docker Compose spec (no `version:` key) or Compose v3.9+ with `--compatibility`. This project uses the spec format.

---

## 7. Sprint 2 Design Decisions (Implemented)

### Feast feature store
- **Offline source**: File-based Parquet snapshots in `data/features/` — not `ClickHouseOfflineStore`. The community `feast-clickhouse` plugin has no Python 3.14/Windows wheels; the file-based store avoids the dependency entirely. `scripts/feature_pipeline.py` reads ClickHouse and writes fresh Parquet on each run.
- **Online source**: Redis at localhost:6379 (sub-millisecond reads for inference)
- **Feature views**: `sma_cross_features` (close, sma50, sma200, sma_cross_signal), `bbands_features` (bb_upper, bb_lower, bb_width, bb_z_score)

### Polars vs Pandas (implemented)
- Polars uses Apache Arrow memory layout — column operations do not materialize row-major copies
- Used in both `feature_pipeline.py` and `backtester.py` with `rolling_mean().over("uii")` for per-instrument windows
- **Polars 2.x breaking change**: `min_periods` parameter removed; replaced with `min_samples`. Use `rolling_mean(N, min_samples=N)`.

### Sharpe and Sortino implementation
```python
RISK_FREE_DAILY = 0.05 / 252  # 5% annual

def sharpe(returns):
    excess = returns - RISK_FREE_DAILY
    return float((excess.mean() / excess.std()) * sqrt(252))

def sortino(returns):
    excess = returns - RISK_FREE_DAILY
    downside = excess.filter(excess < 0)
    return float((excess.mean() / downside.std()) * sqrt(252))
```

### Windows cp1252 encoding
Box-drawing characters (U+2500 `─`) are not in the Windows cp1252 code page. Any `print()` containing them raises `UnicodeEncodeError: 'charmap' codec can't encode character`. Fix: use ASCII dashes (`-`) in `print_table()` separators, or force `sys.stdout.reconfigure(encoding='utf-8')` at startup.

### PostgreSQL DSN
`docker-compose.yml` sets `POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-finsa123}`. The default password is `finsa123`, not `finsa`. Always read the compose file before hardcoding credentials in scripts.

---

## 8. Sprint 3 Design Decisions (Implemented)

### gRPC with HTTP fallback
`grpcio` is not installed by default and has no Windows wheel for Python 3.14 at time of writing. `risk_gate.py` starts an HTTP server on the same port 50051 and exposes identical endpoints (`/check_order`, `/get_limits`). Callers import the module directly when in-process or POST to the HTTP endpoint otherwise. This avoids a hard `grpcio` dependency while keeping the same interface contract defined in `scripts/proto/risk_gate.proto`.

### In-process risk gate
`execution_sim.py` imports the `risk_gate` module directly when running in the same process (zero network latency). It falls back to `HTTP POST` to `localhost:50051` only if the import fails — for example when running across a process boundary in production. The proto file is kept as the canonical contract definition regardless.

### Concentration check on raw notional
The concentration check runs before the max-order-notional reduction. A `$999k` order is therefore flagged as a concentration violation (99.9% of a 1M NAV) even though the order-size check would subsequently reduce it to `$50k`. This ordering prevents a large order from slipping through concentration controls by being silently trimmed first.

### Fixed PORTFOLIO_NAV denominator
Concentration is computed as `raw_notional / 1_000_000` (fixed 1M NAV). Using the running `total_notional` of open positions as the denominator would shrink the concentration ratio as the portfolio grows, allowing increasingly large individual positions — the opposite of the intended behavior.

### Position reversal handling
`execution_sim.py` detects a direction reversal when `incoming_signal * existing_position_signal < 0`. It closes the existing position first (recording PnL to `platform.trades` and publishing to `closed-trades`), then opens the new position. This prevents double-counting the notional of both legs against risk limits simultaneously.

### global declaration before first use
Python raises `SyntaxError: name 'X' is used prior to global declaration` if `global GRPC_PORT` appears after any reference to `GRPC_PORT` in the same function body — including `parser.add_argument("--port", default=GRPC_PORT)`. The `global` statement must be the first line in the function before any expression that names the variable.

---

## 9. Sprint 4 Design Decisions (Implemented)

### HMM vs. 2×2 threshold fallback

`regime_classifier.py` uses a 4-state Gaussian HMM (`hmmlearn.hmm.GaussianHMM`) when available. The HMM is fitted on 60 daily log returns and annualised volatility. States are mapped to labels by sorting fitted means: the state with the lowest mean return and lowest volatility is Bear-Quiet; highest/highest is Bull-Volatile.

When `hmmlearn` is not installed, a deterministic 2×2 threshold classifier runs instead:
- `mean_return > 0` → Bull, else Bear
- `ann_vol > median_vol` → Volatile, else Quiet
- Confidence is fixed at 1.0 (deterministic output has no probabilistic uncertainty)

Both paths expose the same `run_once()` / `run_loop()` interface and publish identical message schemas to Kafka and PostgreSQL. Callers cannot distinguish which backend is active.

### Redis-primary, in-memory seed/fallback for Strategy Registry

`strategy_engine.py` holds a module-level `_STRATEGY_REGISTRY` dict that is always populated with hard-coded defaults (SMA50x200: ACTIVE, BBands-MeanRevert: INACTIVE). This dict is the seed and the fallback.

At startup, `_load_registry_from_redis()` merges the Redis `strategy_registry` key on top of the in-memory seed — Redis wins on conflict. After every regime change, `_save_registry_to_redis()` snapshots the current in-memory state back to Redis.

`_get_redis()` returns `None` on any connection failure. All callers check for `None` and skip Redis operations silently. The script is therefore fully functional without Redis running — it simply uses the in-memory seed for the entire session.

### Manual REINFORCE fallback for RL meta-agent

`rl_meta_agent.py` attempts to import `stable_baselines3` and `gymnasium`. If either is absent, it falls back to `_ManualPolicy`:
- Policy: `softmax(theta @ obs)` where `theta` is a `(act_dim, obs_dim)` matrix initialised to zeros
- Update: Adam-like gradient step — `theta += lr * reward * grad_log_pi`
- Checkpoint: numpy `.npy` file at `data/rl_checkpoints/manual_policy_theta.npy`

The public interface (`predict(obs)`, `train(timesteps)`, `infer(obs)`) is identical for both backends. `StrategyEnv` runs in mock mode (randomly sampled observations, synthetic reward) until real closed-trade data exists in PostgreSQL.

### Brinson-Fachler single-portfolio decomposition

Standard Brinson-Fachler requires a separate benchmark portfolio. With no external benchmark:
- **Benchmark weights** (`w_b`): equal-weight, `1/N` per asset
- **Benchmark returns** (`R_bi`): same as portfolio returns per asset (`R_pi`), since there is no alternative price series for the benchmark

Under this constraint, the selection effect `w_b * (R_pi - R_bi)` is always zero (the asset-level return is identical in both portfolios). The allocation effect `(w_p - w_b) * (R_bi - R_b)` simplifies to `(w_p - w_b) * (R_pi - R_b)` where `R_b` is the equal-weighted mean return across all assets. This is the standard single-portfolio variant of BF used in performance attribution when no external benchmark exists.

### Windows cp1252 Unicode constraint

Python on Windows uses `cp1252` as the default stdout encoding. `cp1252` does not encode:
- U+2192 `→` (rightward arrow)
- U+2014 `—` (em dash)
- U+2026 `…` (ellipsis)

Any `print()` or `logging` call containing these characters raises `UnicodeEncodeError: 'charmap' codec can't encode character`. The fix applied across all Sprint 4 scripts: replace these characters globally with ASCII equivalents (`->`, `--`, `...`) rather than patching `sys.stdout.reconfigure(encoding='utf-8')`. The `reconfigure` approach would affect file output redirection; ASCII substitution has no side effects.

### RL weight refresh interval in strategy engine

The strategy engine run loop polls Redis for updated `strategy_weights` every 30 seconds (`time.monotonic()` delta check). The interval is a deliberate tradeoff:
- Too short (< 1s): Redis round-trip on every Kafka message; unnecessary load
- Too long (> 5m): RL weight changes from a training episode take too long to reach the engine
- 30s: aligns with typical RL episode cadence (minutes to hours); weights are "reasonably fresh" without Redis saturation

---

## 10. Sprint 5 UI Design Decisions (Implemented)

### Framework choice — Next.js App Router

Next.js 15 App Router (`app/` directory) was chosen over Pages Router for:
- File-system-based routing that maps cleanly to `/${module}/${submodule}` URL structure
- Server Components by default; `"use client"` only on interactive leaves
- Built-in `useRouter` for programmatic navigation in keyboard shortcut handler

All page files and interactive components use `"use client"` because every component either uses hooks (Zustand, React Query) or browser APIs (WebSocket, ResizeObserver).

### State management split — Zustand (client state) vs React Query (server state)

| State type | Store | Rationale |
|------------|-------|-----------|
| Selected instrument (UII) | Zustand + persist | UI-only; needs to survive navigation without a round-trip |
| Current module / sub-module | Zustand + persist | Drives icon rail active state; must persist across page loads |
| All API data | TanStack Query | Deduped fetches, stale-while-revalidate, automatic background refresh |

Zustand `persist` middleware serializes to `localStorage` with key `finsa-ui-store`. Two keys stored: `selectedUii`, `currentModule`.

### lightweight-charts v5 API changes

v5 removed series factory methods from the chart object. All series are added via `chart.addSeries(SeriesClass, options)`:
```typescript
import { createChart, CandlestickSeries, LineSeries, HistogramSeries } from 'lightweight-charts';
const candleSeries = chart.addSeries(CandlestickSeries, { upColor: '#2E7D32', ... });
```
`chart.addCandlestickSeries()` / `chart.addLineSeries()` are removed in v5 and will throw at runtime.

### AG Grid v32 — mandatory module registration

AG Grid v32 Community requires explicit module registration before first render:
```typescript
import { AllCommunityModule, ModuleRegistry } from 'ag-grid-community';
ModuleRegistry.registerModules([AllCommunityModule]);
```
Omitting this produces a blank grid with no error. Registration must happen at module level (outside the component function) to run once on import.

Dense row height (24px) is set via `rowHeight={24}` on `AgGridReact`. Theme is `ag-theme-balham-dark`. AG Grid CSS is imported globally via `globals.css`:
```css
@import 'ag-grid-community/styles/ag-grid.css';
@import 'ag-grid-community/styles/ag-theme-balham.css';
```

### Monaco Editor excluded from AlphaSandbox

Monaco Editor (`@monaco-editor/react`) was evaluated and excluded because:
- Its webpack bundle requires `monaco-editor-webpack-plugin` for Web Worker configuration
- Next.js App Router does not support `next.config.js` webpack plugins in the same way
- A custom tokenizer (keyword/string/comment/number/decorator regex passes over source lines) produces equivalent read-only syntax highlighting at zero bundle cost

### FastAPI bridge (`scripts/api_server.py`) — design decisions

The API bridge is a thin translation layer, not a business logic layer. All decisions:
- Returns raw data from the nearest source (Redis → PostgreSQL → ClickHouse in that priority)
- No caching in the bridge — React Query provides client-side caching with configurable `staleTime`
- WebSocket endpoint `/ws/candles/{uii}` streams live ticks; REST endpoints are for all other data
- `/rl/weights` reads from Redis key `rl_weights` (set by `rl_meta_agent.py`); returns `{}` if key absent

### Keyboard shortcuts implementation

Alt+1-4 shortcuts are implemented in a `KeyboardShortcuts` sub-component inside `ClientShell.tsx`. The sub-component returns `null` (renders nothing); it only registers/unregisters a `keydown` listener via `useEffect`. It is a component (not a hook) because it needs `useRouter` which requires being inside the Next.js router context provided by `Providers`.

`MODULE_DEFS` is exported from `IconRail.tsx` and imported in `ClientShell.tsx` to avoid duplicating the module/sub-module map.

### Design token consistency

All inline styles use the token values directly (no CSS variables at runtime — inline styles do not support CSS custom properties). Token values are co-located with their usage. The canonical token table is in `UI.md § 8`.

---

## Sprint 6 — Data Collection Management Design Decisions

### Source Registry

The source registry lives in PostgreSQL (`platform.data_sources`) rather than a config file. Rationale:
- Config file requires process restart to pick up changes; DB row changes are live
- API lets the UI toggle sources without touching files
- Audit trail: `updated_at` column tracks when configuration changed

API keys stored in `api_key` column are plaintext in Sprint 6 (local dev only). Sprint 7 will add AES-256 encryption via Python `cryptography` library before any cloud deployment.

### APScheduler vs Cron vs Faust

Three options evaluated:

| Option | Pros | Cons | Decision |
|--------|------|------|----------|
| OS cron / Task Scheduler | Simple, reliable | No Python state, hard to track job results | Rejected |
| Faust stream processor | Already in stack | Heavyweight for a periodic task; Faust is for stream consumers | Rejected |
| APScheduler (BackgroundScheduler) | Python-native, in-process, cron + interval triggers, job store | Needs keep-alive process | **Selected** |

APScheduler runs inside `data_collector.py` as a blocking `scheduler.start()` loop. The SQLAlchemyJobStore (PostgreSQL) is **not** used in Sprint 6 (adds complexity); jobs are defined in-process and resume on restart.

### Market Hours Guard

Intraday jobs (1h, 15m) only run during market hours to avoid fetching empty data:
- **India (NSE):** Mon–Fri 09:15–15:30 IST (UTC+5:30)
- **US (NYSE/NASDAQ):** Mon–Fri 09:30–16:00 ET (UTC-5 / UTC-4 DST)

The guard is implemented as a Python function `is_market_open(market: str) -> bool` checked at the start of each job. If neither market is open, the job logs `status=skipped` in `collection_jobs` and returns immediately.

### Collection Stats Design

`platform.collection_stats` is an upsert-based rolling summary, not a raw log. Rationale:
- UI dashboard needs fast aggregate reads (coverage %, gap count per UII)
- Computing these live from `collection_jobs` with 100k+ rows is slow
- Stats are upserted after every job run; reads from `collection_stats` are always O(1) per UII

Gap detection formula:
```python
expected_rows = trading_days_in_range * intervals_per_day
actual_rows = clickhouse.query(f"SELECT COUNT(*) FROM technical_candles WHERE uii='{uii}' AND timeframe='{tf}'")
gap_count = max(0, expected_rows - actual_rows)
coverage_pct = round(actual_rows / expected_rows * 100, 1) if expected_rows > 0 else 0.0
```

### Frontend — Data Retrieval Tab

The "Data" sub-module lives at `/module1/data`. Design choices:
- **Source Registry** as AG Grid table (same pattern as StrategyRegistry) — toggle `is_active`, masked API key display
- **Coverage Heatmap** using Recharts `Treemap` or `BarChart` — group by India EQ / US EQ / Crypto / India FO; cell color = coverage % (green ≥90%, amber 50–89%, red <50%)
- **Job History** as AG Grid table — last 100 rows from `/data/collection/jobs`; `status` column colored (success=green, error=red, skipped=gray)
- **Manual Trigger** button in toolbar: opens modal to pick UII + timeframe + source, then `POST /data/collection/run`; toasts result
- Poll intervals: sources 60s, stats 30s, jobs 15s
