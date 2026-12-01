"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { fetchAlphaSignals, type AlphaSignal } from "@/lib/api";

function sigColor(s: number): string {
  if (s > 0) return "#2E7D32";
  if (s < 0) return "#C62828";
  return "#9E9E9E";
}

function sigLabel(s: number): string {
  if (s > 0) return "▲ LONG";
  if (s < 0) return "▼ SHORT";
  return "FLAT";
}

function tsLabel(ts: number): string {
  return new Date(ts * 1000).toISOString().replace("T", " ").slice(0, 19);
}

export default function AlphaSignals() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["alpha/signals"],
    queryFn: fetchAlphaSignals,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  const signals = useMemo(() => {
    if (!data || !Array.isArray(data)) return [];
    return [...(data as AlphaSignal[])].sort((a, b) => b.ts - a.ts);
  }, [data]);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Alpha Signals
        </span>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Polling…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
        <span style={{ fontSize: 10, color: "#9E9E9E" }}>{signals.length} signals</span>
      </div>

      {/* Header row */}
      <div style={{ display: "grid", gridTemplateColumns: "160px 130px 110px 70px 70px", padding: "4px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        {["Time", "UII", "Strategy", "Signal", "Conf"].map((h) => (
          <span key={h} style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.06em" }}>
            {h}
          </span>
        ))}
      </div>

      <div style={{ flex: 1, overflowY: "auto" }}>
        {signals.map((s, i) => (
          <div
            key={i}
            style={{
              display: "grid",
              gridTemplateColumns: "160px 130px 110px 70px 70px",
              padding: "3px 12px",
              borderBottom: "1px solid #1e1e28",
              alignItems: "center",
            }}
          >
            <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E" }}>{tsLabel(s.ts)}</span>
            <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#e0e0e0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.uii}</span>
            <span style={{ fontSize: 10, fontFamily: "Inter, sans-serif", color: "#9E9E9E", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.strategy}</span>
            <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: sigColor(s.signal), fontWeight: 600 }}>{sigLabel(s.signal)}</span>
            <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E" }}>{s.confidence != null ? (s.confidence * 100).toFixed(0) + "%" : "—"}</span>
          </div>
        ))}
        {signals.length === 0 && !isLoading && (
          <div style={{ padding: 20, textAlign: "center", color: "#9E9E9E", fontSize: 12, fontFamily: "Inter, sans-serif" }}>
            No signals available
          </div>
        )}
      </div>
    </div>
  );
}
