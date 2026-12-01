"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  Cell,
} from "recharts";
import { fetchAttributionLatest } from "@/lib/api";

const COLORS = ["#3D6A9E", "#5C8A5E", "#9C7A3A", "#8A5C8A", "#6A8A9C", "#9C5C5C"];

export default function Attribution() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["attribution/latest"],
    queryFn: fetchAttributionLatest,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  const chartData = useMemo(() => {
    if (!data) return [];
    if (Array.isArray(data)) return data as Array<Record<string, unknown>>;
    return [data] as Array<Record<string, unknown>>;
  }, [data]);

  const strategies = useMemo(() => {
    if (chartData.length === 0) return [];
    const keys = Object.keys(chartData[0]).filter((k) => k !== "uii" && k !== "date");
    return keys;
  }, [chartData]);

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E", textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Brinson-Fachler Attribution
        </span>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Loading…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Error</span>}
      </div>

      <div style={{ flex: 1, padding: 12, minHeight: 0 }}>
        {chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
              <XAxis
                dataKey="uii"
                tick={{ fill: "#9E9E9E", fontSize: 10, fontFamily: "Roboto Mono, monospace" }}
                axisLine={{ stroke: "#262632" }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: "#9E9E9E", fontSize: 10 }}
                axisLine={{ stroke: "#262632" }}
                tickLine={false}
                tickFormatter={(v) => (v * 100).toFixed(1) + "%"}
                width={48}
              />
              <Tooltip
                contentStyle={{ background: "#181820", border: "1px solid #262632", fontSize: 11, fontFamily: "Roboto Mono, monospace" }}
                formatter={(v: number) => [(v * 100).toFixed(2) + "%"]}
              />
              <Legend wrapperStyle={{ fontSize: 10, fontFamily: "Inter, sans-serif" }} />
              {strategies.map((s, i) => (
                <Bar key={s} dataKey={s} stackId="a" fill={COLORS[i % COLORS.length]} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "#9E9E9E", fontFamily: "Inter, sans-serif", fontSize: 13 }}>
            {isLoading ? "Loading attribution data…" : "No attribution data available"}
          </div>
        )}
      </div>
    </div>
  );
}
