"""
FastAPI backend bridge — connects Next.js frontend to ClickHouse / PostgreSQL / Redis / Kafka.
Run: uvicorn scripts.api_server:app --reload --port 8000
Test: python scripts/api_server.py --test
"""
import argparse
import asyncio
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import psycopg2
import psycopg2.extras
import redis as redis_lib
import uvicorn
from clickhouse_driver import Client as CHClient
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
CH_HOST = "localhost"
CH_PORT = 19000
PG_DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
REDIS_HOST = "localhost"
REDIS_PORT = 6379
KAFKA_BROKERS = "localhost:19092"

# ---------------------------------------------------------------------------
# DB helpers (synchronous — FastAPI runs these in threadpool via async endpoint)
# ---------------------------------------------------------------------------

def _ch() -> CHClient:
    return CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")


def _pg():
    conn = psycopg2.connect(PG_DSN)
    conn.autocommit = True
    return conn


def _redis():
    try:
        r = redis_lib.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
        r.ping()
        return r
    except Exception:
        return None


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="FINSA API", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    result: dict[str, Any] = {}

    # ClickHouse — socket-level check to avoid hanging on unhealthy server
    try:
        import socket as _sock
        s = _sock.create_connection((CH_HOST, CH_PORT), timeout=2)
        s.close()
        result["clickhouse"] = "ok"
    except Exception as e:
        result["clickhouse"] = f"error: {e}"

    # PostgreSQL
    try:
        conn = psycopg2.connect(PG_DSN + " connect_timeout=3")
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        result["postgres"] = "ok"
    except Exception as e:
        result["postgres"] = f"error: {e}"

    # Redis
    try:
        r = _redis()
        if r:
            result["redis"] = "ok"
        else:
            result["redis"] = "error: connection failed"
    except Exception as e:
        result["redis"] = f"error: {e}"

    # Kafka (Redpanda) — simple TCP check
    try:
        import socket
        s = socket.create_connection(("localhost", 19092), timeout=2)
        s.close()
        result["kafka"] = "ok"
    except Exception as e:
        result["kafka"] = f"error: {e}"

    return result


# ---------------------------------------------------------------------------
# /assets
# ---------------------------------------------------------------------------

@app.get("/assets")
def assets():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT uii, name, asset_class FROM platform.asset_registry ORDER BY asset_class, uii"
            )
            rows = cur.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /candles/{uii}
# ---------------------------------------------------------------------------

@app.get("/candles/{uii}")
def candles(uii: str, days: int = 90, timeframe: str = "1d"):
    try:
        ch = _ch()
        rows = ch.execute(
            """
            SELECT ts, open, high, low, close, volume
            FROM default.technical_candles
            WHERE uii = %(uii)s AND timeframe = %(tf)s
              AND ts >= now() - INTERVAL %(days)s DAY
            ORDER BY ts ASC
            """,
            {"uii": uii, "tf": timeframe, "days": days},
        )
        return [
            {
                "time": int(r[0].timestamp()),
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]),
            }
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /indicators/{uii}
# ---------------------------------------------------------------------------

@app.get("/indicators/{uii}")
def indicators(uii: str, timeframe: str = "1d"):
    try:
        ch = _ch()
        rows = ch.execute(
            """
            SELECT ts, close, sma50, sma200, sma_cross_signal,
                   bb_upper, bb_lower, bb_width, bb_z_score
            FROM default.technical_candles tc
            LEFT JOIN default.mv_sma50 s50 USING (uii, timeframe, ts)
            LEFT JOIN default.mv_sma200 s200 USING (uii, timeframe, ts)
            LEFT JOIN default.mv_bbands bb USING (uii, timeframe, ts)
            WHERE tc.uii = %(uii)s AND tc.timeframe = %(tf)s
            ORDER BY ts DESC
            LIMIT 500
            """,
            {"uii": uii, "tf": timeframe},
        )
        return [
            {
                "ts": int(r[0].timestamp()),
                "close": float(r[1]) if r[1] is not None else None,
                "sma50": float(r[2]) if r[2] is not None else None,
                "sma200": float(r[3]) if r[3] is not None else None,
                "sma_cross_signal": float(r[4]) if r[4] is not None else None,
                "bb_upper": float(r[5]) if r[5] is not None else None,
                "bb_lower": float(r[6]) if r[6] is not None else None,
                "bb_width": float(r[7]) if r[7] is not None else None,
                "bb_z_score": float(r[8]) if r[8] is not None else None,
            }
            for r in rows
        ]
    except Exception as e:
        # Fallback: simple candle data without MV joins
        try:
            ch2 = _ch()
            rows2 = ch2.execute(
                "SELECT ts, close FROM default.technical_candles WHERE uii=%(uii)s AND timeframe=%(tf)s ORDER BY ts DESC LIMIT 500",
                {"uii": uii, "tf": timeframe},
            )
            return [{"ts": int(r[0].timestamp()), "close": float(r[1])} for r in rows2]
        except Exception as e2:
            return {"error": str(e2), "data": []}


