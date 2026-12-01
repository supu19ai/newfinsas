"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { fetchBacktestResults, type BacktestResult } from "@/lib/api";

function pct(v: number | null | undefined): string {
  if (v == null) return "—";
  return (v * 100).toFixed(1) + "%";
}
function num(v: number | null | undefined, d = 2): string {
  if (v == null) return "—";
  return v.toFixed(d);
}
function dateStr(s: string | null | undefined): string {
  if (!s) return "—";
  return s.slice(0, 10);
}

export default function StrategyCatalog() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["backtest/results"],
    queryFn: fetchBacktestResults,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  const rows = useMemo(() => {
    if (!data || !Array.isArray(data)) return [];
    return (data as BacktestResult[]).map((r) => ({
      strategy: r.strategy,
      uii: r.uii,
      total_return: pct(r.total_return),
      sharpe: num(r.sharpe_ratio),
      sortino: num(r.sortino_ratio),
      calmar: num(r.calmar_ratio),
      max_dd: pct(r.max_drawdown),
      win_rate: pct(r.win_rate),
      trades: r.num_trades ?? "—",
      run_at: dateStr(r.run_at),
      _ret_raw: r.total_return,
      _dd_raw: r.max_drawdown,
    }));
  }, [data]);

  const colDefs = useMemo<ColDef[]>(() => [
    { field: "strategy", headerName: "Strategy", width: 160, pinned: "left" },
    { field: "uii", headerName: "UII", width: 130 },
    {
      field: "total_return",
      headerName: "Return",
      width: 90,
      type: "rightAligned",
      cellStyle: (p) => ({ color: p.data._ret_raw >= 0 ? "#2E7D32" : "#C62828" }),
    },
    { field: "sharpe", headerName: "Sharpe", width: 80, type: "rightAligned" },
    { field: "sortino", headerName: "Sortino", width: 80, type: "rightAligned" },
    { field: "calmar", headerName: "Calmar", width: 80, type: "rightAligned" },
    {
      field: "max_dd",
      headerName: "Max DD",
      width: 85,
      type: "rightAligned",
      cellStyle: () => ({ color: "#C62828" }),
    },
    { field: "win_rate", headerName: "Win%", width: 75, type: "rightAligned" },
    { field: "trades", headerName: "Trades", width: 75, type: "rightAligned" },
    { field: "run_at", headerName: "Run At", width: 100 },
  ], []);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Strategy Universe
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
