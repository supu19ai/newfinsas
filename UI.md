# UI/UX Specification — Autonomous Trading & Investing Platform

**Version:** 0.6  
**Last updated:** 2026-12-01  
**Status:** Sprint 5 complete; Sprint 6 Data Retrieval tab planned

---

## 1. UI Philosophy

The platform is primarily a data pipeline and trading engine. The UI is an **operational control panel** for a quantitative researcher / developer. Design principles:

- **Data density over decoration** — tables and charts preferred over summary cards
- **Terminal aesthetic** — dark canvas `#121216`, monospace data, minimal chrome
- **Observable** — every pipeline state is queryable and visible in real time
- **Foundation-first** — build exactly what each task requires; no gold-plating

---

## 2. Technology Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Framework | Next.js (App Router) | 15.5.29 |
| Runtime | Node.js | 24.22.2 |
| Data fetching | TanStack React Query | v5 |
| Client state | Zustand (persist middleware) | v5 |
| Financial charts | lightweight-charts | v5 |
| Data tables | AG Grid Community | v32 |
| Attribution chart | Recharts | v2 |
| UI toolkit | Lucide icons, inline CSS | — |
| Backend bridge | FastAPI | port 8001 |

---

## 3. Application Structure

### 3.1 Layout Shell

```
┌────────────────────────────────────────────────────────────────────┐
│ 48px │                     MainViewport                             │
│ Icon │                                                              │
│ Rail │   <page component fills remaining space>                     │
│      │                                                              │
│ Alt+1│                                                              │
│ Alt+2│                                                              │
│ Alt+3│                                                              │
│ Alt+4│                                                              │
└────────────────────────────────────────────────────────────────────┘
```

- **IconRail** (48px): 4 module icons with hover-open flyout nav. Keyboard shortcuts Alt+1–4 navigate to the first sub-module of each module.
- **FlyoutNav**: Sub-module list appears on hover; routes via `router.push(/${mod}/${sub})`.
- **MainViewport**: Fills remaining width; renders current page content.

### 3.2 Module Map

| Module | Icon | Path prefix | Sub-modules |
|--------|------|-------------|-------------|
| 1 — Data Observatory | BarChart2 | `/module1` | chart, indicators, macro, data |
| 2 — Alpha Factory | Zap | `/module2` | strategies, backtest, signals, sandbox |
| 3 — Execution & Risk | Shield | `/module3` | positions, risk, attribution, rl |
| 4 — Infra & Settings | Server | `/module4` | health, registry, kafka |

---

## 4. Module 1 — Data Observatory

### 4.1 Chart View (`/module1/chart`)

**Layout:** 3 columns — AssetRail (180px) + CandleChart (flex) + MacroCards rail (180px)