# ---------------------------------------------------------------------------
# /regime/current
# ---------------------------------------------------------------------------

@app.get("/regime/current")
def regime_current():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT uii, regime, confidence, classifier, updated_at FROM platform.regime_current ORDER BY uii"
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {
                **dict(r),
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /positions
# ---------------------------------------------------------------------------

@app.get("/positions")
def positions():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT uii, strategy, signal, qty, avg_price,
                       pnl_gross, pnl_net, commission, slippage_cost,
                       ts_open, ts_close
                FROM platform.trades
                ORDER BY ts_open DESC
                LIMIT 200
                """
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {
                **dict(r),
                "ts_open": r["ts_open"].isoformat() if r["ts_open"] else None,
                "ts_close": r["ts_close"].isoformat() if r["ts_close"] else None,
                "is_open": r["ts_close"] is None,
            }
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /attribution/latest
# ---------------------------------------------------------------------------

@app.get("/attribution/latest")
def attribution_latest():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT period_start, period_end, strategy_filter,
                       total_pnl_net, total_pnl_gross, portfolio_return, attribution_json
                FROM platform.attribution
                ORDER BY created_at DESC LIMIT 1
                """
            )
            row = cur.fetchone()
        conn.close()
        if not row:
            return {}
        d = dict(row)
        d["period_start"] = d["period_start"].isoformat() if d["period_start"] else None
        d["period_end"] = d["period_end"].isoformat() if d["period_end"] else None
        return d
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# /rl/actions
# ---------------------------------------------------------------------------

@app.get("/rl/actions")
def rl_actions():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT regime, obs_json, action_json, reward, episode, ts FROM platform.rl_actions ORDER BY ts DESC LIMIT 50"
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {**dict(r), "ts": r["ts"].isoformat() if r["ts"] else None}
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /rl/weights
# ---------------------------------------------------------------------------

@app.get("/rl/weights")
def rl_weights():
    try:
        r = _redis()
        if not r:
            return {}
        weights_json = r.get("rl_weights")
        if not weights_json:
            return {}
        import json as _json
        return _json.loads(weights_json)
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# /strategy/registry
# ---------------------------------------------------------------------------

@app.get("/strategy/registry")
def strategy_registry():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT strategy, state, suitable_regimes, unsuitable_regimes, weight, updated_at FROM platform.strategy_registry ORDER BY strategy"
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {
                **dict(r),
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


@app.patch("/strategy/{name}/state")
def strategy_set_state(name: str, body: dict):
    new_state = body.get("state", "").upper()
    if new_state not in ("ACTIVE", "INACTIVE"):
        return {"error": "state must be ACTIVE or INACTIVE"}
    try:
        conn = _pg()
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE platform.strategy_registry SET state=%s, updated_at=NOW() WHERE strategy=%s",
                (new_state, name),
            )
        conn.close()
        r = _redis()
        if r:
            reg = r.get("strategy_registry")
            if reg:
                data = json.loads(reg)
                if name in data:
                    data[name]["state"] = new_state
                    r.set("strategy_registry", json.dumps(data))
        return {"strategy": name, "state": new_state}
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# /kafka/lag
# ---------------------------------------------------------------------------

