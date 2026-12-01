# UI Sprint Plan — Autonomous Trading Terminal

**Version:** 1.0  
**Last updated:** 2026-11-30  
**Approach:** Task-by-task review. Each task ends with a reviewable deliverable before the next begins.

---

## 1. Analysis — Benchmarking Against Best Financial Terminals

### What the top terminals do well

| Terminal | Strengths adopted | Weaknesses avoided |
|----------|------------------|-------------------|
| **Bloomberg Terminal** | Dense data, keyboard shortcuts, monospace tables, module tabs across top, 1px panel borders, no wasted whitespace | Proprietary; $24k/yr; no open architecture |
| **Refinitiv Eikon** | Contextual search, news-chart linking, multi-pane workspace | Heavy Electron shell; slow startup |
| **TradingView** | Best-in-class charting (Lightweight Charts library), community strategy catalog, clean layout | Lacks execution layer; no institutional risk view |
| **OpenBB Terminal** | Open-source, modular CLI panels, Python-native, same data sources we use | CLI-only; no streaming; no regime/RL view |
| **Koyfin** | Free Bloomberg-like dense tables, sector drill-down, good dark theme | No execution or strategy layer |
| **QuantConnect LEAN** | Backtest engine + live trading + modular panels | Cloud-first; not local-first |

### Design decisions from analysis

