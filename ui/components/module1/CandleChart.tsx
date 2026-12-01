"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { fetchCandles, type Candle } from "@/lib/api";
import { useStore } from "@/lib/store";
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
} from "lightweight-charts";

const TIMEFRAMES = ["1d", "1h", "15m"] as const;
type TF = (typeof TIMEFRAMES)[number];

const TF_DAYS: Record<TF, number> = { "1d": 365, "1h": 14, "15m": 3 };

function fmt(n: number | null | undefined): string {
  if (n == null) return "—";
  return n.toFixed(4);
}

export default function CandleChart() {
  const { selectedUii } = useStore();
  const [timeframe, setTimeframe] = useState<TF>("1d");
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const sma50Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const sma200Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const volRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["candles", selectedUii, timeframe],
    queryFn: () => fetchCandles(selectedUii!, TF_DAYS[timeframe], timeframe),
    enabled: !!selectedUii,
    refetchInterval: 30_000,
  });

  // Init chart once
  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, {
      layout: { background: { color: "#121216" }, textColor: "#9E9E9E" },
      grid: { vertLines: { color: "#1e1e28" }, horzLines: { color: "#1e1e28" } },
      crosshair: { mode: 1 },
      rightPriceScale: { borderColor: "#262632" },
      timeScale: { borderColor: "#262632", timeVisible: true },
      width: containerRef.current.clientWidth,
      height: containerRef.current.clientHeight,
    });
    chartRef.current = chart;

    candleRef.current = chart.addSeries(CandlestickSeries, {
      upColor: "#2E7D32",
      downColor: "#C62828",
      borderUpColor: "#2E7D32",
      borderDownColor: "#C62828",
      wickUpColor: "#2E7D32",
      wickDownColor: "#C62828",
    });

    sma50Ref.current = chart.addSeries(LineSeries, {
      color: "#3D6A9E",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    sma200Ref.current = chart.addSeries(LineSeries, {
      color: "#9C7A3A",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    volRef.current = chart.addSeries(HistogramSeries, {
      color: "#3D6A9E",
      priceFormat: { type: "volume" },
      priceScaleId: "vol",
    });
    chart.priceScale("vol").applyOptions({
      scaleMargins: { top: 0.75, bottom: 0 },
    });

    const ro = new ResizeObserver(() => {
      if (containerRef.current) {
        chart.applyOptions({
          width: containerRef.current.clientWidth,
          height: containerRef.current.clientHeight,
        });
      }
    });
    if (containerRef.current) ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  // Feed data into chart
  useEffect(() => {
    if (!data || !Array.isArray(data) || !candleRef.current) return;
    const sorted = [...data]
      .sort((a, b) => a.time - b.time)
      .filter((c, i, arr) => i === 0 || c.time !== arr[i - 1].time);
    const candles = sorted.map((c: Candle) => ({
      time: c.time as unknown as import("lightweight-charts").Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    const vols = sorted.map((c: Candle) => ({
      time: c.time as unknown as import("lightweight-charts").Time,
      value: c.volume,
      color: c.close >= c.open ? "#2E7D3266" : "#C6282866",
    }));
    candleRef.current.setData(candles);
    volRef.current?.setData(vols);
    // SMA lines — will be empty until indicators endpoint feeds them
    sma50Ref.current?.setData([]);
    sma200Ref.current?.setData([]);
  }, [data]);

  // WebSocket live tick
  useEffect(() => {
    if (!selectedUii) return;
    const base = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001").replace(/^http/, "ws");
    const ws = new WebSocket(`${base}/ws/candles/${encodeURIComponent(selectedUii)}?timeframe=${timeframe}`);
    wsRef.current = ws;
    ws.onmessage = (ev) => {
      try {
        const tick = JSON.parse(ev.data);
        if (tick.time && candleRef.current) {
          candleRef.current.update({
            time: tick.time as unknown as import("lightweight-charts").Time,
            open: tick.open,
            high: tick.high,
            low: tick.low,
            close: tick.close,
          });
        }
      } catch {}
    };
    return () => {
      ws.close();
    };
  }, [selectedUii, timeframe]);

  if (!selectedUii) {
    return (
      <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", color: "#9E9E9E", fontFamily: "Inter, sans-serif", fontSize: 13 }}>
        Select an instrument to view chart
      </div>
    );
  }

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", background: "#121216", minWidth: 0 }}>
      {/* Toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontFamily: "Roboto Mono, monospace", fontSize: 13, color: "#e0e0e0", fontWeight: 500 }}>
          {selectedUii}
        </span>
        <div style={{ flex: 1 }} />
        {isLoading && <span style={{ fontSize: 11, color: "#9E9E9E" }}>Loading…</span>}
        {isError && <span style={{ fontSize: 11, color: "#C62828" }}>Data error</span>}
        <div style={{ display: "flex", gap: 2 }}>
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf}
              onClick={() => setTimeframe(tf)}
              style={{
                height: 22,
                padding: "0 8px",
                fontSize: 11,
                fontFamily: "Inter, sans-serif",
                border: "1px solid #262632",
                borderRadius: 3,
                cursor: "pointer",
                background: timeframe === tf ? "#1B365D" : "transparent",
                color: timeframe === tf ? "#ffffff" : "#9E9E9E",
              }}
            >
              {tf}
            </button>
          ))}
        </div>
      </div>

      {/* Legend */}
      <div style={{ display: "flex", gap: 12, padding: "4px 12px", borderBottom: "1px solid #262632", flexShrink: 0 }}>
        <span style={{ fontSize: 10, color: "#3D6A9E", fontFamily: "Inter, sans-serif" }}>■ SMA50</span>
        <span style={{ fontSize: 10, color: "#9C7A3A", fontFamily: "Inter, sans-serif" }}>■ SMA200</span>
        <span style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif" }}>█ Volume</span>
      </div>

      {/* Chart container */}
      <div ref={containerRef} style={{ flex: 1, minHeight: 0, minWidth: 0 }} />
    </div>
  );
}
