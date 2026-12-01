"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchRiskGatelog, fetchRiskDaily, type RiskGateEntry, type RiskDaily } from "@/lib/api";

function PnlGauge({ realized, limit }: { realized: number; limit: number }) {
  const pct = limit > 0 ? Math.min(1, Math.max(0, Math.abs(realized) / limit)) : 0;
  const isNeg = realized < 0;
  const gaugeColor = pct > 0.8 ? "#C62828" : pct > 0.5 ? "#9C7A3A" : "#2E7D32";

  return (
    <div style={{ padding: "8px 10px" }}>
      <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.07em", marginBottom: 6 }}>
        Daily PnL vs Limit
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
        <span style={{ fontSize: 13, fontFamily: "Roboto Mono, monospace", color: isNeg ? "#C62828" : "#2E7D32", fontWeight: 600 }}>
          {realized >= 0 ? "+" : ""}{realized.toFixed(0)}
        </span>
        <span style={{ fontSize: 11, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E" }}>
          / {limit.toFixed(0)}
        </span>
      </div>
      <div style={{ height: 6, background: "#262632", borderRadius: 3 }}>
        <div style={{ height: "100%", width: `${pct * 100}%`, background: gaugeColor, borderRadius: 3, transition: "width 0.3s" }} />
      </div>
      <div style={{ marginTop: 3, fontSize: 10, color: gaugeColor, fontFamily: "Inter, sans-serif", textAlign: "right" }}>
        {(pct * 100).toFixed(0)}% of limit
      </div>
    </div>
  );
}

function GateRow({ entry }: { entry: RiskGateEntry }) {
  const isAllow = entry.action === "ALLOW";
  return (
    <div style={{ padding: "5px 10px", borderBottom: "1px solid #1e1e28" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 2 }}>
        <span style={{
          fontSize: 9,
          fontFamily: "Inter, sans-serif",
          fontWeight: 600,
          color: isAllow ? "#2E7D32" : "#C62828",
          background: (isAllow ? "#2E7D32" : "#C62828") + "22",
          border: `1px solid ${isAllow ? "#2E7D32" : "#C62828"}`,
          borderRadius: 2,
          padding: "0 4px",
          letterSpacing: "0.05em",
        }}>
          {entry.action}
        </span>
        <span style={{ fontSize: 9, fontFamily: "Roboto Mono, monospace", color: "#e0e0e0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {entry.uii}
        </span>
      </div>
      <div style={{ fontSize: 9, color: "#9E9E9E", fontFamily: "Inter, sans-serif", lineHeight: 1.3 }}>
        {entry.reason}
      </div>
    </div>
  );
}

export default function RiskGate() {
  const { data: gateData, isLoading: gateLoading } = useQuery({
    queryKey: ["risk/gatelog"],
    queryFn: fetchRiskGatelog,
    refetchInterval: 30_000,
  });

  const { data: dailyData, isLoading: dailyLoading } = useQuery({
    queryKey: ["risk/daily"],
    queryFn: fetchRiskDaily,
    refetchInterval: 30_000,
  });

  const gates = Array.isArray(gateData) ? (gateData as RiskGateEntry[]).slice(0, 10) : [];
  const daily = Array.isArray(dailyData) && (dailyData as RiskDaily[]).length > 0
    ? (dailyData as RiskDaily[])[0]
    : null;

  return (
    <div style={{ width: 220, flexShrink: 0, display: "flex", flexDirection: "column", background: "#181820", borderLeft: "1px solid #262632", height: "100%", overflowY: "auto" }}>
      <div style={{ padding: "6px 10px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 10, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Risk Gate
        </span>
      </div>

      {/* Daily PnL gauge */}
      {daily && (
        <div style={{ borderBottom: "1px solid #262632" }}>
          <PnlGauge realized={daily.realized_pnl} limit={daily.loss_limit} />
        </div>
      )}
      {!daily && !dailyLoading && (
        <div style={{ padding: "8px 10px", fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", borderBottom: "1px solid #262632" }}>
          No daily data
        </div>
      )}

      {/* Gate log */}
      <div style={{ padding: "5px 10px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 9, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.07em" }}>
          Last 10 Gate Decisions
          {gateLoading && <span style={{ marginLeft: 4 }}>…</span>}
        </span>
      </div>
      {gates.map((g, i) => <GateRow key={i} entry={g} />)}
      {gates.length === 0 && !gateLoading && (
        <div style={{ padding: 12, fontSize: 11, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>
          No gate decisions
        </div>
      )}
    </div>
  );
}