@app.get("/kafka/lag")
def kafka_lag():
    try:
        from kafka import KafkaAdminClient
        from kafka.structs import TopicPartition

        admin = KafkaAdminClient(bootstrap_servers=KAFKA_BROKERS, client_id="finsa-api")
        groups = admin.list_consumer_groups()
        result = []
        for group_id, _ in groups:
            try:
                offsets = admin.list_consumer_group_offsets(group_id)
                for tp, om in offsets.items():
                    result.append(
                        {
                            "group": group_id,
                            "topic": tp.topic,
                            "partition": tp.partition,
                            "offset": om.offset,
                        }
                    )
            except Exception:
                pass
        admin.close()
        return result
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /backtest/results
# ---------------------------------------------------------------------------

@app.get("/backtest/results")
def backtest_results():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT strategy, uii, sharpe_ratio, sortino_ratio, max_drawdown,
                       calmar_ratio, total_return, num_trades, win_rate, run_at
                FROM platform.strategy_performance
                ORDER BY run_at DESC
                """
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {**dict(r), "run_at": r["run_at"].isoformat() if r["run_at"] else None}
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /alpha/signals
# ---------------------------------------------------------------------------

@app.get("/alpha/signals")
def alpha_signals():
    try:
        ch = _ch()
        rows = ch.execute(
            "SELECT ts, uii, strategy, signal, confidence FROM default.alpha_signals ORDER BY ts DESC LIMIT 50"
        )
        return [
            {
                "ts": int(r[0].timestamp()),
                "uii": r[1],
                "strategy": r[2],
                "signal": float(r[3]),
                "confidence": float(r[4]) if r[4] is not None else None,
            }
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /risk/daily
# ---------------------------------------------------------------------------

@app.get("/risk/daily")
def risk_daily():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT date, realized_pnl, loss_limit FROM platform.daily_pnl ORDER BY date DESC LIMIT 30"
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {**dict(r), "date": r["date"].isoformat() if r["date"] else None}
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# /risk/gatelog
# ---------------------------------------------------------------------------

@app.get("/risk/gatelog")
def risk_gatelog():
    try:
        conn = _pg()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT uii, strategy, action, reason, notional, ts FROM platform.risk_gate_log ORDER BY ts DESC LIMIT 50"
            )
            rows = cur.fetchall()
        conn.close()
        return [
            {**dict(r), "ts": r["ts"].isoformat() if r["ts"] else None}
            for r in rows
        ]
    except Exception as e:
        return {"error": str(e), "data": []}


# ---------------------------------------------------------------------------
# WebSocket /ws/candles/{uii}
# ---------------------------------------------------------------------------

@app.websocket("/ws/candles/{uii}")
async def ws_candles(websocket: WebSocket, uii: str, timeframe: str = "1d"):
    await websocket.accept()
    try:
        while True:
            ch = _ch()
            rows = ch.execute(
                "SELECT ts, open, high, low, close, volume FROM default.technical_candles WHERE uii=%(uii)s AND timeframe=%(tf)s ORDER BY ts DESC LIMIT 1",
                {"uii": uii, "tf": timeframe},
            )
            if rows:
                r = rows[0]
                await websocket.send_json(
                    {
                        "time": int(r[0].timestamp()),
                        "open": float(r[1]),
                        "high": float(r[2]),
                        "low": float(r[3]),
                        "close": float(r[4]),
                        "volume": float(r[5]),
                    }
                )
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


# ---------------------------------------------------------------------------
# /data — Source Registry + Collection Stats + Job History
# ---------------------------------------------------------------------------

from fastapi import Body, HTTPException


@app.get("/data/sources")
def get_data_sources():
    conn = _pg()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT id, name, provider,
                       CASE WHEN api_key IS NOT NULL AND api_key != ''
                            THEN '••••' || RIGHT(api_key, 4)
                            ELSE NULL END AS api_key_masked,
                       rate_limit, is_active, config, created_at, updated_at
                FROM platform.data_sources
                ORDER BY id
            """)
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


