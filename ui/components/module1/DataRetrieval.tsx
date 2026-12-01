"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { useState, useCallback } from "react";
import {
  fetchDataSources,
  fetchCollectionStats,
  fetchCollectionJobs,
  patchDataSourceActive,
  triggerCollectionRun,
  DataSource,
} from "../../lib/api";

// --- Tokens ---
const C = {
  canvas:  "#121216",
  surface: "#181820",
  border:  "#262632",
  text:    "#e0e0e0",
  muted:   "#9E9E9E",
  green:   "#2E7D32",
  amber:   "#9C7A3A",
  red:     "#C62828",
  accent:  "#3D6A9E",
};

const mono: React.CSSProperties = { fontFamily: "Roboto Mono, monospace", fontSize: 11 };

function coverageColor(pct: number) {
  if (pct >= 90) return C.green;
  if (pct >= 50) return C.amber;
  return C.red;
}

// ---------------------------------------------------------------------------
// Panel 1 — Source Registry
// ---------------------------------------------------------------------------

function SourceRegistry() {
  const qc = useQueryClient();
  const { data: sources = [], isLoading } = useQuery({
    queryKey: ["data-sources"],
    queryFn: fetchDataSources,
    refetchInterval: 60_000,
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      patchDataSourceActive(id, is_active),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-sources"] }),
  });

  const colDefs: ColDef[] = [
    { field: "name", headerName: "Name", width: 120, pinned: "left" },
    { field: "provider", headerName: "Provider", width: 110 },
    { field: "rate_limit", headerName: "Rate Limit", width: 110 },
    {
      field: "is_active",
      headerName: "Active",
      width: 100,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      cellRenderer: (p: any) => {
        const src = p.data as DataSource;
        return (
          <button
            onClick={() => toggleMutation.mutate({ id: src.id, is_active: !src.is_active })}
            style={{
              background: src.is_active ? C.green : C.muted,
              color: "#fff",
              border: "none",
              borderRadius: 3,
              padding: "2px 8px",
              cursor: "pointer",
              ...mono,
            }}
          >
            {src.is_active ? "ON" : "OFF"}
          </button>
        );
      },
    },
    {
      field: "api_key_masked",
      headerName: "API Key",
      width: 130,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => p.value ?? "—",
    },
    {
      field: "config",
      headerName: "Config",
      flex: 1,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => JSON.stringify(p.value).slice(0, 60),
    },
    {
      field: "updated_at",
      headerName: "Updated",
      width: 160,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => new Date(p.value).toLocaleString(),
    },
  ];

  return (
    <section style={{ marginBottom: 24 }}>
      <h3 style={{ color: C.text, ...mono, margin: "0 0 8px", fontSize: 12 }}>
        SOURCE REGISTRY
      </h3>
      <div
        className="ag-theme-balham-dark"
        style={{ height: 180, width: "100%", border: `1px solid ${C.border}` }}
      >
        {!isLoading && (
          <AgGridReact
            rowData={sources}
            columnDefs={colDefs}
            defaultColDef={{ sortable: true, resizable: true }}
            headerHeight={28}
            rowHeight={28}
          />
        )}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Panel 2 — Coverage Statistics
// ---------------------------------------------------------------------------

function groupLabel(uii: string): string {
  const [ac, country] = uii.split(".");
  if (ac === "EQ" && country === "IN") return "India EQ";
  if (ac === "EQ" && country === "US") return "US EQ";
  if (ac === "CR") return "Crypto";
  if (ac === "FO" && country === "IN") return "India FO";
  return "Other";
}

interface GroupBar {
  group: string;
  "1d": number;
  "1h": number;
  "15m": number;
}

function CollectionStats() {
  const { data: stats = [], isLoading } = useQuery({
    queryKey: ["collection-stats"],
    queryFn: fetchCollectionStats,
    refetchInterval: 30_000,
  });

  // KPI tiles
  const uniqueUiis = new Set(stats.map((s) => s.uii)).size;
  const covered90 = [...new Set(
    stats.filter((s) => s.success_rate >= 90).map((s) => s.uii)
  )].length;
  const totalGaps = stats.reduce((acc, s) => acc + s.gap_count, 0);
  const lastFetched = stats
    .filter((s) => s.last_fetched_at)
    .map((s) => new Date(s.last_fetched_at!).getTime())
    .sort((a, b) => b - a)[0];

  // Group bar chart data
  const groupMap: Record<string, Record<string, number>> = {};
  for (const s of stats) {
    const g = groupLabel(s.uii);
    if (!groupMap[g]) groupMap[g] = { "1d": 0, "1h": 0, "15m": 0, count: 0 };
    if (["1d", "1h", "15m"].includes(s.timeframe)) {
      groupMap[g][s.timeframe] = (groupMap[g][s.timeframe] ?? 0) + s.success_rate;
      groupMap[g].count = (groupMap[g].count ?? 0) + 1;
    }
  }
  const barData: GroupBar[] = Object.entries(groupMap).map(([group, v]) => ({
    group,
    "1d":  Math.round((v["1d"] ?? 0) / Math.max(1, v.count / 3)),
    "1h":  Math.round((v["1h"] ?? 0) / Math.max(1, v.count / 3)),
    "15m": Math.round((v["15m"] ?? 0) / Math.max(1, v.count / 3)),
  }));

  // Per-UII AG Grid
  const colDefs: ColDef[] = [
    { field: "uii", headerName: "UII", width: 160, pinned: "left" },
    { field: "timeframe", headerName: "TF", width: 70 },
    { field: "source_name", headerName: "Source", width: 100 },
    {
      field: "last_fetched_at",
      headerName: "Last Fetch",
      width: 160,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => p.value ? new Date(p.value).toLocaleString() : "—",
    },
    { field: "total_rows", headerName: "Rows", width: 90 },
    { field: "gap_count", headerName: "Gaps", width: 80 },
    {
      field: "success_rate",
      headerName: "Coverage %",
      width: 110,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      cellStyle: (p: any) => ({ color: coverageColor(p.value), fontWeight: "bold" }),
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => `${Number(p.value).toFixed(1)}%`,
    },
  ];

  const kpiStyle: React.CSSProperties = {
    background: C.surface,
    border: `1px solid ${C.border}`,
    borderRadius: 4,
    padding: "8px 14px",
    flex: 1,
  };

  return (
    <section style={{ marginBottom: 24 }}>
      <h3 style={{ color: C.text, ...mono, margin: "0 0 8px", fontSize: 12 }}>
        COVERAGE STATISTICS
      </h3>

      {/* KPI tiles */}
      <div style={{ display: "flex", gap: 10, marginBottom: 14 }}>
        {[
          { label: "Total UIIs", value: uniqueUiis },
          { label: "Covered ≥90%", value: covered90 },
          { label: "Total Gaps", value: totalGaps },
          {
            label: "Last Fetched",
            value: lastFetched
              ? new Date(lastFetched).toLocaleTimeString()
              : "—",
          },
        ].map(({ label, value }) => (
          <div key={label} style={kpiStyle}>
            <div style={{ color: C.muted, fontSize: 10, ...mono }}>{label}</div>
            <div style={{ color: C.text, fontSize: 20, fontWeight: "bold", ...mono }}>
              {value}
            </div>
          </div>
        ))}
      </div>

      {/* Group bar chart */}
      {!isLoading && barData.length > 0 && (
        <div style={{ height: 180, marginBottom: 14 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={barData}
              layout="vertical"
              margin={{ top: 0, right: 20, left: 70, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={C.border} />
              <XAxis type="number" domain={[0, 100]} tick={{ fill: C.muted, fontSize: 10 }} />
              <YAxis
                dataKey="group"
                type="category"
                tick={{ fill: C.text, fontSize: 10, fontFamily: "Roboto Mono" }}
                width={68}
              />
              <Tooltip
                contentStyle={{ background: C.surface, border: `1px solid ${C.border}`, fontSize: 11 }}
                formatter={(v: number) => `${v}%`}
              />
              <Legend wrapperStyle={{ fontSize: 10, color: C.muted }} />
              {(["1d", "1h", "15m"] as const).map((tf, i) => (
                <Bar key={tf} dataKey={tf} name={tf} barSize={12}>
                  {barData.map((entry) => (
                    <Cell
                      key={`${entry.group}-${tf}`}
                      fill={coverageColor(entry[tf])}
                      opacity={i === 0 ? 1 : i === 1 ? 0.75 : 0.5}
                    />
                  ))}
                </Bar>
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Per-UII grid */}
      <div
        className="ag-theme-balham-dark"
        style={{ height: 240, width: "100%", border: `1px solid ${C.border}` }}
      >
        {!isLoading && (
          <AgGridReact
            rowData={stats}
            columnDefs={colDefs}
            defaultColDef={{ sortable: true, resizable: true }}
            headerHeight={28}
            rowHeight={26}
          />
        )}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Panel 3 — Job History
// ---------------------------------------------------------------------------

function JobHistory() {
  const qc = useQueryClient();
  const { data: jobs = [], isLoading } = useQuery({
    queryKey: ["collection-jobs"],
    queryFn: () => fetchCollectionJobs(100),
    refetchInterval: 15_000,
  });

  const [modal, setModal] = useState(false);
  const [runUii, setRunUii] = useState("EQ.US.AAPL");
  const [runTf, setRunTf] = useState("1d");
  const [runSrc, setRunSrc] = useState("yfinance");
  const [toast, setToast] = useState<string | null>(null);

  const runMutation = useMutation({
    mutationFn: () => triggerCollectionRun(runUii, runTf, runSrc),
    onSuccess: () => {
      setModal(false);
      setToast(`Queued: ${runUii} ${runTf}`);
      setTimeout(() => setToast(null), 4000);
      setTimeout(() => qc.invalidateQueries({ queryKey: ["collection-jobs"] }), 2000);
    },
    onError: (e) => setToast(`Error: ${e.message}`),
  });

  const statusCell = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (p: any) => (
      <span
        style={{
          color:
            p.value === "success"
              ? C.green
              : p.value === "error"
              ? C.red
              : C.muted,
          fontWeight: "bold",
        }}
      >
        {p.value}
      </span>
    ),
    []
  );

  const colDefs: ColDef[] = [
    { field: "id", headerName: "ID", width: 72 },
    { field: "source_name", headerName: "Source", width: 100 },
    { field: "uii", headerName: "UII", width: 160 },
    { field: "timeframe", headerName: "TF", width: 70 },
    { field: "status", headerName: "Status", width: 90, cellRenderer: statusCell },
    { field: "rows_fetched", headerName: "Fetched", width: 90 },
    { field: "rows_written", headerName: "Written", width: 90 },
    {
      field: "duration_ms",
      headerName: "ms",
      width: 80,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => (p.value != null ? `${p.value}` : "—"),
    },
    {
      field: "started_at",
      headerName: "Started",
      width: 160,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => new Date(p.value).toLocaleString(),
    },
    {
      field: "error_msg",
      headerName: "Error",
      flex: 1,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      valueFormatter: (p: any) => p.value ?? "",
    },
  ];

  return (
    <section>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
        <h3 style={{ color: C.text, ...mono, margin: 0, fontSize: 12 }}>JOB HISTORY</h3>
        <button
          onClick={() => setModal(true)}
          style={{
            background: C.accent,
            color: "#fff",
            border: "none",
            borderRadius: 3,
            padding: "3px 12px",
            cursor: "pointer",
            ...mono,
          }}
        >
          Run Now
        </button>
      </div>

      <div
        className="ag-theme-balham-dark"
        style={{ height: 320, width: "100%", border: `1px solid ${C.border}` }}
      >
        {!isLoading && (
          <AgGridReact
            rowData={jobs}
            columnDefs={colDefs}
            defaultColDef={{ sortable: true, resizable: true }}
            headerHeight={28}
            rowHeight={26}
          />
        )}
      </div>

      {/* Run Now modal */}
      {modal && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
          }}
        >
          <div
            style={{
              background: C.surface,
              border: `1px solid ${C.border}`,
              borderRadius: 6,
              padding: 24,
              width: 340,
            }}
          >
            <h4 style={{ color: C.text, ...mono, margin: "0 0 16px", fontSize: 13 }}>
              Manual Collection Run
            </h4>
            <label style={{ color: C.muted, fontSize: 10, ...mono }}>UII</label>
            <input
              value={runUii}
              onChange={(e) => setRunUii(e.target.value)}
              style={{
                display: "block",
                width: "100%",
                background: C.canvas,
                color: C.text,
                border: `1px solid ${C.border}`,
                borderRadius: 3,
                padding: "4px 8px",
                ...mono,
                marginBottom: 10,
                boxSizing: "border-box",
              }}
            />
            <label style={{ color: C.muted, fontSize: 10, ...mono }}>Timeframe</label>
            <select
              value={runTf}
              onChange={(e) => setRunTf(e.target.value)}
              style={{
                display: "block",
                width: "100%",
                background: C.canvas,
                color: C.text,
                border: `1px solid ${C.border}`,
                borderRadius: 3,
                padding: "4px 8px",
                ...mono,
                marginBottom: 10,
                boxSizing: "border-box",
              }}
            >
              <option value="1d">1d</option>
              <option value="1h">1h</option>
              <option value="15m">15m</option>
            </select>
            <label style={{ color: C.muted, fontSize: 10, ...mono }}>Source</label>
            <select
              value={runSrc}
              onChange={(e) => setRunSrc(e.target.value)}
              style={{
                display: "block",
                width: "100%",
                background: C.canvas,
                color: C.text,
                border: `1px solid ${C.border}`,
                borderRadius: 3,
                padding: "4px 8px",
                ...mono,
                marginBottom: 16,
                boxSizing: "border-box",
              }}
            >
              <option value="yfinance">yfinance</option>
              <option value="nsepy">nsepy</option>
            </select>
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button
                onClick={() => setModal(false)}
                style={{
                  background: "none",
                  color: C.muted,
                  border: `1px solid ${C.border}`,
                  borderRadius: 3,
                  padding: "4px 14px",
                  cursor: "pointer",
                  ...mono,
                }}
              >
                Cancel
              </button>
              <button
                onClick={() => runMutation.mutate()}
                disabled={runMutation.isPending}
                style={{
                  background: C.accent,
                  color: "#fff",
                  border: "none",
                  borderRadius: 3,
                  padding: "4px 14px",
                  cursor: "pointer",
                  ...mono,
                }}
              >
                {runMutation.isPending ? "Sending…" : "Run"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div
          style={{
            position: "fixed",
            bottom: 24,
            right: 24,
            background: C.surface,
            border: `1px solid ${C.border}`,
            borderRadius: 4,
            padding: "8px 16px",
            color: C.text,
            ...mono,
            zIndex: 2000,
          }}
        >
          {toast}
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// DataRetrieval — 3-panel page component
// ---------------------------------------------------------------------------

export default function DataRetrieval() {
  return (
    <div
      style={{
        background: C.canvas,
        color: C.text,
        height: "100%",
        overflowY: "auto",
        padding: "16px 20px",
        boxSizing: "border-box",
      }}
    >
      <SourceRegistry />
      <CollectionStats />
      <JobHistory />
    </div>
  );
}
