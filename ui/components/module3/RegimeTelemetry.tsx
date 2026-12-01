"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchRegimeCurrent, type RegimeEntry } from "@/lib/api";

const REGIME_COLORS: Record<string, string> = {
  TRENDING: "#3D6A9E",
  MEAN_REVERTING: "#5C8A5E",
  VOLATILE: "#C62828",
  RANGING: "#9C7A3A",
  BREAKOUT: "#8A5C8A",
  CRISIS: "#C62828",
  RECOVERY: "#2E7D32",
};

function regimeColor(regime: string): string {
  return REGIME_COLORS[regime?.toUpperCase()] ?? "#9E9E9E";
}

export default function RegimeTelemetry() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["regime/current"],
    queryFn: fetchRegimeCurrent,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  const entries = Array.isArray(data) ? (data as RegimeEntry[]) : [];

  return (
    <div style={{ width: 200, flexShrink: 0, display: "flex", flexDirection: "column", background: "#181820", borderRight: "1px solid #262632", height: "100%", overflowY: "auto" }}>
      <div style={{ padding: "6px 10px", borderBottom: "1px solid #262632", flexShrink: 0, display: "flex", alignItems: "center", gap: 6 }}>
        <span style={{ fontSize: 10, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Regime Telemetry
        </span>
        {isLoading && <span style={{ fontSize: 10, color: "#9E9E9E" }}>…</span>}
        {isError && <span style={{ fontSize: 10, color: "#C62828" }}>Error</span>}
      </div>

      {entries.length === 0 && !isLoading && (
        <div style={{ padding: 12, fontSize: 11, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>
          No regime data
        </div>
      )}

      {entries.map((e) => {
        const color = regimeColor(e.regime);
        const pct = Math.round(Math.min(1, Math.max(0, e.confidence)) * 100);
        return (
          <div key={e.uii} style={{ padding: "8px 10px", borderBottom: "1px solid #262632" }}>
            <div style={{ fontSize: 9, color: "#9E9E9E", fontFamily: "Roboto Mono, monospace", marginBottom: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {e.uii}
            </div>
            <div style={{ display: "inline-block", padding: "1px 5px", borderRadius: 2, background: color + "33", border: `1px solid ${color}`, fontSize: 9, color, fontFamily: "Inter, sans-serif", fontWeight: 600, letterSpacing: "0.04em", marginBottom: 4 }}>
              {e.regime}
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "#9E9E9E", fontFamily: "Inter, sans-serif", marginBottom: 2 }}>
              <span>Conf</span>
              <span style={{ fontFamily: "Roboto Mono, monospace" }}>{pct}%</span>
            </div>
            <div style={{ height: 2, background: "#262632", borderRadius: 1 }}>
              <div style={{ height: "100%", width: `${pct}%`, background: color, borderRadius: 1 }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
