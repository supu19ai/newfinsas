const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

export async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`);
  return res.json() as Promise<T>;
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API PATCH ${path} → ${res.status}`);
  return res.json() as Promise<T>;
}

// --- Types ---

export interface Asset {
  uii: string;
  name: string;
  asset_class: string;
}

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface Indicator {
  ts: number;
  close: number | null;
  sma50: number | null;
  sma200: number | null;
  sma_cross_signal: number | null;
  bb_upper: number | null;
  bb_lower: number | null;
  bb_width: number | null;
  bb_z_score: number | null;
}

export interface RegimeEntry {
  uii: string;
  regime: string;
  confidence: number;
  classifier: string;
  updated_at: string;
}

export interface Position {
  uii: string;
  strategy: string;
  signal: number;
  qty: number;
  avg_price: number;
  pnl_gross: number | null;
  pnl_net: number | null;
  ts_open: string;
  ts_close: string | null;
  is_open: boolean;
}

export interface HealthStatus {
  clickhouse: string;
  postgres: string;
  redis: string;
  kafka: string;
}

export interface BacktestResult {
  strategy: string;
  uii: string;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  max_drawdown: number | null;
  calmar_ratio: number | null;
  total_return: number | null;
  num_trades: number | null;
  win_rate: number | null;
  run_at: string | null;
}

export interface AlphaSignal {
  ts: number;
  uii: string;
  strategy: string;
  signal: number;
  confidence: number | null;
}

export interface StrategyRegistry {
  strategy: string;
  state: string;
  suitable_regimes: string[] | null;
  unsuitable_regimes: string[] | null;
  weight: number | null;
  updated_at: string | null;
}

export interface KafkaLag {
  group: string;
  topic: string;
  partition: number;
  offset: number;
}

export interface RlAction {
  regime: string;
  obs_json: unknown;
  action_json: unknown;
  reward: number | null;
  episode: number | null;
  ts: string;
}

export interface RiskGateEntry {
  uii: string;
  strategy: string;
  action: string;
  reason: string;
  notional: number | null;
  ts: string;
}

export interface RiskDaily {
  date: string;
  realized_pnl: number;
  loss_limit: number;
}

// --- Fetch helpers ---

export const fetchAssets = () => apiFetch<Asset[]>("/assets");
export const fetchCandles = (uii: string, days = 90, timeframe = "1d") =>
  apiFetch<Candle[]>(`/candles/${encodeURIComponent(uii)}?days=${days}&timeframe=${timeframe}`);
export const fetchIndicators = (uii: string, timeframe = "1d") =>
  apiFetch<Indicator[]>(`/indicators/${encodeURIComponent(uii)}?timeframe=${timeframe}`);
export const fetchRegimeCurrent = () => apiFetch<RegimeEntry[]>("/regime/current");
export const fetchPositions = () => apiFetch<Position[]>("/positions");
export const fetchHealth = () => apiFetch<HealthStatus>("/health");
export const fetchStrategyRegistry = () => apiFetch<StrategyRegistry[]>("/strategy/registry");
export const fetchBacktestResults = () => apiFetch<BacktestResult[]>("/backtest/results");
export const fetchAlphaSignals = () => apiFetch<AlphaSignal[]>("/alpha/signals");
export const fetchRlActions = () => apiFetch<RlAction[]>("/rl/actions");
export const fetchRlWeights = () => apiFetch<Record<string, number>>("/rl/weights");
export const fetchAttributionLatest = () => apiFetch<Record<string, unknown> | Record<string, unknown>[]>("/attribution/latest");
export const fetchRiskDaily = () => apiFetch<RiskDaily[]>("/risk/daily");
export const fetchRiskGatelog = () => apiFetch<RiskGateEntry[]>("/risk/gatelog");
export const fetchKafkaLag = () => apiFetch<KafkaLag[]>("/kafka/lag");
export const patchStrategyState = (name: string, state: "ACTIVE" | "INACTIVE") =>
  apiPatch<{ strategy: string; state: string }>(`/strategy/${encodeURIComponent(name)}/state`, { state });

// --- Data Collection types ---

export interface DataSource {
  id: number;
  name: string;
  provider: string;
  api_key_masked: string | null;
  rate_limit: number;
  is_active: boolean;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CollectionStat {
  uii: string;
  timeframe: string;
  source_name: string;
  last_fetched_at: string | null;
  total_rows: number;
  gap_count: number;
  success_rate: number;
  updated_at: string;
}

export interface CollectionJob {
  id: number;
  source_name: string;
  uii: string;
  timeframe: string;
  status: "success" | "error" | "skipped";
  rows_fetched: number;
  rows_written: number;
  duration_ms: number | null;
  error_msg: string | null;
  started_at: string;
  finished_at: string | null;
}

export const fetchDataSources    = () => apiFetch<DataSource[]>("/data/sources");
export const fetchCollectionStats = () => apiFetch<CollectionStat[]>("/data/collection/stats");
export const fetchCollectionJobs  = (limit = 100) =>
  apiFetch<CollectionJob[]>(`/data/collection/jobs?limit=${limit}`);

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const BASE2 = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
  const res = await fetch(`${BASE2}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API POST ${path} → ${res.status}`);
  return res.json() as Promise<T>;
}

export const patchDataSourceActive = (id: number, is_active: boolean) =>
  apiPatch<{ id: number; name: string; is_active: boolean }>(`/data/sources/${id}`, { is_active });

export const triggerCollectionRun = (uii: string, timeframe: string, source: string) =>
  apiPost<{ status: string }>("/data/collection/run", { uii, timeframe, source });