**AssetRail** — instrument picker
- Asset class filter chips: ALL / EQ / FI / FX / CM / CR / FU
- Country filter chips: ALL + unique countries from registry
- Search input for name/UII
- Color-coded asset class dots (EQ=#3D6A9E, FI=#5C8A5E, FX=#9C7A3A, CM=#8A5C8A, CR=#6A8A9C, FU=#9C5C5C)
- Click sets `selectedUii` in Zustand store

**CandleChart** — OHLCV chart (lightweight-charts v5)
- Timeframe selector: 1d / 1h / 15m buttons
- Candlestick series (green/red), volume histogram (bottom 25%), SMA50 (blue), SMA200 (amber)
- WebSocket `ws://localhost:8001/ws/candles/{uii}?timeframe=...` for live tick updates
- ResizeObserver for responsive sizing

**MacroCards rail** — 180px right column showing regime cards per instrument (compact mode)

### 4.2 Indicators Table (`/module1/indicators`)

**Layout:** AssetRail (180px) + TechTable (flex)

**TechTable** — AG Grid dense table
- Columns: Time / Close / SMA50 / SMA200 / Signal / BB Upper / BB Lower / BB Width / BB Z-Score
- Signal cell colored green (1) / red (-1) / gray (0)
- `enableCellChangeFlash` for live value changes
- 30s poll interval

### 4.3 Macro / Regime (`/module1/macro`)

**Layout:** MacroCards full-width (compact mode — multiple cards per row)

**MacroCards** — regime cards per instrument
- Regime badge colored by type (Bull-Quiet=#3D6A9E, Bull-Volatile=#9C7A3A, Bear-Quiet=#C62828, Bear-Volatile=#8A5C8A)
- Confidence progress bar
- 30s poll from `/regime/current`

### 4.4 Data Retrieval (`/module1/data`) — Sprint 6

**Layout:** Full-width, three stacked panels

#### Panel 1 — Source Registry

**Component:** `DataSourceRegistry` (AG Grid table)

| Column | Type | Notes |
|--------|------|-------|
| Name | text | e.g. "yfinance", "nsepy" |
| Provider | text | canonical key |
| Rate Limit | number | requests/min |
| Active | toggle button | PATCH `/data/sources/{id}` on click |
| API Key | masked text | shows `••••••{last4}` |
| Config | JSON preview | truncated jsonb |

- 60s poll from `GET /data/sources`
- Toolbar: "Add Source" button opens inline row editor; "Test Connection" button runs a dry-fetch

#### Panel 2 — Coverage Statistics

**Component:** `CollectionStats` (Recharts BarChart + summary table)

Top bar: 4 KPI tiles — Total UIIs / Covered ≥90% / Gap Count / Last Fetched

Group breakdown bar chart (Recharts `BarChart`, horizontal):
- Groups: India EQ / US EQ / Crypto / India FO
- Each group: stacked bars for 1d / 1h / 15m coverage %
- Color scale: ≥90% = `#2E7D32`, 50–89% = `#9C7A3A`, <50% = `#C62828`

Below chart: AG Grid table of per-UII stats

| Column | Source |
|--------|--------|
| UII | `collection_stats.uii` |
| Timeframe | `collection_stats.timeframe` |
| Last Fetched | `collection_stats.last_fetched_at` |
| Rows | `collection_stats.total_rows` |
| Gaps | `collection_stats.gap_count` |
| Coverage % | computed: `(total_rows / expected_rows) * 100` |
| Success 7d | `collection_stats.success_rate` |

- 30s poll from `GET /data/collection/stats`
- Cell color: coverage % column green/amber/red via `cellStyle`

#### Panel 3 — Job History

**Component:** `JobHistory` (AG Grid table)

- Last 100 jobs from `GET /data/collection/jobs`; 15s poll
- Columns: ID / Source / UII / Timeframe / Status / Rows Fetched / Rows Written / Duration / Started / Finished / Error
- `status` column: success=`#2E7D32`, error=`#C62828`, skipped=`#9E9E9E`
- Toolbar: "Run Now" button → modal (pick UII + timeframe + source) → `POST /data/collection/run` → toast result

---

## 5. Module 2 — Alpha Factory

### 5.1 Strategy Catalog (`/module2/strategies`)

**StrategyCatalog** — AG Grid full-page table
- Source: `/backtest/results` — 60s poll
- Columns: strategy / uii / total_return (green if >0, red if <0) / sharpe / sortino / calmar / max_dd (always red) / win_rate / trades / run_at
- Sortable, resizable columns; pinned strategy column

### 5.2 Backtest Results (`/module2/backtest`)

**BacktestKPI** — split layout
- Strategy selector buttons (from unique strategies in backtest results)
- 6 KPI cards: Total Return / Sharpe / Sortino / Calmar / Max DD / Win Rate
- Recharts AreaChart equity curve (synthetic from total_return values over instruments)

### 5.3 Alpha Signals (`/module2/signals`)

**AlphaSignals** — CSS grid signal feed
- 50 most recent signals from `/alpha/signals` sorted ts DESC; 30s poll
- Columns: Time / UII / Strategy / Signal (badge) / Confidence
- Signal badge: +1 green, -1 red, 0 gray

### 5.4 Code Sandbox (`/module2/sandbox`)

**AlphaSandbox** — read-only Python code viewer
- Custom tokenizer (no Monaco/Monaco Editor — avoids webpack complexity)
- Line numbers panel, syntax coloring (keywords, strings, comments, numbers, decorators)
- Run button → POST `/alpha/run` → displays result or "not implemented" message

---

## 6. Module 3 — Execution & Risk

### 6.1 Positions & PnL (`/module3/positions`)

**Layout:** RegimeTelemetry (200px) + PositionsTable (flex) + RiskGate (220px)

**RegimeTelemetry** — left regime sidebar (compact, 9px fonts)

**PositionsTable** — AG Grid
- Open/Closed tab toggle (filter by `is_open`)
- PnL flash green/red on value change
- 10s poll from `/positions`

**RiskGate** — right risk sidebar
- PnlGauge component: realized PnL vs loss_limit bar (green → amber at 50% → red at 80%)
- Last 10 gate decisions from `/risk/gatelog`; ALLOW=green, BLOCK=red badge

### 6.2 Risk Gate (`/module3/risk`)

**RiskGate** standalone page — same component as above

### 6.3 Attribution (`/module3/attribution`)

**Attribution** — Recharts stacked BarChart
- Source: `/attribution/latest` — 30s poll
- Strategy keys extracted dynamically from response object
- 6 cycling colors by strategy
- Stacked bars showing relative contribution per attribution period

### 6.4 RL Agent (`/module3/rl`)

**RLTrace** — split panel
- Left 260px: Policy weights panel — WeightBar components sorted by |weight| desc, top 20
- Right: Action log table — Time / Regime / Action JSON / Reward / Episode
- 10s poll from `/rl/weights` (Redis) + `/rl/actions` (PostgreSQL)

---

## 7. Module 4 — Infra & Settings

### 7.1 Service Health (`/module4/health`)

**InfraHealth** — full-page
- 4 health cards: ClickHouse / Postgres / Redis / Kafka (icons + status dot)
- Status color: ok=green, error=red, unknown=amber
- Kafka consumer lag AG Grid below cards (group / topic / partition / lag columns)
- Lag color: <10=green, 10-100=amber, >100=red
- 30s poll both `/health` and `/kafka/lag`

### 7.2 Strategy Registry (`/module4/registry`)

**StrategyRegistry** — AG Grid
- Columns: strategy (pinned) / state (toggle button) / weight / suitable regimes / unsuitable regimes / updated
- Toggle button calls `PATCH /strategy/{name}/state` and invalidates query on success
- 30s poll

### 7.3 Kafka Lag (`/module4/kafka`)

**InfraHealth** — same component as health page (shows both cards and lag table)

---

## 8. Design Tokens

```css
--canvas:    #121216;  /* page background */
--surface:   #181820;  /* cards, panels */
--border:    #262632;  /* all dividers */
--primary:   #1B365D;  /* active nav, hover states */
--accent:    #3D6A9E;  /* EQ color, links */
--pnl-pos:   #2E7D32;  /* positive values */
--pnl-neg:   #C62828;  /* negative values, errors */
--muted:     #9E9E9E;  /* labels, secondary text */
--text:      #e0e0e0;  /* primary text */
```

**Typography:**
- Data / numbers: `Roboto Mono, monospace` — 10–12px
- Labels / UI chrome: `Inter, sans-serif` — 10–13px

**Asset-class colors:**
| Class | Color |
|-------|-------|
| EQ | `#3D6A9E` |
| FI | `#5C8A5E` |
| FX | `#9C7A3A` |
| CM | `#8A5C8A` |
| CR | `#6A8A9C` |
| FU | `#9C5C5C` |

---

## 9. API Polling Strategy

| Data | Interval | Rationale |
|------|----------|-----------|
| Positions | 10s | Trade state changes frequently |
| RL weights / actions | 10s | RL updates frequently |
| Indicators, signals, regime | 30s | Pipeline batch cadence |
| Health, Kafka lag | 30s | Infrastructure heartbeat |
| Backtest results, registry | 30s–60s | Low-change data |
| Candles (live tick) | WebSocket | Real-time market data |

---

## 10. Known Constraints

| Issue | Status |
|-------|--------|
| ClickHouse zombie under 3% CPU | Candle/indicator data empty until docker restart |
| Monaco Editor excluded | webpack complexity; custom tokenizer used in AlphaSandbox |
| `/alpha/run` not implemented | Returns 501; UI shows "not implemented" message gracefully |
| `recharts` peer-dep conflict | Resolved with `--legacy-peer-deps` |
