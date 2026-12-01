"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { fetchHealth, fetchKafkaLag, type HealthStatus, type KafkaLag } from "@/lib/api";

const SERVICE_ICONS: Record<string, string> = {
  clickhouse: "⬡",
  postgres: "🐘",
  redis: "⚡",
  kafka: "📨",
};

function statusColor(s: string): string {
  if (s === "ok") return "#2E7D32";
  if (s?.startsWith("error")) return "#C62828";
  return "#9C7A3A";
}

function HealthCard({ name, status }: { name: string; status: string }) {
  const color = statusColor(status);
  const icon = SERVICE_ICONS[name] ?? "●";
  return (
    <div style={{
      flex: 1,
      minWidth: 140,
      background: "#181820",
      border: `1px solid ${color}44`,
      borderRadius: 4,
      padding: "10px 14px",
    }}>
      <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
        <span style={{ fontSize: 16 }}>{icon}</span>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#e0e0e0", fontWeight: 500, textTransform: "capitalize" }}>{name}</span>
        <div style={{ flex: 1 }} />
        <div style={{ width: 8, height: 8, borderRadius: "50%", background: color }} />
      </div>
      <div style={{ fontSize: 10, fontFamily: "Roboto Mono, monospace", color, lineHeight: 1.4, wordBreak: "break-word" }}>
        {status}
      </div>
    </div>
  );
}

export default function InfraHealth() {
  const { data: healthData, isLoading: hLoading, isError: hError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });

  const { data: lagData, isLoading: lLoading, isError: lError } = useQuery({
    queryKey: ["kafka/lag"],
    queryFn: fetchKafkaLag,
    refetchInterval: 30_000,
  });

  const services = useMemo(() => {
    if (!healthData || typeof healthData !== "object") return [];
    const h = healthData as HealthStatus;
    return [
      { name: "clickhouse", status: h.clickhouse ?? "unknown" },
      { name: "postgres", status: h.postgres ?? "unknown" },
      { name: "redis", status: h.redis ?? "unknown" },
      { name: "kafka", status: h.kafka ?? "unknown" },
    ];
  }, [healthData]);

  const lagRows = useMemo(() => {
    if (!lagData || !Array.isArray(lagData)) return [];
    return (lagData as KafkaLag[]).map((l) => ({
      group: l.group,
      topic: l.topic,
      partition: l.partition,
      offset: l.offset,
    }));
  }, [lagData]);

  const lagColDefs = useMemo<ColDef[]>(() => [
    { field: "group", headerName: "Consumer Group", flex: 1 },
    { field: "topic", headerName: "Topic", flex: 1 },
    { field: "partition", headerName: "Partition", width: 90, type: "rightAligned" },
    {
      field: "offset",
      headerName: "Lag",
      width: 90,
      type: "rightAligned",
      cellStyle: (p) => ({ color: p.data.offset > 100 ? "#C62828" : p.data.offset > 10 ? "#9C7A3A" : "#2E7D32" }),
    },
  ], []);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, padding: 12, gap: 16 }}>
      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Infrastructure Health
        </span>
        {(hLoading || lLoading) && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Polling…</span>}
        {(hError || lError) && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
      </div>

      {/* Service health cards */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {services.map((s) => <HealthCard key={s.name} name={s.name} status={s.status} />)}
        {services.length === 0 && !hLoading && (
          <div style={{ color: "#9E9E9E", fontSize: 12, fontFamily: "Inter, sans-serif" }}>No health data</div>
        )}
      </div>

      {/* Kafka lag table */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 200 }}>
        <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", textTransform: "uppercase", letterSpacing: "0.07em", marginBottom: 6 }}>
          Kafka Consumer Lag
          <span style={{ marginLeft: 8 }}>{lagRows.length} partitions</span>
        </div>
        <div className="ag-theme-balham-dark" style={{ flex: 1, minHeight: 0, fontFamily: "Roboto Mono, monospace" }}>
          <AgGridReact
            rowData={lagRows}
            columnDefs={lagColDefs}
            rowHeight={24}
            headerHeight={28}
            defaultColDef={{ resizable: true, sortable: true }}
            animateRows={false}
          />
        </div>
      </div>
    </div>
  );
}
