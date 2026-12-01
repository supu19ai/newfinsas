"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useCallback } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { fetchIndicators, type Indicator } from "@/lib/api";
import { useStore } from "@/lib/store";

function fmt(v: number | null | undefined, dec = 4): string {
  if (v == null) return "—";
  return v.toFixed(dec);
}

function dateStr(ts: number): string {
  return new Date(ts * 1000).toISOString().slice(0, 10);
}

function sigCell(v: number | null): string {
  if (v == null) return "—";
  if (v > 0) return "▲ BUY";
  if (v < 0) return "▼ SELL";
  return "FLAT";
}

export default function TechTable() {
  const { selectedUii } = useStore();
  const gridRef = useRef<AgGridReact>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["indicators", selectedUii],
    queryFn: () => fetchIndicators(selectedUii!),
    enabled: !!selectedUii,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  const rows = useMemo(() => {
    if (!data || !Array.isArray(data)) return [];
    return (data as Indicator[]).map((r) => ({
      date: dateStr(r.ts),
      close: fmt(r.close, 2),
      sma50: fmt(r.sma50, 2),
      sma200: fmt(r.sma200, 2),
      xsig: sigCell(r.sma_cross_signal),
      bbu: fmt(r.bb_upper, 2),
      bbl: fmt(r.bb_lower, 2),
      bbw: fmt(r.bb_width, 4),
      bbz: fmt(r.bb_z_score, 2),
      _xsig_raw: r.sma_cross_signal,
    }));
  }, [data]);

  const colDefs = useMemo<ColDef[]>(() => [
    { field: "date", headerName: "Date", width: 100, pinned: "left" },
    { field: "close", headerName: "Close", width: 90, type: "rightAligned" },
    { field: "sma50", headerName: "SMA50", width: 90, type: "rightAligned" },
    { field: "sma200", headerName: "SMA200", width: 90, type: "rightAligned" },
    {
      field: "xsig",
      headerName: "X-Sig",
      width: 90,
      cellStyle: (p) => {
        const v = p.data._xsig_raw;
        if (v > 0) return { color: "#2E7D32" };
        if (v < 0) return { color: "#C62828" };
        return { color: "#9E9E9E" };
      },
    },
    { field: "bbu", headerName: "BB Upper", width: 95, type: "rightAligned" },
    { field: "bbl", headerName: "BB Lower", width: 95, type: "rightAligned" },
    { field: "bbw", headerName: "BB Width", width: 90, type: "rightAligned" },
    { field: "bbz", headerName: "BB Z", width: 80, type: "rightAligned" },
  ], []);

  if (!selectedUii) {
    return (
      <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "#9E9E9E", fontFamily: "Inter, sans-serif", fontSize: 13 }}>
        Select an instrument to view indicators
      </div>
    );
  }

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontFamily: "Roboto Mono, monospace", fontSize: 12, color: "#e0e0e0" }}>{selectedUii} — Technical Indicators</span>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Loading…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
        <span style={{ fontSize: 10, color: "#9E9E9E" }}>{rows.length} rows</span>
      </div>
      <div className="ag-theme-balham-dark" style={{ flex: 1, minHeight: 0, fontFamily: "Roboto Mono, monospace" }}>
        <AgGridReact
          ref={gridRef}
          rowData={rows}
          columnDefs={colDefs}
          rowHeight={24}
          headerHeight={28}
          defaultColDef={{ resizable: true, sortable: true }}
          enableCellChangeFlash
          animateRows={false}
          suppressMovableColumns
        />
      </div>
    </div>
  );
}
