"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { fetchPositions, type Position } from "@/lib/api";

function fmt(v: number | null | undefined, d = 2): string {
  if (v == null) return "—";
  return v.toFixed(d);
}
function dateStr(ts: string | null | undefined): string {
  if (!ts) return "—";
  return ts.slice(0, 16).replace("T", " ");
}
function sideLabel(signal: number): string {
  if (signal > 0) return "LONG";
  if (signal < 0) return "SHORT";
  return "FLAT";
}

export default function PositionsTable() {
  const [tab, setTab] = useState<"open" | "closed">("open");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["positions"],
    queryFn: fetchPositions,
    refetchInterval: 10_000,
    staleTime: 5_000,
  });

  const rows = useMemo(() => {
    if (!data || !Array.isArray(data)) return [];
    const all = data as Position[];
    const filtered = tab === "open" ? all.filter((p) => p.is_open) : all.filter((p) => !p.is_open);
    return filtered.map((p) => {
      const pnl = p.pnl_net ?? p.pnl_gross;
      const side = sideLabel(p.signal);
      return {
        uii: p.uii,
        strategy: p.strategy,
        side,
        qty: fmt(p.qty, 4),
        entry: fmt(p.avg_price, 4),
        pnl: fmt(pnl, 2),
        open_at: dateStr(p.ts_open),
        close_at: dateStr(p.ts_close),
        _pnl_raw: pnl,
        _side_raw: side,
      };
    });
  }, [data, tab]);

  const colDefs = useMemo<ColDef[]>(() => [
    { field: "uii", headerName: "UII", width: 140, pinned: "left" },
    { field: "strategy", headerName: "Strategy", width: 140 },
    {
      field: "side",
      headerName: "Side",
      width: 65,
      cellStyle: (p) => ({ color: p.data._side_raw === "LONG" ? "#2E7D32" : "#C62828" }),
    },
    { field: "qty", headerName: "Qty", width: 85, type: "rightAligned" },
    { field: "entry", headerName: "Entry", width: 90, type: "rightAligned" },
    {
      field: "pnl",
      headerName: "PnL",
      width: 90,
      type: "rightAligned",
      cellStyle: (p) => ({
        color: p.data._pnl_raw > 0 ? "#2E7D32" : p.data._pnl_raw < 0 ? "#C62828" : "#9E9E9E",
      }),
    },
    { field: "open_at", headerName: "Opened", width: 130 },
    { field: "close_at", headerName: "Closed", width: 130 },
  ], []);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <div style={{ display: "flex", gap: 1 }}>
          {(["open", "closed"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              style={{
                height: 22,
                padding: "0 10px",
                fontSize: 11,
                fontFamily: "Inter, sans-serif",
                border: "1px solid #262632",
                borderRadius: t === "open" ? "3px 0 0 3px" : "0 3px 3px 0",
                cursor: "pointer",
                background: tab === t ? "#1B365D" : "transparent",
                color: tab === t ? "#fff" : "#9E9E9E",
              }}
            >
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Polling…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
        <span style={{ fontSize: 10, color: "#9E9E9E" }}>{rows.length} positions</span>
      </div>
      <div className="ag-theme-balham-dark" style={{ flex: 1, minHeight: 0, fontFamily: "Roboto Mono, monospace" }}>
        <AgGridReact
          rowData={rows}
          columnDefs={colDefs}
          rowHeight={24}
          headerHeight={28}
          defaultColDef={{ resizable: true, sortable: true }}
          enableCellChangeFlash
          animateRows={false}
        />
      </div>
    </div>
  );
}
