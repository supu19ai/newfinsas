# Handoff Document — Autonomous Trading & Investing Platform
**Date:** 2026-12-01  
**Sprint completed:** Sprint 5 — Operational UI Dashboard (all 4 modules wired)  
**Next sprint:** Sprint 6 — Data Collection Management (source registry + APScheduler loop + Module 1 Data tab)

---

## 1. Project Summary

An autonomous trading and investing platform built in stages on Windows 11 (local dev). It ingests financial data, engineers alpha factors, runs vectorized backtests, executes simulated trades via a strategy engine with pre-trade risk checks, and self-improves via reinforcement learning. The system is designed to eventually operate with minimal human intervention.

---

## 2. What Was Completed This Sprint

### Task 1.1 — Docker Infrastructure
All four infrastructure services are provisioned via `docker-compose.yml` and running healthy with explicit CPU/memory caps (3% CPU per container):

| Service | Host Ports | Memory Cap | Status |
|---------|-----------|------------|--------|
| PostgreSQL 16 | 5432 | 512 MB | healthy |
| ClickHouse 24.3 | 8123 (HTTP), 19000 (TCP) | 2 GB | healthy |
| Redpanda v24.1.1 | 19092 (Kafka), 18081 (Schema Registry), 9644 (Admin) | 1 GB | healthy |
| Redis 7-alpine | 6379 | 128 MB | healthy |

**Known infrastructure quirks:**
- Host port 9000 is occupied by Zscaler VPN (`ZSATunnel`, PID 16960). ClickHouse native TCP is remapped to **host port 19000 → container port 9000**. Always use `localhost:19000` from Python.
- ClickHouse image has no `curl` — healthcheck uses `clickhouse-client --query 'SELECT 1'`.
- ClickHouse default user is restricted to localhost inside the container by default. A bind-mounted config at `./clickhouse/users.d/allow_default_network.xml` allows Docker bridge connections.
- Under 3% CPU, ClickHouse takes ~3 minutes to start. Healthcheck is set to 20 retries × 15s.

### Task 1.2 — PostgreSQL Schema
Three tables in the `platform` schema:
- `platform.asset_registry` — master instrument registry keyed by UII
- `platform.fundamental_reports` — quarterly and annual financial snapshots
- `platform.metadata` — flexible key-value store for vendor symbol mappings

9 instruments seeded (3 US equities, 3 Indian equities, 2 crypto, 1 FO contract). All have `yfinance_ticker` metadata entries.

### Task 1.3 — ClickHouse Schema and Topics
Tables: `default.technical_candles`, `default.alpha_signals`  
Materialized Views: `mv_sma50`, `mv_sma200`, `mv_bbands` (using `AggregatingMergeTree`)  
Redpanda topics (3 partitions, 1 replica each): `market-data`, `alpha-signals`, `proposed-trades`, `sized-trades`, `closed-trades`

### Task 1.4 — Python Harvester
`scripts/harvester.py` — fetches OHLCV candles from yfinance and writes to both ClickHouse (`technical_candles`) and Redpanda (`market-data` topic).

Verified live: 7 AAPL daily candles fetched and confirmed in both sinks.

---

## 3. How to Run

### Prerequisites
```
pip install yfinance clickhouse-driver kafka-python psycopg2-binary redis pandas pytz beautifulsoup4 peewee websockets protobuf tzlocal
```

### Start infrastructure
```bash
cd c:\Projects\newfinsas
docker compose up -d
# Wait ~3-4 minutes for ClickHouse to become healthy under 3% CPU cap
docker compose ps   # all should show (healthy)
```

### Verify all services reachable
```bash
python scripts/verify_infra.py
```

### Run the harvester
```bash
# Single instrument, 30 days of daily candles
python scripts/harvester.py --uii EQ.US.AAPL --period 30d --interval 1d

# All instruments
python scripts/harvester.py --uii all --period 7d --interval 1d

# Kafka only (skip ClickHouse write)
python scripts/harvester.py --uii EQ.US.AAPL --kafka-only
```

### Apply schemas from scratch
```bash
# PostgreSQL
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/01_schema.sql
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/02_seed.sql

# ClickHouse
docker exec -i finsa_clickhouse clickhouse-client --multiquery < scripts/sql/03_clickhouse_schema.sql
```

---

## 4. File Tree
```
c:\Projects\newfinsas\
├── docker-compose.yml              # Infrastructure definition
├── .env                            # Credentials (gitignored)
├── .gitignore
├── clickhouse/
│   └── users.d/
│       └── allow_default_network.xml   # Allows host→container TCP auth
├── scripts/
│   ├── verify_infra.py             # Task 1.1 milestone test
│   ├── harvester.py                # Task 1.4 yfinance → CH + Redpanda
│   └── sql/
│       ├── 01_schema.sql           # PostgreSQL tables
│       ├── 02_seed.sql             # Instrument seed data
│       └── 03_clickhouse_schema.sql # ClickHouse tables + MVs
└── docs/
    ├── HANDOFF.md                  # This file
    ├── Architecture.md
    ├── design.md
    ├── prd.md
    ├── UI.md
    ├── testcases-result.md
    └── sessionwork.md
```

---

## 5. Sprint 5 — What Was Delivered (UI Dashboard)

### New files

