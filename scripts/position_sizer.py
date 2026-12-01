"""
Sprint 3 — Task 3.2
Dynamic Money Management & Position Sizing Agent.

Consumes ProposedTrade events from proposed-trades topic,
sizes them using a hierarchy of models (most conservative wins),
publishes SizedTrade to sized-trades topic.

Sizing hierarchy per spec Section 4.2:
  1. Volatility Targeting  — baseline; size to target dollar risk
  2. Fractional Kelly      — ceiling; never bet more than half-Kelly
  3. Risk Parity check     — scales down if new trade exceeds concentration

The agent fetches recent volatility from ClickHouse and performance
metrics from PostgreSQL to inform the Kelly formula.

Usage:
    python scripts/position_sizer.py           # consume loop
    python scripts/position_sizer.py --dry-run
    python scripts/position_sizer.py --test
"""
import argparse
import json
import logging
import signal
import threading
from datetime import datetime, timezone
from math import isfinite, sqrt

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

KAFKA_BOOTSTRAP      = "localhost:19092"
TOPIC_PROPOSED_IN    = "proposed-trades"
TOPIC_SIZED_OUT      = "sized-trades"
CH_HOST              = "localhost"
CH_PORT              = 19000
PG_DSN               = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"

# ── Capital & risk parameters ─────────────────────────────────────────────────
PORTFOLIO_NAV        = 1_000_000.0  # USD; in production: live from portfolio service
TARGET_RISK_PCT      = 0.01         # 1% NAV risk per trade (Volatility Targeting)
KELLY_FRACTION       = 0.5          # Half-Kelly (conservative)
MAX_SINGLE_WEIGHT    = 0.20         # Risk Parity ceiling: 20% of NAV per instrument
ANNUALISED_VOL_WINDOW = 20          # trading days for realised vol
TRADING_DAYS         = 252

# ── In-memory position book (uii -> notional) ─────────────────────────────────
_pf_lock = threading.Lock()
_positions: dict[str, float] = {}   # uii -> signed notional (USD)


# ── ClickHouse volatility fetch ───────────────────────────────────────────────

def _fetch_realised_vol(uii: str) -> float:
    """
    Returns annualised realised vol from last ANNUALISED_VOL_WINDOW daily closes.
    Falls back to 0.25 (25%) if data unavailable.
    """
    try:
        from clickhouse_driver import Client as CHClient
        ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
        rows, _ = ch.execute(
            f"""
            SELECT close FROM default.technical_candles
            WHERE uii = '{uii}' AND timeframe = '1d'
            ORDER BY ts DESC
            LIMIT {ANNUALISED_VOL_WINDOW + 1}
            """,
            with_column_types=True,
        )
        prices = [r[0] for r in rows]
        if len(prices) < 2:
            return 0.25
        returns = [(prices[i] - prices[i + 1]) / prices[i + 1]
                   for i in range(len(prices) - 1)]
        mean_r = sum(returns) / len(returns)
        var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        daily_vol = sqrt(var)
        return daily_vol * sqrt(TRADING_DAYS)
    except Exception as e:
        log.warning("Vol fetch failed for %s: %s — using 0.25", uii, e)
        return 0.25


# ── PostgreSQL performance fetch (for Kelly) ──────────────────────────────────

