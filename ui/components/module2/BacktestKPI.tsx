"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  BarChart,
  Bar,
  Cell,
} from "recharts";
import { fetchBacktestResults, type BacktestResult } from "@/lib/api";

function pct(v: number | null | undefined): string {
  if (v == null) return "—";
  return (v * 100).toFixed(2) + "%";
}
function num(v: number | null | undefined, d = 2): string {
  if (v == null) return "—";
  return v.toFixed(d);
}

function KpiCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div style={{
      flex: 1,
      minWidth: 100,
      background: "#181820",
      border: "1px solid #262632",
      borderRadius: 4,
      padding: "8px 12px",
    }}>
      <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.08em", marginBottom: 4 }}>
        {label}
      </div>
      <div style={{ fontSize: 20, fontFamily: "Roboto Mono, monospace", color: color ?? "#e0e0e0", fontWeight: 500 }}>
        {value}
      </div>
    </div>
  );
}

export default function BacktestKPI() {
  const [selected, setSelected] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["backtest/results"],
    queryFn: fetchBacktestResults,
    refetchInterval: 60_000,
  });

  const results = useMemo(() => (!data || !Array.isArray(data) ? [] : data as BacktestResult[]), [data]);

  const strategies = useMemo(() => [...new Set(results.map((r) => r.strategy))], [results]);

  const active = useMemo(() => {
    const key = selected ?? strategies[0] ?? null;
    return results.find((r) => r.strategy === key) ?? null;
  }, [results, selected, strategies]);

  // Synthetic equity curve from return (flat if no curve data)
  const equityCurve = useMemo(() => {
    if (!active || active.total_return == null) return [];
    const pts = 20;
    const totalRet = active.total_return;
    return Array.from({ length: pts }, (_, i) => ({
      i,
      value: 1 + (totalRet * (i / (pts - 1))),
    }));
  }, [active]);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 0, minHeight: 0, overflowY: "auto", padding: 12 }}>
      {/* Strategy selector */}
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
        {strategies.map((s) => (
          <button
            key={s}
            onClick={() => setSelected(s)}
            style={{
              padding: "2px 8px",
              fontSize: 11,
              fontFamily: "Inter, sans-serif",
              borderRadius: 3,
              border: "1px solid #262632",
              cursor: "pointer",
              background: (selected ?? strategies[0]) === s ? "#1B365D" : "transparent",
              color: (selected ?? strategies[0]) === s ? "#fff" : "#9E9E9E",
            }}
          >
            {s}
          </button>
        ))}
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Loading…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error loading results</span>}
      </div>

      {/* KPI Cards */}
      {active && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 16 }}>
          <KpiCard label="Total Return" value={pct(active.total_return)} color={active.total_return != null && active.total_return >= 0 ? "#2E7D32" : "#C62828"} />
          <KpiCard label="Sharpe" value={num(active.sharpe_ratio)} />
          <KpiCard label="Sortino" value={num(active.sortino_ratio)} />
          <KpiCard label="Calmar" value={num(active.calmar_ratio)} />
          <KpiCard label="Max Drawdown" value={pct(active.max_drawdown)} color="#C62828" />
          <KpiCard label="Win Rate" value={pct(active.win_rate)} color="#3D6A9E" />
        </div>
      )}

      {/* Equity Curve */}
      {equityCurve.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.08em", marginBottom: 6 }}>
            Equity Curve (simulated)
          </div>
          <div style={{ height: 160 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={equityCurve} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3D6A9E" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#3D6A9E" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="i" hide />
                <YAxis domain={["auto", "auto"]} tick={{ fill: "#9E9E9E", fontSize: 10 }} width={45} tickFormatter={(v) => v.toFixed(2)} />
                <Tooltip
                  contentStyle={{ background: "#181820", border: "1px solid #262632", fontSize: 11 }}
                  formatter={(v: number) => v.toFixed(4)}
                  labelFormatter={() => ""}
                />
                <Area type="monotone" dataKey="value" stroke="#3D6A9E" fill="url(#eqGrad)" strokeWidth={1.5} dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {!active && !isLoading && (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "#9E9E9E", fontFamily: "Inter, sans-serif", fontSize: 13 }}>
          No backtest data available
        </div>
      )}
    </div>
  );
}
