"use client";

import { useState } from "react";

const SAMPLE_CODE = `"""
Alpha signal generator — SMA crossover + Bollinger Band breakout.
Reads from ClickHouse technical_candles; writes signals to alpha_signals.
"""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from clickhouse_driver import Client

CH = Client(host="localhost", port=19000)
LOOKBACK_DAYS = 90
SMA_FAST = 50
SMA_SLOW = 200
BB_PERIOD = 20
BB_STD = 2.0


def fetch_candles(uii: str, days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    rows = CH.execute(
        "SELECT ts, open, high, low, close, volume "
        "FROM default.technical_candles "
        "WHERE uii = %(uii)s AND timeframe = '1d' "
        "  AND ts >= now() - INTERVAL %(days)s DAY "
        "ORDER BY ts ASC",
        {"uii": uii, "days": days},
    )
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df.set_index("ts")


def compute_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sma_fast"] = df["close"].rolling(SMA_FAST).mean()
    df["sma_slow"] = df["close"].rolling(SMA_SLOW).mean()
    df["bb_mid"] = df["close"].rolling(BB_PERIOD).mean()
    df["bb_std"] = df["close"].rolling(BB_PERIOD).std()
    df["bb_upper"] = df["bb_mid"] + BB_STD * df["bb_std"]
    df["bb_lower"] = df["bb_mid"] - BB_STD * df["bb_std"]
    df["sma_signal"] = np.sign(df["sma_fast"] - df["sma_slow"])
    df["bb_signal"] = np.where(
        df["close"] > df["bb_upper"], 1,
        np.where(df["close"] < df["bb_lower"], -1, 0)
    )
    df["signal"] = np.sign(df["sma_signal"] + df["bb_signal"])
    return df.dropna()


def run(uiis: list[str]) -> None:
    for uii in uiis:
        df = fetch_candles(uii)
        result = compute_signals(df)
        latest = result.iloc[-1]
        print(
            f"{uii}: signal={latest['signal']:.0f} "
            f"sma={latest['sma_fast']:.4f}/{latest['sma_slow']:.4f}"
        )


if __name__ == "__main__":
    run(["EQ.US.AAPL", "EQ.US.MSFT", "FX.US.EURUSD"])
`;

type Token = { type: "keyword" | "string" | "comment" | "number" | "decorator" | "plain"; text: string };

function tokenize(line: string): Token[] {
  const tokens: Token[] = [];
  const kws = ["def", "class", "import", "from", "return", "if", "else", "elif", "for", "in", "not", "and", "or", "True", "False", "None", "as", "with", "while", "try", "except", "raise", "lambda", "yield", "pass", "break", "continue"];
  const kwRe = new RegExp(`\\b(${kws.join("|")})\\b`, "g");

  if (line.trimStart().startsWith("#")) {
    tokens.push({ type: "comment", text: line });
    return tokens;
  }
  if (line.trimStart().startsWith('"""') || line.trimStart().startsWith("'''")) {
    tokens.push({ type: "string", text: line });
    return tokens;
  }

  const rem = line;
  let idx = 0;
  while (idx < rem.length) {
    // string literal
    if (rem[idx] === '"' || rem[idx] === "'") {
      const q = rem[idx];
      let end = idx + 1;
      while (end < rem.length && rem[end] !== q) end++;
      tokens.push({ type: "string", text: rem.slice(idx, end + 1) });
      idx = end + 1;
      continue;
    }
    // number
    if (/\d/.test(rem[idx])) {
      let end = idx;
      while (end < rem.length && /[\d.]/.test(rem[end])) end++;
      tokens.push({ type: "number", text: rem.slice(idx, end) });
      idx = end;
      continue;
    }
    // decorator
    if (rem[idx] === "@") {
      let end = idx;
      while (end < rem.length && /\w/.test(rem[end + 1])) end++;
      tokens.push({ type: "decorator", text: rem.slice(idx, end + 1) });
      idx = end + 1;
      continue;
    }
    // keyword match
    kwRe.lastIndex = idx;
    const m = kwRe.exec(rem);
    if (m && m.index === idx) {
      tokens.push({ type: "keyword", text: m[0] });
      idx += m[0].length;
      continue;
    }
    // plain char
    const last = tokens[tokens.length - 1];
    if (last?.type === "plain") {
      last.text += rem[idx];
    } else {
      tokens.push({ type: "plain", text: rem[idx] });
    }
    idx++;
  }
  return tokens;
}