```
ui/
├── app/
│   ├── module1/chart/page.tsx       — AssetRail + CandleChart + MacroCards (3-col)
│   ├── module1/indicators/page.tsx  — AssetRail + TechTable
│   ├── module1/macro/page.tsx       — MacroCards full-width
│   ├── module2/strategies/page.tsx  — StrategyCatalog
│   ├── module2/backtest/page.tsx    — BacktestKPI
│   ├── module2/signals/page.tsx     — AlphaSignals
│   ├── module2/sandbox/page.tsx     — AlphaSandbox
│   ├── module3/positions/page.tsx   — RegimeTelemetry + PositionsTable + RiskGate
│   ├── module3/risk/page.tsx        — RiskGate standalone
│   ├── module3/attribution/page.tsx — Attribution
│   ├── module3/rl/page.tsx          — RLTrace
│   ├── module4/health/page.tsx      — InfraHealth
│   ├── module4/kafka/page.tsx       — InfraHealth (same component)
│   └── module4/registry/page.tsx   — StrategyRegistry
├── components/
│   ├── ClientShell.tsx              — Alt+1-4 keyboard shortcuts + layout wrapper
│   ├── layout/IconRail.tsx          — 48px icon nav + MODULE_DEFS export
│   ├── layout/MainViewport.tsx      — content area
│   ├── module1/ (AssetRail, CandleChart, TechTable, MacroCards)
│   ├── module2/ (StrategyCatalog, BacktestKPI, AlphaSignals, AlphaSandbox)
│   ├── module3/ (PositionsTable, RegimeTelemetry, RiskGate/PnlGauge, Attribution, RLTrace)
│   └── module4/ (InfraHealth, StrategyRegistry)
├── lib/
│   ├── api.ts                       — all fetch functions; BASE=http://localhost:8001
│   └── store.ts                     — Zustand (selectedUii, currentModule, persist)
scripts/
└── api_server.py                    — added /rl/weights endpoint
```

### Ports when running
| Service | Port |
|---------|------|
| Next.js | 3000 |
| FastAPI bridge | 8001 |
| PostgreSQL | 5432 |
| Redis | 6379 |
| Kafka (Redpanda) | 19092 |
| ClickHouse | 19000 |

### How to start the UI
```bash
# Terminal 1 — FastAPI bridge
cd c:\Projects\newfinsas
python -m uvicorn scripts.api_server:app --port 8001

# Terminal 2 — Next.js
cd c:\Projects\newfinsas\ui
node node_modules/next/dist/bin/next dev --port 3000
```

Then open http://localhost:3000

## 6. Sprint 6 — Data Collection Management (Planned)

### Sprint 6 Deliverables

| Priority | Task | Status |
|----------|------|--------|
| P0 | `scripts/sql/07_data_collection_schema.sql` — 3 new tables: `platform.data_sources`, `platform.collection_jobs`, `platform.collection_stats` | Planned |
| P0 | `scripts/data_collector.py` — APScheduler loop; EOD + hourly + 15-min triggers; writes to ClickHouse + postgres | Planned |
| P0 | API: `GET /data/sources`, `POST /data/sources`, `PATCH /data/sources/{id}` | Planned |
| P0 | API: `GET /data/collection/stats`, `GET /data/collection/jobs`, `POST /data/collection/run` | Planned |
| P0 | UI: `/module1/data` page — DataSourceRegistry + CollectionStats + JobHistory | Planned |
| P1 | NSEPy integration for India FO data (FO.IN.* instruments currently have no coverage) | Planned |
| P1 | Gap detection: expected vs actual row counts per UII/timeframe | Planned |
| P2 | Twelve Data / EODHD integration via source registry config (Phase 2) | Deferred to Sprint 7 |

### How to Start Sprint 6

```bash
# Apply new schema
docker exec -i finsa_postgres psql -U finsa -d platform < scripts/sql/07_data_collection_schema.sql

# Install new dependencies
pip install apscheduler nsepy

# Start the data collector (runs APScheduler loop)
python scripts/data_collector.py

# UI: data tab is at http://localhost:3000/module1/data
```

### ClickHouse CPU Fix (from Sprint 5 session)

ClickHouse CPU was raised from 3% → 25% in `docker-compose.yml`. This was the root cause of zombie queries and empty chart data. All 8 symbols × 3 timeframes are now seeded:
- 1d: 2yr history (4,444 total candles)
- 1h: 60-day history
- 15m: 7-day history

---

## 6. Known Issues and Decisions to Revisit

| Issue | Current State | Recommended Fix |
|-------|--------------|-----------------|
| lxml build failure on Python 3.14 | lxml optional for yfinance — no functional impact | Install prebuilt wheel when available for Python 3.14 |
| Materialized Views use `avgState` per-row | MVs are row-level accumulators; real N-period SMA needs a ReplacingMergeTree with rolling window query | Revisit in Task 1.3.1 — add a Faust stream processor to compute rolling window SMAs |
| ClickHouse startup slow at 3% CPU | ~3 min startup; CI/CD would time out | Raise CPU cap to `0.10` for CI environments |
| yfinance rate-limiting | No `curl_cffi` installed; Yahoo Finance may rate-limit non-browser TLS | `pip install curl_cffi>=0.15` |
| Harvester has no idempotency guard | Duplicate rows inserted if run twice for same period | Add `INSERT ... EXCEPT SELECT` deduplication or use `ReplacingMergeTree` |

---

## 7. Environment
- OS: Windows 11 Enterprise 10.0.26200
- Docker: Docker Desktop (WSL2 backend)
- Python: 3.14 (system Python at `C:\Python314\`)
- Git branch: `main`