1. **VS Code / Refinitiv icon-rail model** — collapsed icon rail (48px) on the far left; hover expands to 220px flyout showing module name + sub-module list; selecting a sub-module collapses the rail back. No top nav bar. Maximum horizontal space for content. No hamburger menus. No modal dialogs for primary workflows.
2. **TradingView charting** — use Lightweight Charts v4.1 (same as spec); it is the only open-source library that handles 60fps candlestick streaming without WebGL complexity.
3. **OpenBB table density** — AG Grid with row height 24px (not the default 48px); cell flash on delta, monospace numbers right-aligned.
4. **Koyfin color palette** — their dark theme is close to our spec (#121216 canvas, muted green/red PnL). We adopt the exact spec tokens.
5. **TradingView keyboard shortcuts** — `Ctrl+B` toggle sidebar, `1-6` timeframe switch, `Esc` clear selection. We mimic this pattern.

---

## 2. Technology Stack

### Frontend
| Layer | Choice | Reason |
|-------|--------|--------|
| Framework | **Next.js 14 (App Router) + TypeScript** | Spec requirement; server components for heavy data pages |
| UI primitives | **shadcn/ui + Tailwind CSS** | Headless Radix components; we apply institutional tokens directly |
| Charting | **TradingView Lightweight Charts v4.1** | Spec requirement; only open-source lib at 60fps for OHLCV |
| Data tables | **AG Grid Community** | Virtualized 100k+ rows; cell-flash; free license |
| State | **Zustand** (global asset selection) + **TanStack Query** (server state/polling) | Spec requirement; lightweight |
| Code editor | **Monaco Editor** | For alpha sandbox (Module 2) |
| Icons | **Lucide React** | Spec requirement; clean SVG at 10-12px |
| Node graphs | **React Flow** | For sizing flowchart (Module 3) |
| Charts (non-OHLCV) | **Recharts** | Lightweight; for attribution waterfall, equity curve |

### Backend bridge (new: `scripts/api_server.py`)
| Concern | Choice |
|---------|--------|
| Framework | **FastAPI** (Python) — connects frontend to existing ClickHouse/PostgreSQL/Redis/Kafka |
| Real-time | **WebSocket endpoint** in FastAPI for candle streaming |
| REST | **HTTP/JSON** for all query-driven data (positions, attribution, regime state) |
| Auth | None (local dev; single-user) |

The FastAPI server is the only new backend component. It wraps our existing Python scripts and databases — no new data stores.

---

## 3. Project Directory Layout

```
newfinsas/
  ui/                          <- Next.js root
    app/
      layout.tsx               <- top-level icon-rail shell
      page.tsx                 <- redirects to /module1
      module1/page.tsx         <- Data Observatory
      module2/page.tsx         <- Alpha Factory
      module3/page.tsx         <- Execution & Risk
      module4/page.tsx         <- Settings & Infra
    components/
      layout/                  <- IconRail, FlyoutNav, MainViewport, RightRail
      module1/                 <- AssetSearch, CandleChart, TechTable, MacroCards
      module2/                 <- StrategyCatalog, BacktestPanel, AlphaSandbox
      module3/                 <- RegimePanel, PositionsTable, RiskMatrix, AttributionCards
      module4/                 <- InfraStatus, StrategyRegistry, KafkaLag
      shared/                  <- StatCard, PillBadge, DataTable, KpiGrid
    lib/
      api.ts                   <- typed fetch wrappers for FastAPI endpoints
      store.ts                 <- Zustand global store (selected UII, regime, nav)
      tokens.ts                <- design tokens (colors, fonts, spacing)
    public/
  scripts/
    api_server.py              <- FastAPI backend bridge (new)
```

---

## 4. Design Tokens (single source of truth)

Defined in `ui/lib/tokens.ts` and mirrored as Tailwind custom colors:

```
canvas:    #121216   (page background)
surface:   #181820   (card/panel background)
border:    #262632   (1px dividers)
primary:   #1B365D   (navy — active tab, selected row)
accent:    #3D6A9E   (steel blue — hover, focus rings)
text-data: Roboto Mono 10px  (all numbers, prices, volumes)
text-ui:   Inter 11px         (labels, tabs, headers)
pnl-pos:   #2E7D32  (green — profit)
pnl-neg:   #C62828  (red — loss)
pnl-flat:  #9E9E9E  (grey — flat/zero)
```

---

## 5. Task List

Each task below is **independently reviewable**. Work stops after each task deliverable until review approval.

---

### PHASE 0 — Scaffold (review gate after each task)

---

#### T-00: FastAPI Backend Bridge

**Scope:** New file `scripts/api_server.py`. Provides all HTTP + WebSocket endpoints that the frontend will call. No frontend work in this task.

**Endpoints to implement:**

| Method | Path | Returns | Source |
|--------|------|---------|--------|
| GET | `/health` | `{clickhouse, postgres, redis, kafka}` status | ping each service |
| GET | `/candles/{uii}` | OHLCV rows, last N days | ClickHouse `technical_candles` |
| GET | `/indicators/{uii}` | SMA50, SMA200, BBands per row | ClickHouse `technical_candles` |
| GET | `/assets` | list of all UIIs from asset_registry | PostgreSQL |
| GET | `/regime/current` | `{uii, regime, confidence, updated_at}` list | PostgreSQL `platform.regime_current` |
| GET | `/positions` | open and closed trades | PostgreSQL `platform.trades` |
| GET | `/attribution/latest` | Brinson-Fachler JSON for last run | PostgreSQL `platform.attribution` |
| GET | `/rl/actions` | last 50 RL actions | PostgreSQL `platform.rl_actions` |
| GET | `/strategy/registry` | strategy name, state, weight | PostgreSQL `platform.strategy_registry` |
| GET | `/kafka/lag` | consumer group lags | Kafka AdminClient |
| GET | `/backtest/results` | strategy_performance table | PostgreSQL |
| GET | `/alpha/signals` | last 50 alpha signals from ClickHouse | ClickHouse `alpha_signals` |
| GET | `/risk/daily` | daily PnL vs limit | PostgreSQL `platform.daily_pnl` |
| GET | `/risk/gatelog` | last 50 risk gate decisions | PostgreSQL `platform.risk_gate_log` |
| WS  | `/ws/candles/{uii}` | streaming candle updates (1s interval) | ClickHouse poll |

**Self-test:** `python scripts/api_server.py --test` — hits each endpoint, asserts HTTP 200.

**Review deliverable:** All endpoints return valid JSON (mocked data acceptable for tables where DB is empty); `/health` reflects real service state; WebSocket streams at least one candle frame.

---

#### T-01: Next.js Project Scaffold + Design System

**Scope:** Create `ui/` directory with Next.js 14 project, Tailwind configured with institutional tokens, shadcn/ui installed, icon-rail navigation shell, and a blank placeholder for each of the 4 module pages.

**Navigation model — collapsed icon rail with hover-expand flyout:**

```
COLLAPSED (48px) — default state, maximises content width
+----+------------------------------------------------------+
| M1 |                                                      |
| M2 |   MAIN VIEWPORT (flex — takes all remaining width)   |
| M3 |                                                      |
| M4 |                                                      |
+----+------------------------------------------------------+
  ^
  48px icon rail
  Each row = module icon (Lucide SVG) + active indicator dot

HOVER on M1 icon — flyout expands to 220px over content (not pushing it)
+----+-------------------+-----------------------------------+
|[M1]| Data Observatory  |                                   |
|    | ----------------  |   MAIN VIEWPORT (unchanged width) |
|    |  Chart View       |                                   |
|    |  Indicators       |   (flyout overlays content;       |
|    |  Macro / Regime   |    does not reflow layout)        |
| M2 |                   |                                   |
| M3 |                   |                                   |
| M4 |                   |                                   |
+----+-------------------+-----------------------------------+
  ^         ^
  48px    flyout panel (position: absolute, z-50)
  icon    220px wide, surface bg, 1px right border

AFTER sub-module selected — flyout closes, active sub-module shown in breadcrumb
+----+------------------------------------------------------+
|[M1]|  Data Observatory > Chart View                       |  <- 24px breadcrumb bar
| M2 |                                                      |
| M3 |   MAIN VIEWPORT (sub-module content renders here)    |
| M4 |                                                      |
+----+------------------------------------------------------+
  active module icon highlighted navy (#1B365D)
```

**Icon-to-module mapping (Lucide React):**

| Module | Icon | Sub-modules |
|--------|------|-------------|
| M1 Data Observatory | `BarChart2` | Chart View, Indicators Table, Macro / Regime |
| M2 Alpha Factory | `Zap` | Strategy Catalog, Backtest Results, Alpha Signals, Code Sandbox |
| M3 Execution & Risk | `Shield` | Positions & PnL, Risk Gate, Attribution, RL Agent |
| M4 Infra & Settings | `Server` | Service Health, Strategy Registry, Kafka Lag |

**Icon rail interaction rules:**
- Rail width: 48px collapsed, flyout 220px wide rendered as `position: absolute` (does not shift main content)
- Hover on icon → flyout appears after 100ms delay (prevents accidental triggers)
- Mouse leave flyout → closes after 150ms (hover gap tolerance)
- Click sub-module → flyout closes immediately; Zustand `currentModule` + `currentSubModule` updated
- Keyboard: `Tab` cycles icons; `Enter` opens flyout; arrow keys navigate sub-module list; `Esc` closes
- Active module icon: left border 2px navy; icon color white. Inactive: icon color `#9E9E9E`
- Flyout header = module name (Inter 11px uppercase, `#9E9E9E`); sub-module rows 32px height, hover = navy bg

**Tokens:** All Tailwind colors wired from `tokens.ts`. No hardcoded hex values anywhere else.

**Deliverables:**
- `ui/components/layout/IconRail.tsx` — 48px rail with 4 module icons + hover trigger
- `ui/components/layout/FlyoutNav.tsx` — absolute-positioned flyout panel with sub-module list
- `ui/app/layout.tsx` — root layout wiring `IconRail` + `FlyoutNav` + main content slot
- `ui/lib/tokens.ts` — all design tokens
- `ui/tailwind.config.ts` — institutional colors registered
- `ui/lib/store.ts` — Zustand store: `selectedUii`, `currentModule`, `currentSubModule` fields
- `ui/lib/api.ts` — typed `apiFetch(path)` and `useCandles(uii)` hook stubs
- 4 module × 3–4 sub-module page stubs: each shows `Module > Sub-module` label centred

**Review deliverable:** `npm run dev` starts; hovering each module icon opens its flyout with correct sub-module list; clicking a sub-module closes flyout and renders that stub page; main content area width is identical whether flyout is open or closed; active icon correctly highlighted navy.

---

### PHASE 1 — Module 1: Data Observatory

---

#### T-02: Asset Selection Rail

**Scope:** Left rail for Module 1. UII search input + scrollable instrument list with asset-class badge and last-price column. Selecting an instrument updates Zustand `selectedUii`.

**Layout (Module 1 left rail — flyout open state, 220px):**

```
+----------------------+
| [Search UII...     ] |  <- shadcn Input, debounced 300ms, client-filter
+----------------------+
| Class: [All][EQ][CR][FO] |
| Country:[All][US][IN][XX] |
+----------------------+
| CL  CO   UII            Price |
| EQ  US   EQ.US.AAPL   191.40 |
| EQ  US   EQ.US.MSFT   415.20 |
| EQ  IN   EQ.IN.SBIN    83.10 |
| CR  XX   CR.XX.BTC  65,230   |
| CR  XX   CR.XX.ETH   3,410   |
|  ...                          |
+-------------------------------+
```

Filter rows are sticky. Country values are derived from the UII second segment (`.split('.')[1]`) — no extra DB column needed. Country filter shows only countries present in loaded asset list (dynamic, not hardcoded).

Selected row: navy background, white text. Active UII shown in breadcrumb above main viewport.

**Data binding:** `GET /assets` on mount (one-time fetch; list rarely changes). Price column from `GET /candles/{uii}?days=1` latest close, fetched per-row lazily as the row scrolls into view (Intersection Observer). Country chip set built client-side from loaded UIIs.

**Review deliverable:** Typing "AAPL" filters list; asset-class chips work; country chips work (selecting "IN" shows only EQ.IN.* instruments); both filters compose (EQ + IN = only Indian equities); clicking a row sets Zustand `selectedUii`; list scrolls without layout jitter.

---

#### T-03: Candlestick Chart Panel

**Scope:** Main viewport for Module 1. TradingView Lightweight Charts OHLCV candlestick with SMA50/SMA200 overlays and volume histogram sub-pane. Timeframe selector (1d / 1h / 15m).

**Layout (main viewport):**

```
+--------------------------------------------------+
| [EQ.US.AAPL]  [1d] [1h] [15m]  Last: 191.40 ▲  |  <- title bar 32px
+--------------------------------------------------+
|                                                  |
|   TradingView Lightweight Chart (OHLCV)          |  <- 65% height
|   SMA50 (blue line) / SMA200 (orange line)       |
|   crosshair + price label on hover               |
|                                                  |
+--------------------------------------------------+
|   Volume histogram sub-pane                      |  <- 15% height
+--------------------------------------------------+
|   Bollinger Band width line sub-pane             |  <- 20% height
+--------------------------------------------------+
```

**Data binding:**
- Initial load: `GET /candles/{uii}?days=90&timeframe=1d` → array of `{time, open, high, low, close, volume}`
- SMA/BBands overlay: `GET /indicators/{uii}?timeframe=1d`
- Live update: WebSocket `/ws/candles/{uii}` — `updateData()` on new frame
- Timeframe switch triggers fresh REST fetch; WebSocket re-subscribes

**Review deliverable:** Chart renders candles for EQ.US.AAPL 1d; SMA lines visible; switching to 1h reloads correctly; hovering shows crosshair with OHLCV tooltip; volume pane synchronises horizontal zoom.

---

#### T-04: Technical Features Table

**Scope:** Right section of Module 1 main area (or below chart). AG Grid dense table showing latest indicator row per instrument in the current universe: Close, SMA50, SMA200, SMA-cross signal, BB-upper, BB-lower, BB-width, RSI14. Cell flash green/red on value change.

**Layout:**

```
+--------------------------------------------------+
| Technical Features — EQ.US.AAPL (1d)             |
+--------------------------------------------------+
| Close  | SMA50  | SMA200 | X-sig | BBU   | BBL   |
|--------|--------|--------|-------|-------|-------|
| 191.40 | 185.20 | 172.40 |  1.00 | 198.3 | 177.1 |
+--------------------------------------------------+
  (cell flashes green for 300ms on upward tick)
```

**Data binding:** `GET /indicators/{uii}` on UII change; TanStack Query `refetchInterval: 30_000` (30s poll).

**Review deliverable:** Table shows all 7 indicator columns for selected UII; changing UII in left rail refreshes table; a manual price bump in ClickHouse causes visible cell flash on next poll.

---

#### T-05: Global Macro & Regime Cards

**Scope:** Right rail (180px) of Module 1. Compact status cards showing current regime label (from `platform.regime_current`), market breadth placeholder, and 3 macro telemetry items.

**Layout (right rail):**

```
+------------------+
| MARKET REGIME    |
| Bull-Quiet  0.87 |  <- regime + confidence from /regime/current
| Classifier: HMM  |
+------------------+
| HARVESTER STATUS |
| EQ harvester  OK |
| Last run: 2m ago |
+------------------+
| SYSTEM HEALTH    |
| ClickHouse    OK |  <- from /health
| PostgreSQL    OK |
| Redpanda      OK |
| Redis         OK |
+------------------+
```

**Data binding:** `GET /regime/current` (30s poll); `GET /health` (60s poll). Regime badge color: Bull-Quiet = navy, Bull-Volatile = amber, Bear-Quiet = slate, Bear-Volatile = crimson.

**Review deliverable:** Regime card shows correct label from `platform.regime_current`; health dots turn red if a container is down; cards refresh without page reload.

---

#### T-06: Module 1 Integration Pass

**Scope:** Wire T-02 through T-05 together in `app/module1/page.tsx`. Asset selection in left rail drives chart and table. Layout matches the 3-column skeleton from T-01. Responsive column collapse at < 1280px.

**Review deliverable:** Full Module 1 page renders end-to-end; selecting a different UII updates chart + table + regime card simultaneously (via Zustand); no layout overflow or scroll jank.

---

### PHASE 2 — Module 2: Alpha Factory

---

#### T-07: Strategy Universe Catalog

**Scope:** Left rail + main table for Module 2. AG Grid table of all strategies from `platform.strategy_performance` and `platform.strategy_registry`. Columns: strategy name, state (ACTIVE/INACTIVE), Sharpe, Sortino, MaxDD, Calmar, weight, last-run date. Clicking a row selects it for the backtest panel.

**Layout:**

```
+------+---------------------------------------+
| Rail |  Strategy Universe Catalog            |
|      |  [Search strategies...]               |
|      |  Strategy    State  Sharpe  MaxDD  Wt |
|      |  SMA50x200   ACTIVE  1.32  -13.8  0.70|
|      |  BBands-MR   INACT   0.88  -18.2  0.30|
+------+---------------------------------------+
```

**Data binding:** `GET /backtest/results` + `GET /strategy/registry` (joined client-side on strategy name). `refetchInterval: 60_000`.

**Review deliverable:** Table shows all strategies with correct states and metrics; clicking a row populates the backtest panel (T-08); ACTIVE/INACTIVE badge colored correctly.

---

#### T-08: Backtest KPI Panel + Equity Curve

**Scope:** Main right section of Module 2. When a strategy is selected from T-07, displays: KPI stat cards (Sharpe, Sortino, MaxDD, Calmar, Total Return), equity curve (Recharts line chart vs flat benchmark), and drawdown underwater chart.

**Layout:**

```
+--------------------------------------------------+
| SMA50x200 — EQ.US.AAPL — 2y daily                |
+--------------------------------------------------+
| Sharpe  Sortino  MaxDD   Calmar  Return  Trades  |
|  1.32    1.87   -13.8%   3.24    +24.1%    0     |  <- stat cards (Roboto Mono)
+--------------------------------------------------+
|  Equity curve (blue) vs benchmark (grey)         |  <- Recharts, 55% height
|                                                  |
+--------------------------------------------------+
|  Drawdown underwater chart (red fill)            |  <- 25% height
+--------------------------------------------------+
```

**Data binding:** `GET /backtest/results?strategy=SMA50x200&uii=EQ.US.AAPL` → returns JSONB `equity_curve`, `drawdown_series`, `metrics`.

**Review deliverable:** Selecting a strategy populates all 6 KPI cards and renders the equity curve and drawdown chart; hovering chart shows date + portfolio value tooltip.

---

#### T-09: Alpha Signals Feed

**Scope:** Below or alongside the backtest panel. Live table of latest alpha signals from ClickHouse `alpha_signals`. Columns: timestamp, UII, strategy, signal (colour coded: positive = green, negative = red), confidence.

**Layout:**

```
+--------------------------------------------------+
| Alpha Signals (live, last 50)                    |
| Timestamp         UII           Strat  Sig  Conf |
| 2026-11-30 10:03  EQ.US.AAPL   SMA    1.00  0.74|
| 2026-11-30 09:58  CR.XX.BTC    BBands -0.44 0.61|
+--------------------------------------------------+
```

**Data binding:** `GET /alpha/signals` → TanStack Query `refetchInterval: 30_000`. New rows prepend to top of table.

**Review deliverable:** Table shows 50 most recent signals; signal values coloured; runs `python scripts/backtester.py --uii EQ.US.AAPL` during review produces a new row that appears on next poll.

---

#### T-10: Monaco Alpha Sandbox (read-only Phase 1)

**Scope:** A Monaco Editor panel pre-loaded with the contents of `scripts/backtester.py`. Read-only in this task (Phase 1). Provides syntax-highlighted Python view of the alpha logic. "Run Backtest" button sends `POST /backtest/run` (stubbed — returns 501 Not Implemented in this task).

**Layout:**

```
+--------------------------------------------------+
| Alpha Sandbox  [scripts/backtester.py]  [Run]   |
+--------------------------------------------------+
|  <Monaco Editor — dark theme, Python syntax>    |
|  ...                                             |
+--------------------------------------------------+
```

**Review deliverable:** Monaco renders `backtester.py` with Python syntax highlighting; editor is scrollable but read-only; "Run" button shows "Not yet implemented" toast. (Full execution wired in a later iteration.)

---

### PHASE 3 — Module 3: Execution & Risk

---

#### T-11: Regime Telemetry Panel

**Scope:** Top section of Module 3 left rail. Shows current regime per instrument from `platform.regime_current`. Coloured regime badge, confidence bar, classifier label (HMM / threshold), and last-updated timestamp.

**Layout (left rail section):**

```
+----------------------+
| MARKET REGIMES       |
+----------------------+
| EQ.US.AAPL           |
| [Bull-Quiet]  87%    |
| HMM  updated 1m ago  |
|                      |
| CR.XX.BTC            |
| [Bear-Volatile]  91% |
| HMM  updated 1m ago  |
+----------------------+
```

**Data binding:** `GET /regime/current` → `refetchInterval: 30_000`. Regime badge colors: Bull-Quiet = #1B365D, Bull-Volatile = #7B4F00, Bear-Quiet = #3D3D55, Bear-Volatile = #7B1A1A.

**Review deliverable:** Correct regime shown for all seeded instruments; confidence shown as a narrow horizontal bar; badge color matches regime; running `python scripts/regime_classifier.py --once` during review updates the displayed value on next poll.

---

#### T-12: Positions & PnL Table

**Scope:** Main viewport of Module 3. AG Grid table of all trades from `platform.trades`. Two tabs: Open Positions and Closed Trades. PnL columns flash green/red on change.

**Open Positions columns:** UII, Strategy, Direction, Qty, Entry Price, Mark Price, Unrealized PnL  
**Closed Trades columns:** UII, Strategy, Entry/Exit Timestamps, Qty, PnL Gross, PnL Net, Commission, Slippage

**Layout:**

```
+--------------------------------------------------+
| [Open Positions]  [Closed Trades]                |
+--------------------------------------------------+
| UII          Strat     Dir   Qty  Entry   UPnL   |
| EQ.US.AAPL   SMA50x200 LONG  10   182.50  +68.0  |
+--------------------------------------------------+
| Portfolio NAV: $1,000,000  Open PnL: +$68.00     |  <- footer bar
+--------------------------------------------------+
```

**Data binding:** `GET /positions` → `refetchInterval: 10_000` (10s — faster for execution layer). UPnL = `(mark - entry) * qty * direction`; mark price from latest candle close (joined client-side).

**Review deliverable:** Open and closed tabs both render correctly; PnL values colour-coded; footer shows portfolio totals.

---

#### T-13: Risk Gate Status Panel

**Scope:** Right rail of Module 3. Daily PnL vs loss limit gauge, concentration by instrument, and last 10 risk gate decisions (pass / reduce / reject) from `platform.risk_gate_log`.

**Layout (right rail):**

```
+------------------+
| RISK GATE STATUS |
+------------------+
| Daily PnL        |
| -$320 / -$10,000 |  <- progress bar 3.2% of limit
| Limit: safe      |
+------------------+
| Last Decisions   |
| AAPL PASS  10:03 |
| BTC  REDUCE 09:58|
| TSLA REJECT 09:50|
+------------------+
```

**Data binding:** `GET /risk/daily` (daily PnL); `GET /risk/gatelog` (last 10 decisions). `refetchInterval: 15_000`.

**Review deliverable:** Gauge reflects correct daily PnL from `platform.daily_pnl`; last decisions list updates; loss-limit bar turns red when PnL exceeds 50% of limit.

---

#### T-14: Brinson-Fachler Attribution Cards

**Scope:** Section in Module 3 main area (below positions table). Attribution waterfall from `platform.attribution.attribution_json`. Displays: total PnL net, portfolio return, and three stacked bar segments (allocation, selection, interaction) per strategy and per regime.

**Layout:**

```
+--------------------------------------------------+
| Attribution — 2026-01-01 to 2026-11-30           |
| Total PnL Net: $4,218   Portfolio Return: +2.11% |
+--------------------------------------------------+
| By Strategy:                                     |
|   SMA50x200 [==Alloc====][=Sel=][Int]  +$4,218   |
|   BBands-MR [=Alloc=][Sel][I]          +$0       |
+--------------------------------------------------+
| By Regime:                                       |
|   Bull-Quiet  [=======================]  +$4,218 |
|   Bear-Volatile [                      ]    $0   |
+--------------------------------------------------+
```

**Data binding:** `GET /attribution/latest`. Single call; no polling needed (runs on-demand via CLI). "Re-run Attribution" button calls `POST /attribution/run` (stubbed 501 in this task).

**Review deliverable:** Attribution cards render correct values from latest `platform.attribution` row; stacked bar proportions match the JSON values; "By Asset" toggle shows asset-level breakdown.

---

#### T-15: RL Agent Trace Panel

**Scope:** Collapsible panel in Module 3 main area. Shows last 20 RL agent actions from `platform.rl_actions`: observation vector (heatmap cells), action (strategy weights as a pie/bar), and reward. Plus current Redis `strategy_weights` as the "live" weight strip.

**Layout:**

```
+--------------------------------------------------+
| RL Meta-Agent Trace                              |
+--------------------------------------------------+
| Live Weights (Redis):                            |
| SMA50x200  [=============] 0.65                 |
| BBands-MR  [=======      ] 0.35                 |
+--------------------------------------------------+
| Recent Actions (last 20)                         |
| #  Regime      SMA_w  BB_w  Reward  Episode      |
| 20 Bull-Quiet  0.65   0.35  +12.4   ep.3        |
| 19 Bull-Quiet  0.61   0.39   -0.1   ep.3        |
+--------------------------------------------------+
```

**Data binding:** `GET /rl/actions` (30s poll); `strategy_weights` from `/strategy/registry` or dedicated Redis endpoint.

**Review deliverable:** Current Redis weights displayed; action log populates from `platform.rl_actions`; running `python scripts/rl_meta_agent.py --infer` during review causes weights to update.

---

### PHASE 4 — Module 4: Settings & Infrastructure

---

#### T-16: Infrastructure Health Dashboard

**Scope:** Main area of Module 4. Health cards for each Docker container + Kafka consumer group lag table.

**Layout:**

```
+--------------------------------------------------+
| Infrastructure Status                            |
+--------------------------------------------------+
| ClickHouse  OK   localhost:19000  Rows: 182,440  |
| PostgreSQL  OK   localhost:5432   Tables: 14     |
| Redpanda    OK   localhost:19092  Topics: 6      |
| Redis       OK   localhost:6379   Keys: 24       |
+--------------------------------------------------+
| Kafka Consumer Lag                               |
| Group            Topic              Lag          |
| strategy-engine  alpha-signals        0          |
| strategy-engine  market-regimes       0          |
| position-sizer   proposed-trades      0          |
+--------------------------------------------------+
```

**Data binding:** `GET /health` (30s poll); `GET /kafka/lag` (60s poll). Green dot = healthy; red = down or lag > 1000.

**Review deliverable:** All container health correctly reflected; stopping a container causes its card to turn red within 60s; Kafka lag table shows real consumer offsets.

---

#### T-17: Strategy Registry Admin Panel

**Scope:** Left side of Module 4. Table of `platform.strategy_registry`. Allows toggling ACTIVE/INACTIVE state via `PATCH /strategy/{name}/state` (FastAPI endpoint). Weight field is read-only (RL-controlled).

**Layout:**

```
+--------------------------------------------------+
| Strategy Registry                                |
| Strategy      State    Weight  Regimes           |
| SMA50x200    [ACTIVE]   0.70   Bull-Quiet,Bull-V |
| BBands-MR    [INACTIVE] 0.30   Bear-Quiet,Bear-V |
+--------------------------------------------------+
```

Clicking the state badge shows a confirmation modal before toggling. Changes write to both PostgreSQL `platform.strategy_registry` and Redis `strategy_registry` key.

**Review deliverable:** Toggle SMA50x200 to INACTIVE; verify `platform.strategy_registry` updated in PostgreSQL and Redis; strategy_engine picks up change within 30s (checked via its log).

---

#### T-18: Module Integration + Navigation Polish

**Scope:** Cross-cutting concerns:
- Icon rail active module + sub-module persists on reload (localStorage / Zustand `persist` middleware)
- Zustand `selectedUii` persists across module/sub-module navigation
- Icon rail flyout: hover-delay tuning (100ms open, 150ms close grace); touch device fallback (tap icon to toggle flyout)
- Error boundary on each sub-module page (shows "Service unavailable" card if FastAPI is down)
- Loading skeletons for all data-bound components (grey shimmer during fetch)
- Keyboard shortcuts: `1`/`2`/`3`/`4` jump to module icons; `Esc` closes flyout or clears UII selection; `F` focuses icon rail

**Review deliverable:** Full walkthrough across all 4 modules with live data; keyboard shortcuts work; disconnecting FastAPI shows error boundaries without crash; reconnecting restores data automatically.

---

## 6. Task Sequencing & Dependencies

```
T-00 (FastAPI)
  |
  +-- T-01 (Scaffold)
        |
        +-- T-02 (Asset Rail)
              |
              +-- T-03 (Chart)
              +-- T-04 (Indicators Table)
              +-- T-05 (Macro Cards)
                    |
                    +-- T-06 (M1 Integration) <-- REVIEW GATE: Module 1 complete
                          |
                          +-- T-07 (Strategy Catalog)
                                |
                                +-- T-08 (Backtest KPI)
                                +-- T-09 (Alpha Signals)
                                +-- T-10 (Monaco Sandbox)
                                      |
                                      +-- [REVIEW GATE: Module 2 complete]
                                            |
                                            +-- T-11 (Regime Panel)
                                                  |
                                                  +-- T-12 (Positions Table)
                                                  +-- T-13 (Risk Gate)
                                                  +-- T-14 (Attribution Cards)
                                                  +-- T-15 (RL Trace)
                                                        |
                                                        +-- [REVIEW GATE: Module 3 complete]
                                                              |
                                                              +-- T-16 (Infra Health)
                                                              +-- T-17 (Registry Admin)
                                                                    |
                                                                    +-- T-18 (Integration Polish)
                                                                          |
                                                                          +-- [REVIEW GATE: Sprint UI complete]
```

---

## 7. What We Are NOT Building (This Sprint)

| Item | Reason deferred |
|------|----------------|
| Monaco "Run Backtest" execution (T-10 is read-only) | Needs sandboxed execution environment; Sprint UI+1 |
| WebSocket streaming (candles update on 30s poll) | Acceptable for EOD data; real-time WebSocket in Sprint UI+1 |
| Ollama / LLM research extractor panel | Requires Ollama container; deferred to Sprint UI+1 |
| Mobile responsive layout | 1440p desktop target; explicitly out of scope per prd.md |
| Streamlit prototype | Skipped — going direct to Next.js per spec §8.6 |
| "Run Attribution" / "Re-run Backtest" live triggers | Stubbed 501; wired in Sprint UI+1 |

---

## 8. How to Start

1. Confirm: `docker compose up -d` and all containers healthy
2. Begin **T-00** — implement `scripts/api_server.py` and verify all endpoints
3. Present output to user for review
4. On approval, proceed to **T-01**
5. Continue task by task with review gate at each numbered task

**Start command when ready:**
```bash
# Install FastAPI for the backend bridge
pip install fastapi uvicorn

# Install Node.js for frontend (if not present)
# Then create Next.js project in ui/
npx create-next-app@14 ui --typescript --tailwind --app --no-src-dir
```