const TOKEN_COLORS: Record<Token["type"], string> = {
  keyword: "#569CD6",
  string: "#CE9178",
  comment: "#6A9955",
  number: "#B5CEA8",
  decorator: "#DCDCAA",
  plain: "#D4D4D4",
};

export default function AlphaSandbox() {
  const [runResult, setRunResult] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function handleRun() {
    setRunning(true);
    setRunResult(null);
    try {
      const res = await fetch((process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001") + "/alpha/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: SAMPLE_CODE }),
      });
      if (res.status === 501) {
        setRunResult("Not implemented — sandbox execution requires a connected Python worker.");
      } else {
        const j = await res.json();
        setRunResult(JSON.stringify(j, null, 2));
      }
    } catch {
      setRunResult("Error: could not reach backend.");
    } finally {
      setRunning(false);
    }
  }

  const lines = SAMPLE_CODE.split("\n");

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, background: "#1e1e1e" }}>
      {/* Toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid #262632", flexShrink: 0, background: "#252526" }}>
        <span style={{ fontSize: 11, fontFamily: "Inter, sans-serif", color: "#9E9E9E" }}>backtester.py</span>
        <span style={{ fontSize: 10, background: "#0e639c", color: "#fff", borderRadius: 2, padding: "1px 6px", fontFamily: "Inter, sans-serif" }}>Python 3.11</span>
        <div style={{ flex: 1 }} />
        <button
          onClick={handleRun}
          disabled={running}
          style={{
            height: 24,
            padding: "0 12px",
            fontSize: 11,
            fontFamily: "Inter, sans-serif",
            borderRadius: 3,
            border: "none",
            cursor: running ? "not-allowed" : "pointer",
            background: running ? "#555" : "#0e639c",
            color: "#fff",
          }}
        >
          {running ? "Running…" : "▶ Run"}
        </button>
      </div>

      {/* Code viewer */}
      <div style={{ flex: 1, overflowY: "auto", display: "flex", minHeight: 0 }}>
        {/* Line numbers */}
        <div style={{ width: 42, flexShrink: 0, background: "#1e1e1e", borderRight: "1px solid #262632", paddingTop: 4, userSelect: "none" }}>
          {lines.map((_, i) => (
            <div key={i} style={{ height: 19, display: "flex", alignItems: "center", justifyContent: "flex-end", paddingRight: 8, fontSize: 11, color: "#858585", fontFamily: "Roboto Mono, monospace" }}>
              {i + 1}
            </div>
          ))}
        </div>
        {/* Code */}
        <pre style={{ margin: 0, padding: "4px 16px", fontSize: 12, lineHeight: "19px", fontFamily: "Roboto Mono, monospace", background: "#1e1e1e", flex: 1, overflowX: "auto" }}>
          {lines.map((line, i) => (
            <div key={i} style={{ minHeight: 19 }}>
              {tokenize(line).map((tok, j) => (
                <span key={j} style={{ color: TOKEN_COLORS[tok.type] }}>{tok.text}</span>
              ))}
            </div>
          ))}
        </pre>
      </div>

      {/* Output panel */}
      {runResult != null && (
        <div style={{ height: 100, borderTop: "1px solid #262632", background: "#1a1a2e", padding: "6px 12px", overflowY: "auto", flexShrink: 0 }}>
          <div style={{ fontSize: 10, color: "#9E9E9E", fontFamily: "Inter, sans-serif", marginBottom: 4, textTransform: "uppercase", letterSpacing: "0.06em" }}>
            Output
          </div>
          <pre style={{ margin: 0, fontSize: 11, fontFamily: "Roboto Mono, monospace", color: "#CE9178" }}>{runResult}</pre>
        </div>
      )}
    </div>
  );
}
