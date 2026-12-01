"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useCallback } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { fetchStrategyRegistry, patchStrategyState, type StrategyRegistry } from "@/lib/api";

function ToggleCell(params: ICellRendererParams) {
  const qc = useQueryClient();
  const strategy = params.data?.strategy as string;
  const state = params.data?._state_raw as string;
  const isActive = state === "ACTIVE";

  const toggle = useCallback(async () => {
    const next = isActive ? "INACTIVE" : "ACTIVE";
    try {
      await patchStrategyState(strategy, next);
      qc.invalidateQueries({ queryKey: ["strategy/registry"] });
    } catch (e) {
      console.error("toggle failed", e);
    }
  }, [strategy, isActive, qc]);

  return (
    <button
      onClick={toggle}
      style={{
        height: 18,
        padding: "0 8px",
        fontSize: 10,
        fontFamily: "Inter, sans-serif",
        borderRadius: 2,
        border: `1px solid ${isActive ? "#2E7D32" : "#262632"}`,
        cursor: "pointer",
        background: isActive ? "#2E7D3233" : "transparent",
        color: isActive ? "#2E7D32" : "#9E9E9E",
      }}
    >
      {isActive ? "ACTIVE" : "INACTIVE"}
    </button>
  );
}

function dateStr(s: string | null | undefined): string {
  if (!s) return "—";
  return s.slice(0, 10);
}
function num(v: number | null | undefined, d = 3): string {
  if (v == null) return "—";
  return v.toFixed(d);
}

export default function StrategyRegistryTable() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["strategy/registry"],
    queryFn: fetchStrategyRegistry,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });

  const rows = useMemo(() => {
    if (!data || !Array.isArray(data)) return [];
    return (data as StrategyRegistry[]).map((r) => ({
      strategy: r.strategy,
      state: r.state,
      weight: num(r.weight),
      suitable: (r.suitable_regimes ?? []).join(", ") || "—",
      unsuitable: (r.unsuitable_regimes ?? []).join(", ") || "—",
      updated: dateStr(r.updated_at),
      _state_raw: r.state,
    }));
  }, [data]);

  const colDefs = useMemo<ColDef[]>(() => [
    { field: "strategy", headerName: "Strategy", flex: 1, pinned: "left", minWidth: 160 },
    {
      field: "state",
      headerName: "State",
      width: 110,
      cellRenderer: ToggleCell,
    },
    { field: "weight", headerName: "Weight", width: 80, type: "rightAligned" },
    { field: "suitable", headerName: "Suitable Regimes", flex: 1, minWidth: 160 },
    { field: "unsuitable", headerName: "Unsuitable Regimes", flex: 1, minWidth: 160 },
    { field: "updated", headerName: "Updated", width: 100 },
  ], []);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Strategy Registry
        </span>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Loading…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
        <span style={{ fontSize: 10, color: "#9E9E9E" }}>{rows.length} strategies</span>
      </div>
      <div className="ag-theme-balham-dark" style={{ flex: 1, minHeight: 0, fontFamily: "Roboto Mono, monospace" }}>
        <AgGridReact
          rowData={rows}
          columnDefs={colDefs}
          rowHeight={28}
          headerHeight={28}
          defaultColDef={{ resizable: true, sortable: true }}
          animateRows={false}
        />
      </div>
    </div>
  );
}
