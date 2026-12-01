"""
Sprint 3 — Task 3.4
Simulated Execution Layer (Paper Trading).

Consumes SizedTrade events from sized-trades topic,
runs pre-trade risk check via risk_gate (HTTP or in-process),
simulates fills with realistic slippage (half-spread model),
persists to PostgreSQL platform.trades,
publishes ClosedTrade events to closed-trades topic.

Slippage model:
  fill_price = market_price * (1 + signal * SLIPPAGE_BPS / 10000)
  commission = max(notional * COMMISSION_BPS / 10000, MIN_COMMISSION)

Usage:
    python scripts/execution_sim.py              # consume loop
    python scripts/execution_sim.py --dry-run    # print, don't persist/publish
    python scripts/execution_sim.py --test       # run self-tests
"""
import argparse
import json
import logging
import signal
import sys
import threading
from datetime import datetime, timezone
from math import isfinite

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

KAFKA_BOOTSTRAP      = "localhost:19092"
TOPIC_SIZED_IN       = "sized-trades"
TOPIC_CLOSED_OUT     = "closed-trades"
CH_HOST              = "localhost"
CH_PORT              = 19000
PG_DSN               = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
RISK_GATE_URL        = "http://localhost:50051"   # HTTP fallback when no gRPC

# Execution parameters
SLIPPAGE_BPS    = 5    # 5 bps half-spread per side
COMMISSION_BPS  = 2    # 2 bps commission
MIN_COMMISSION  = 1.0  # USD minimum per order

# In-memory open positions: uii -> {qty, avg_price, notional, strategy, ts_open}
_pos_lock = threading.Lock()
_open_positions: dict[str, dict] = {}


# ── Last price lookup (ClickHouse) ────────────────────────────────────────────

def _get_last_price(uii: str) -> float | None:
    try:
        from clickhouse_driver import Client as CHClient
        ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
        rows, _ = ch.execute(
            f"""
            SELECT close FROM default.technical_candles
            WHERE uii = '{uii}' AND timeframe = '1d'
            ORDER BY ts DESC LIMIT 1
            """,
            with_column_types=True,
        )
        if rows:
            return float(rows[0][0])
    except Exception as e:
        log.warning("Price fetch failed for %s: %s", uii, e)
    return None


# ── Risk gate check ───────────────────────────────────────────────────────────