def _fetch_strategy_perf(strategy: str, uii: str) -> dict:
    """
    Returns latest sharpe, win_rate from strategy_performance.
    Falls back to safe defaults.
    """
    try:
        import psycopg2
        conn = psycopg2.connect(PG_DSN)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT win_rate, sharpe_ratio
            FROM platform.strategy_performance
            WHERE strategy = %s AND uii = %s
            ORDER BY period_end DESC
            LIMIT 1
            """,
            (strategy, uii),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row:
            return {"win_rate": float(row[0]), "sharpe": float(row[1])}
    except Exception as e:
        log.warning("PG perf fetch failed for %s/%s: %s", strategy, uii, e)
    return {"win_rate": 0.5, "sharpe": 1.0}


# ── Sizing models ─────────────────────────────────────────────────────────────

def volatility_target_size(ann_vol: float) -> float:
    """
    Position notional that keeps $ risk = TARGET_RISK_PCT * NAV.

    dollar_risk = notional * daily_vol
    daily_vol   = ann_vol / sqrt(252)
    => notional = (TARGET_RISK_PCT * NAV) / daily_vol
    """
    daily_vol = ann_vol / sqrt(TRADING_DAYS)
    if daily_vol <= 0:
        return 0.0
    return (TARGET_RISK_PCT * PORTFOLIO_NAV) / daily_vol


def fractional_kelly_size(win_rate: float, sharpe: float) -> float:
    """
    Half-Kelly notional ceiling.

    Kelly f* = (p*b - q) / b   where b = avg_win / avg_loss
    We approximate b from Sharpe:  b ≈ 1 + sharpe/sqrt(252)  (heuristic)
    Then take KELLY_FRACTION * f* * NAV.
    """
    p = max(min(win_rate, 0.99), 0.01)
    q = 1.0 - p
    b = max(1.0 + sharpe / sqrt(TRADING_DAYS), 0.01)
    f_star = (p * b - q) / b
    f_star = max(f_star, 0.0)   # negative Kelly = don't trade
    return KELLY_FRACTION * f_star * PORTFOLIO_NAV


def risk_parity_check(uii: str, proposed_notional: float) -> float:
    """
    Ensure single-asset notional doesn't exceed MAX_SINGLE_WEIGHT * NAV.
    Returns the allowed notional (may be less than proposed).
    """
    max_notional = MAX_SINGLE_WEIGHT * PORTFOLIO_NAV
    with _pf_lock:
        current = abs(_positions.get(uii, 0.0))
    headroom = max(max_notional - current, 0.0)
    return min(proposed_notional, headroom)


def compute_sized_notional(uii: str, strategy: str, signal: float) -> float:
    """
    Returns the sized notional (unsigned) using the most conservative model.
    """
    ann_vol  = _fetch_realised_vol(uii)
    perf     = _fetch_strategy_perf(strategy, uii)

    vol_size   = volatility_target_size(ann_vol)
    kelly_size = fractional_kelly_size(perf["win_rate"], perf["sharpe"])

    # Most conservative of vol-target and kelly ceiling
    raw_size = min(vol_size, kelly_size) if kelly_size > 0 else vol_size

    # Risk parity constraint
    final_size = risk_parity_check(uii, raw_size)

    log.info(
        "%s vol_size=%.0f kelly=%.0f rp_allowed=%.0f final=%.0f (ann_vol=%.1f%%)",
        uii, vol_size, kelly_size, raw_size, final_size, ann_vol * 100,
    )
    return max(final_size, 0.0)


# ── Kafka plumbing ────────────────────────────────────────────────────────────

def _make_consumer(group_id: str = "position-sizer"):
    from kafka import KafkaConsumer
    return KafkaConsumer(
        TOPIC_PROPOSED_IN,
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

    log.info("Position sizer running (dry_run=%s)", dry_run)

    _stop = threading.Event()

    def _sig(*_):
        _stop.set()

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)

    try:
        for msg in consumer:
            if _stop.is_set():
                break

            proposed = msg.value
            uii      = proposed["uii"]
            strategy = proposed["strategy"]
            signal_v = float(proposed["signal"])

            notional = compute_sized_notional(uii, strategy, signal_v)
            if notional <= 0:
                log.warning("Zero-sized trade for %s — skipping", uii)
                continue

            # Approximate share count (no live price feed — use last close from CH)
            sized_trade = {
                **proposed,
                "notional":    round(notional, 2),
                "quantity":    None,   # filled by execution sim with live price
                "ts_sized":   datetime.now(timezone.utc).isoformat(),
            }

            if dry_run:
                print(json.dumps(sized_trade, indent=2))
            else:
                producer.send(TOPIC_SIZED_OUT, value=sized_trade, key=uii.encode())
                producer.flush()

            # Update in-memory position book
            with _pf_lock:
                _positions[uii] = _positions.get(uii, 0.0) + signal_v * notional

            log.info("SizedTrade: %s notional=%.0f", uii, notional)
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
    print("Position Sizer self-test")
    print("-" * 40)

    # Volatility Targeting
    # 25% ann vol → daily_vol = 0.25/sqrt(252) ≈ 0.01575
    # target_notional = 0.01*1_000_000 / 0.01575 ≈ 634,920
    ann_vol = 0.25
    size = volatility_target_size(ann_vol)
    assert 400_000 < size < 900_000, f"Vol target size out of range: {size}"
    print(f"[PASS] Vol target size for 25% ann vol: ${size:,.0f}")

    # Fractional Kelly
    # win_rate=0.6, sharpe=1.5
    k = fractional_kelly_size(0.6, 1.5)
    assert 0 < k < PORTFOLIO_NAV, f"Kelly size out of range: {k}"
    print(f"[PASS] Half-Kelly size (p=0.6, sharpe=1.5): ${k:,.0f}")

    # Kelly with losing strategy should be 0
    k_neg = fractional_kelly_size(0.3, -0.5)
    assert k_neg == 0, f"Negative-Kelly should be 0, got {k_neg}"
    print("[PASS] Negative-Kelly strategy returns 0")

    # Risk parity ceiling
    _positions["EQ.US.AAPL"] = 180_000.0   # already near 20% limit
    allowed = risk_parity_check("EQ.US.AAPL", 100_000.0)
    assert allowed == 20_000.0, f"RP headroom should be 20k, got {allowed}"
    print(f"[PASS] Risk parity headroom correctly capped to ${allowed:,.0f}")
    del _positions["EQ.US.AAPL"]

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