@app.post("/data/sources", status_code=201)
def create_data_source(payload: dict = Body(...)):
    name = payload.get("name", "").strip()
    provider = payload.get("provider", "").strip()
    if not name or not provider:
        raise HTTPException(400, "name and provider required")
    api_key = payload.get("api_key")
    rate_limit = int(payload.get("rate_limit", 5))
    config = payload.get("config", {})
    conn = _pg()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                INSERT INTO platform.data_sources (name, provider, api_key, rate_limit, config)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, name, provider, rate_limit, is_active, config, created_at
            """, (name, provider, api_key, rate_limit, json.dumps(config)))
            row = cur.fetchone()
    finally:
        conn.close()
    return dict(row)


@app.patch("/data/sources/{source_id}")
def patch_data_source(source_id: int, payload: dict = Body(...)):
    allowed = {"is_active", "rate_limit", "api_key", "config"}
    updates = {k: v for k, v in payload.items() if k in allowed}
    if not updates:
        raise HTTPException(400, "nothing to update")
    set_clauses = []
    values = []
    for k, v in updates.items():
        if k == "config":
            set_clauses.append(f"{k} = %s::jsonb")
            values.append(json.dumps(v))
        else:
            set_clauses.append(f"{k} = %s")
            values.append(v)
    set_clauses.append("updated_at = NOW()")
    values.append(source_id)
    sql = f"UPDATE platform.data_sources SET {', '.join(set_clauses)} WHERE id = %s RETURNING id, name, is_active"
    conn = _pg()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, values)
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(404, "source not found")
    return dict(row)


@app.get("/data/collection/stats")
def get_collection_stats():
    conn = _pg()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT cs.uii, cs.timeframe, ds.name AS source_name,
                       cs.last_fetched_at, cs.total_rows, cs.gap_count,
                       cs.success_rate, cs.updated_at
                FROM platform.collection_stats cs
                LEFT JOIN platform.data_sources ds ON ds.id = cs.source_id
                ORDER BY cs.uii, cs.timeframe
            """)
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


@app.get("/data/collection/jobs")
def get_collection_jobs(limit: int = 100):
    limit = min(limit, 500)
    conn = _pg()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT cj.id, ds.name AS source_name, cj.uii, cj.timeframe,
                       cj.status, cj.rows_fetched, cj.rows_written,
                       cj.duration_ms, cj.error_msg, cj.started_at, cj.finished_at
                FROM platform.collection_jobs cj
                LEFT JOIN platform.data_sources ds ON ds.id = cj.source_id
                ORDER BY cj.started_at DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


@app.post("/data/collection/run")
def trigger_collection(payload: dict = Body(...)):
    uii = payload.get("uii", "").strip()
    timeframe = payload.get("timeframe", "1d").strip()
    source_name = payload.get("source", "yfinance").strip()
    if not uii:
        raise HTTPException(400, "uii required")
    r = _redis()
    if r is None:
        raise HTTPException(503, "Redis unavailable")
    msg = json.dumps({"uii": uii, "timeframe": timeframe, "source": source_name})
    r.publish("dc:run_now", msg)
    return {"status": "queued", "uii": uii, "timeframe": timeframe, "source": source_name}


# ---------------------------------------------------------------------------
# CLI self-test
# ---------------------------------------------------------------------------

def _run_tests():
    import requests

    base = "http://localhost:8000"
    endpoints = [
        "/health",
        "/assets",
        "/candles/EQ.US.AAPL",
        "/indicators/EQ.US.AAPL",
        "/regime/current",
        "/positions",
        "/attribution/latest",
        "/rl/actions",
        "/strategy/registry",
        "/backtest/results",
        "/alpha/signals",
        "/risk/daily",
        "/risk/gatelog",
    ]
    ok = 0
    fail = 0
    for path in endpoints:
        try:
            r = requests.get(f"{base}{path}", timeout=5)
            status = "OK" if r.status_code == 200 else f"HTTP {r.status_code}"
            print(f"  {status:12s} {path}")
            if r.status_code == 200:
                ok += 1
            else:
                fail += 1
        except Exception as e:
            print(f"  ERROR        {path}: {e}")
            fail += 1
    print(f"\n{ok} passed, {fail} failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Run endpoint self-tests")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.test:
        _run_tests()
    else:
        uvicorn.run("scripts.api_server:app", host="0.0.0.0", port=args.port, reload=True)