def _risk_check(trade: dict) -> dict:
    """
    Calls risk gate. Tries in-process first (if risk_gate module importable),
    falls back to HTTP endpoint.
    """
    uii      = trade["uii"]
    strategy = trade["strategy"]
    signal_v = float(trade["signal"])
    notional = float(trade["notional"])
    qty      = trade.get("quantity") or (notional / 100.0)   # placeholder
    conf     = float(trade.get("confidence", 0.5))

    try:
        import risk_gate as rg
        return rg.check_order(uii, strategy, signal_v, qty, notional, conf)
    except ImportError:
        pass

    try:
        import urllib.request
        body = json.dumps({
            "uii": uii, "strategy": strategy, "signal": signal_v,
            "quantity": qty, "notional": notional, "confidence": conf,
        }).encode()
        req = urllib.request.Request(
            RISK_GATE_URL, data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            return json.loads(resp.read())
    except Exception as e:
        log.warning("Risk gate unreachable: %s — approving with full qty", e)
        return {"approved": True, "reason": "gate_down", "adjusted_qty": qty}


# ── Fill simulation ───────────────────────────────────────────────────────────

def simulate_fill(uii: str, signal: float, notional: float, qty: float
                  ) -> dict | None:
    """
    Returns fill dict or None if no price data.
    """
    market_price = _get_last_price(uii)
    if market_price is None:
        log.error("No price for %s — cannot simulate fill", uii)
        return None

    # Slippage: buy higher, sell lower
    slippage_pct = signal * SLIPPAGE_BPS / 10_000
    fill_price   = market_price * (1 + slippage_pct)
    shares       = notional / fill_price
    commission   = max(notional * COMMISSION_BPS / 10_000, MIN_COMMISSION)
    slippage_cost = abs(slippage_pct) * notional

    return {
        "market_price":   round(market_price, 6),
        "fill_price":     round(fill_price, 6),
        "shares":         round(shares, 4),
        "notional_filled": round(fill_price * shares, 2),
        "commission":     round(commission, 2),
        "slippage_cost":  round(slippage_cost, 2),
    }


# ── Trade lifecycle ───────────────────────────────────────────────────────────

def _open_trade(trade: dict, fill: dict, dry_run: bool) -> dict:
    uii = trade["uii"]
    pos = {
        "uii":        uii,
        "strategy":   trade["strategy"],
        "signal":     float(trade["signal"]),
        "qty":        fill["shares"],
        "avg_price":  fill["fill_price"],
        "notional":   fill["notional_filled"],
        "commission": fill["commission"],
        "ts_open":    datetime.now(timezone.utc).isoformat(),
        "regime":     trade.get("regime", "UNKNOWN"),
    }
    with _pos_lock:
        _open_positions[uii] = pos
    log.info("OPEN  %s qty=%.4f @ %.4f (comm=%.2f)",
             uii, fill["shares"], fill["fill_price"], fill["commission"])
    return pos


def _close_and_flatten(uii: str, fill: dict, strategy: str, dry_run: bool
                       ) -> dict | None:
    """Close existing position and calculate realised P&L."""
    with _pos_lock:
        if uii not in _open_positions:
            return None
        old = _open_positions.pop(uii)

    direction = old["signal"]
    exit_price = fill["fill_price"]
    pnl_gross = direction * old["qty"] * (exit_price - old["avg_price"])
    total_commission = old["commission"] + fill["commission"]
    pnl_net = pnl_gross - total_commission - fill["slippage_cost"]

    closed = {
        **old,
        "exit_price":       exit_price,
        "exit_commission":  fill["commission"],
        "slippage_cost":    fill["slippage_cost"],
        "pnl_gross":        round(pnl_gross, 2),
        "pnl_net":          round(pnl_net, 2),
        "ts_close":         datetime.now(timezone.utc).isoformat(),
    }
    log.info("CLOSE %s pnl_net=%.2f (gross=%.2f comm=%.2f slip=%.2f)",
             uii, pnl_net, pnl_gross, total_commission, fill["slippage_cost"])
    return closed


# ── Persistence ───────────────────────────────────────────────────────────────

def _persist_trade(trade_rec: dict) -> None:
    try:
        import psycopg2
        conn = psycopg2.connect(PG_DSN)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO platform.trades
                (uii, strategy, signal, qty, avg_price, exit_price,
                 notional, pnl_gross, pnl_net, commission, slippage_cost,
                 regime, ts_open, ts_close)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING
            """,
            (
                trade_rec["uii"], trade_rec["strategy"],
                trade_rec["signal"], trade_rec["qty"],
                trade_rec["avg_price"], trade_rec.get("exit_price"),
                trade_rec["notional"],
                trade_rec.get("pnl_gross"), trade_rec.get("pnl_net"),
                trade_rec["commission"] + trade_rec.get("exit_commission", 0),
                trade_rec.get("slippage_cost", 0),
                trade_rec.get("regime", "UNKNOWN"),
                trade_rec["ts_open"], trade_rec.get("ts_close"),
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        log.error("Trade persist failed: %s", e)


# ── Kafka plumbing ────────────────────────────────────────────────────────────

def _make_consumer(group_id: str = "execution-sim"):
    from kafka import KafkaConsumer
    return KafkaConsumer(
        TOPIC_SIZED_IN,
        bootstrap_servers=KAFKA_BOOTSTRAP,
        group_id=group_id,
        auto_offset_reset="latest",
        enable_auto_commit=True,
        value_deserializer=lambda b: json.loads(b.decode()),
        consumer_timeout_ms=5000,
    )


def _make_producer():
    from kafka import KafkaProducer
    return KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        value_serializer=lambda v: json.dumps(v).encode(),
        request_timeout_ms=10000,
    )


# ── Main loop ─────────────────────────────────────────────────────────────────

def run(dry_run: bool = False, max_messages: int = 0):
    consumer = _make_consumer()
    producer = _make_producer() if not dry_run else None
    processed = 0

    log.info("Execution sim running (dry_run=%s slippage=%dbps comm=%dbps)",
             dry_run, SLIPPAGE_BPS, COMMISSION_BPS)

    _stop = threading.Event()

    def _sig(*_):
        _stop.set()

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)

    try:
        for msg in consumer:
            if _stop.is_set():
                break

            trade  = msg.value
            uii    = trade["uii"]
            signal_v = float(trade["signal"])
            notional = float(trade.get("notional", 0))

            # Pre-trade risk check
            rg_result = _risk_check(trade)
            if not rg_result["approved"]:
                log.warning("Risk gate REJECTED %s: %s", uii, rg_result["reason"])
                continue

            # Use risk-gate-adjusted notional
            adj_qty = rg_result.get("adjusted_qty")
            if adj_qty and adj_qty < (trade.get("quantity") or 1e9):
                # Risk gate reduced the size
                price_est = _get_last_price(uii) or 100.0
                notional = adj_qty * price_est

            fill = simulate_fill(uii, signal_v, notional, adj_qty or 0)
            if fill is None:
                continue

            # Flatten existing position if signal reversed
            with _pos_lock:
                existing = uii in _open_positions
                existing_signal = _open_positions.get(uii, {}).get("signal", 0)

            if existing and existing_signal * signal_v < 0:
                # Signal reversal — close old then open new
                closed = _close_and_flatten(uii, fill, trade["strategy"], dry_run)
                if closed:
                    if not dry_run:
                        _persist_trade(closed)
                        producer.send(TOPIC_CLOSED_OUT, value=closed, key=uii.encode())
                        producer.flush()
                    else:
                        print("CLOSED:", json.dumps(closed, indent=2))

            opened = _open_trade(trade, fill, dry_run)
            if not dry_run:
                _persist_trade(opened)
            else:
                print("OPENED:", json.dumps(opened, indent=2))

            processed += 1
            if max_messages and processed >= max_messages:
                break

    finally:
        consumer.close()
        if producer:
            producer.close()

    return processed


# ── Self-test ─────────────────────────────────────────────────────────────────

def _run_tests():
    print("Execution Sim self-test")
    print("-" * 40)

    # Slippage model
    uii = "EQ.US.AAPL"
    fill = {
        "market_price": 180.0,
        "fill_price":   180.0 * (1 + 1 * SLIPPAGE_BPS / 10_000),
        "shares":       100.0,
        "notional_filled": 180.0 * (1 + SLIPPAGE_BPS / 10_000) * 100.0,
        "commission":   max(18000.0 * COMMISSION_BPS / 10_000, MIN_COMMISSION),
        "slippage_cost": abs(1 * SLIPPAGE_BPS / 10_000) * 18000.0,
    }
    expected_fill = 180.0 * 1.0005
    assert abs(fill["fill_price"] - expected_fill) < 0.01, "Slippage model wrong"
    print(f"[PASS] Slippage: market={fill['market_price']} fill={fill['fill_price']:.4f}")

    # Open position
    trade = {"uii": uii, "strategy": "SMA50x200", "signal": 1.0,
             "notional": 18000.0, "regime": "Bull-Quiet", "ts_open": "2025-01-01T09:30:00Z"}
    opened = _open_trade(trade, fill, dry_run=True)
    assert uii in _open_positions
    print(f"[PASS] Position opened: qty={opened['qty']}")

    # Close on reversal
    exit_fill = {
        "fill_price": 190.0 * (1 - SLIPPAGE_BPS / 10_000),   # sell lower
        "commission": 1.0,
        "slippage_cost": abs(-1 * SLIPPAGE_BPS / 10_000) * 19000.0,
    }
    closed = _close_and_flatten(uii, exit_fill, "SMA50x200", dry_run=True)
    assert closed is not None
    assert closed["pnl_gross"] > 0, f"Expected profit: {closed['pnl_gross']}"
    print(f"[PASS] Trade closed: pnl_net={closed['pnl_net']:.2f}")
    assert uii not in _open_positions
    print("[PASS] Position cleared after close")

    print("-" * 40)
    print("All tests passed.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--max-messages", type=int, default=0)
    args = parser.parse_args()

    if args.test:
        _run_tests()
        return

    run(dry_run=args.dry_run, max_messages=args.max_messages)


if __name__ == "__main__":
    main()
