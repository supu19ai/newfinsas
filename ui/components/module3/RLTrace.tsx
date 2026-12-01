"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { fetchRlWeights, fetchRlActions, type RlAction } from "@/lib/api";

function WeightBar({ name, weight }: { name: string; weight: number }) {
  const pct = Math.min(1, Math.max(0, Math.abs(weight))) * 100;
  return (
    <div style={{ marginBottom: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", marginBottom: 2 }}>
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: "60%" }}>{name}</span>
        <span style={{ fontFamily: "Roboto Mono, monospace" }}>{weight.toFixed(4)}</span>
      </div>
      <div style={{ height: 3, background: "#262632", borderRadius: 1 }}>
        <div style={{ height: "100%", width: `${pct}%`, background: weight >= 0 ? "#3D6A9E" : "#C62828", borderRadius: 1 }} />
      </div>
    </div>
  );
}

function tsLabel(ts: string): string {
  return ts.slice(0, 16).replace("T", " ");
}

export default function RLTrace() {
  const { data: weightsData, isLoading: wLoading, isError: wError } = useQuery({
    queryKey: ["rl/weights"],
    queryFn: fetchRlWeights,
    refetchInterval: 10_000,
    staleTime: 5_000,
  });

  const { data: actionsData, isLoading: aLoading, isError: aError } = useQuery({
    queryKey: ["rl/actions"],
    queryFn: fetchRlActions,
    refetchInterval: 10_000,
    staleTime: 5_000,
  });

  const weights = useMemo(() => {
    if (!weightsData || typeof weightsData !== "object") return [];
    return Object.entries(weightsData as Record<string, number>)
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
      .slice(0, 20);
  }, [weightsData]);

  const actions = useMemo(() => {
    if (!actionsData || !Array.isArray(actionsData)) return [];
    return (actionsData as RlAction[]).slice(0, 20);
  }, [actionsData]);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          RL Agent Trace
        </span>
        <div style={{ flex: 1 }} />
        {(wLoading || aLoading) && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Polling…</span>}
        {(wError || aError) && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
      </div>

      <div style={{ flex: 1, display: "flex", minHeight: 0, overflow: "hidden" }}>
        {/* Weights panel */}
        <div style={{ width: 260, flexShrink: 0, borderRight: "1px solid #262632", padding: "10px 12px", overflowY: "auto" }}>
          <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.07em", marginBottom: 8 }}>
            Policy Weights (top 20)
          </div>
          {weights.length === 0 && !wLoading && (
            <div style={{ fontSize: 11, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>No weights in Redis</div>
          )}
          {weights.map(([name, w]) => (
            <WeightBar key={name} name={name} weight={w} />
          ))}
        </div>

        {/* Action log */}
        <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
          <div style={{ display: "grid", gridTemplateColumns: "130px 100px 1fr 70px 60px", padding: "4px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
            {["Time", "Regime", "Action", "Reward", "Episode"].map((h) => (
              <span key={h} style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                {h}
              </span>
            ))}
          </div>
          <div style={{ flex: 1, overflowY: "auto" }}>
            {actions.map((a, i) => (
              <div
                key={i}
                style={{ display: "grid", gridTemplateColumns: "130px 100px 1fr 70px 60px", padding: "3px 12px", borderBottom: "1px solid #1e1e28", alignItems: "center" }}
              >
                <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E" }}>{tsLabel(a.ts)}</span>
                <span style={{ fontSize: 10, fontFamily: "Inter, sans-serif", color: "#e0e0e0" }}>{a.regime}</span>
                <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {JSON.stringify(a.action_json)}
                </span>
                <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: a.reward != null && a.reward > 0 ? "#2E7D32" : a.reward != null && a.reward < 0 ? "#C62828" : "#9E9E9E" }}>
                  {a.reward != null ? a.reward.toFixed(4) : "—"}
                </span>
                <span style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color: "#9E9E9E" }}>{a.episode ?? "—"}</span>
              </div>
            ))}
            {actions.length === 0 && !aLoading && (
              <div style={{ padding: 20, textAlign: "center", color: "#9E9E9E", fontSize: 12, fontFamily: "Inter, sans-serif" }}>
                No RL actions yet
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
