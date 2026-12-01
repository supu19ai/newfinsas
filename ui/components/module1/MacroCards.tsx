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

function confBar(confidence: number) {
  const pct = Math.round(Math.min(1, Math.max(0, confidence)) * 100);
  return (
    <div style={{ marginTop: 4 }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", marginBottom: 2 }}>
        <span>Confidence</span>
        <span style={{ fontFamily: "Roboto Mono, monospace" }}>{pct}%</span>
      </div>
      <div style={{ height: 3, background: "#262632", borderRadius: 2 }}>
        <div style={{ height: "100%", width: `${pct}%`, background: "#3D6A9E", borderRadius: 2, transition: "width 0.3s" }} />
      </div>
    </div>
  );
}

function RegimeCard({ entry }: { entry: RegimeEntry }) {
  const color = regimeColor(entry.regime);
  return (
    <div style={{ padding: "8px 10px", borderBottom: "1px solid #262632" }}>
      <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Roboto Mono, monospace", marginBottom: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {entry.uii}
      </div>
      <div style={{ display: "inline-block", padding: "1px 6px", borderRadius: 2, background: color + "33", border: `1px solid ${color}`, fontSize: 10, color, fontFamily: "Inter, sans-serif", fontWeight: 600, letterSpacing: "0.05em" }}>
        {entry.regime}
      </div>
      {confBar(entry.confidence)}
      <div style={{ marginTop: 3, fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>
        {entry.classifier}
      </div>
    </div>
  );
}

export default function MacroCards({ compact = false }: { compact?: boolean }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["regime/current"],
    queryFn: fetchRegimeCurrent,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  const entries = Array.isArray(data) ? (data as RegimeEntry[]) : [];

  return (
    <div
      style={{
        width: compact ? "100%" : 180,
        flexShrink: 0,
        display: "flex",
        flexDirection: "column",
        background: "#181820",
        borderLeft: compact ? "none" : "1px solid #262632",
        height: "100%",
        overflowY: "auto",
      }}
    >
      <div style={{ padding: "6px 10px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 10, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Regime
        </span>
        {isLoading && <span style={{ fontSize: 10, color: "#9E9E9E", marginLeft: 6 }}>…</span>}
        {isError && <span style={{ fontSize: 10, color: "#C62828", marginLeft: 6 }}>Error</span>}
      </div>
      {entries.length === 0 && !isLoading && (
        <div style={{ padding: 12, fontSize: 11, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>
          No regime data
        </div>
      )}
      {entries.map((e) => (
        <RegimeCard key={e.uii} entry={e} />
      ))}
    </div>
  );
}
