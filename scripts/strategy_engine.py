"""
Sprint 3/4 — Tasks 3.1, 4.4
Strategy Execution Engine with Redis-backed Registry.

Consumes alpha-signals from Redpanda (Kafka), maintains a Strategy Registry
(Redis-backed with in-memory fallback), applies regime gating, and publishes
unsized ProposedTrade events to the proposed-trades topic.

Per spec Section 4.1:
  - Strategy Registry: maps strategy -> ACTIVE | INACTIVE (Redis primary, in-memory fallback)
  - Regime-to-Strategy Mapper: activates/deactivates on market-regimes events
  - Publishes ProposedTrade (unsized) to proposed-trades topic
  - RL weights from Redis key strategy_weights applied at proposal time

Usage:
    python scripts/strategy_engine.py          # run consumer loop
    python scripts/strategy_engine.py --dry-run  # print events, don't publish
    python scripts/strategy_engine.py --test     # run self-test
"""
import argparse
import json
import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

KAFKA_BOOTSTRAP = "localhost:19092"
REDIS_HOST      = "localhost"
REDIS_PORT      = 6379
REDIS_DB        = 0
REDIS_KEY_REGISTRY = "strategy_registry"
REDIS_KEY_WEIGHTS  = "strategy_weights"

# Topics
TOPIC_ALPHA_IN     = "alpha-signals"
TOPIC_REGIMES_IN   = "market-regimes"
TOPIC_PROPOSED_OUT = "proposed-trades"

# ── Strategy Registry (in-memory seed — Redis is authoritative when available) ─
_REGISTRY_LOCK = threading.Lock()
_STRATEGY_REGISTRY = {
    "SMA50x200": {
        "state": "ACTIVE",
        "suitable_regimes": ["Bull-Quiet", "Bull-Volatile", "UNKNOWN"],
        "unsuitable_regimes": ["Bear-Quiet", "Bear-Volatile"],
        "weight": 0.7,
    },
    "BBands-MeanRevert": {
        "state": "INACTIVE",
        "suitable_regimes": ["Bear-Quiet", "Bear-Volatile"],
        "unsuitable_regimes": ["Bull-Quiet", "Bull-Volatile"],
        "weight": 0.3,
    },
}

_current_regime = "UNKNOWN"

# ── Redis registry helpers ────────────────────────────────────────────────────

def _get_redis():
    try:
        import redis
        r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB,
                        socket_connect_timeout=1, socket_timeout=1)
        r.ping()
        return r
    except Exception:
        return None


def _load_registry_from_redis(r) -> None:
    """Merge Redis registry into in-memory dict (Redis wins on conflict)."""
    try:
        raw = r.get(REDIS_KEY_REGISTRY)
        if raw:
            remote = json.loads(raw)
            with _REGISTRY_LOCK:
                for name, entry in remote.items():
                    if name in _STRATEGY_REGISTRY:
                        _STRATEGY_REGISTRY[name].update(entry)
                    else:
                        _STRATEGY_REGISTRY[name] = entry
            log.info("Loaded registry from Redis: %d strategies", len(remote))
    except Exception as e:
        log.warning("Redis registry load failed: %s", e)


def _save_registry_to_redis(r) -> None:
    try:
        with _REGISTRY_LOCK:
            snapshot = {k: dict(v) for k, v in _STRATEGY_REGISTRY.items()}
        r.set(REDIS_KEY_REGISTRY, json.dumps(snapshot))
    except Exception as e:
        log.warning("Redis registry save failed: %s", e)


def _load_weights_from_redis(r) -> dict:
    """Returns {strategy: weight} from Redis strategy_weights key."""
    try:
        raw = r.get(REDIS_KEY_WEIGHTS)
        if raw:
            return json.loads(raw)
    except Exception as e:
        log.warning("Redis weights load failed: %s", e)
    return {}


def get_strategy_state(strategy: str) -> str:
    with _REGISTRY_LOCK:
        entry = _STRATEGY_REGISTRY.get(strategy)
        if entry is None:
            return "UNKNOWN"
        return entry["state"]


def apply_regime(regime: str) -> dict:
    """
    Activate/deactivate strategies based on regime label.
    Returns dict of { strategy: new_state } for changed strategies.
    """
    global _current_regime
    changes = {}
    with _REGISTRY_LOCK:
        _current_regime = regime
        for name, entry in _STRATEGY_REGISTRY.items():
            if regime in entry.get("unsuitable_regimes", []):
                new_state = "INACTIVE"
            elif regime in entry.get("suitable_regimes", []):
                new_state = "ACTIVE"
            else:
                new_state = entry["state"]   # no change

            if new_state != entry["state"]:
                old = entry["state"]
                entry["state"] = new_state
                changes[name] = new_state
                log.info("Regime %s: strategy %s %s -> %s", regime, name, old, new_state)
    return changes


def set_strategy_state(strategy: str, state: str) -> bool:
    """Manual override — returns False if strategy unknown."""
    with _REGISTRY_LOCK:
        if strategy not in _STRATEGY_REGISTRY:
            return False
        _STRATEGY_REGISTRY[strategy]["state"] = state
        log.info("Manual override: %s -> %s", strategy, state)
        return True


# ── Proposed trade builder ────────────────────────────────────────────────────

def build_proposed_trade(alpha_msg: dict, rl_weights: dict | None = None) -> dict | None:
    """
    Given an alpha signal, check strategy state and build ProposedTrade.
    Returns None if strategy is INACTIVE.
    rl_weights: optional {strategy: weight} from RL meta-agent via Redis.
    """
    strategy = alpha_msg.get("strategy", "")
    if get_strategy_state(strategy) != "ACTIVE":
        log.debug("Strategy %s INACTIVE — skipping signal for %s",
                  strategy, alpha_msg.get("uii"))
        return None

    # RL-assigned weight (falls back to registry weight, then 1.0)
    with _REGISTRY_LOCK:
        reg_weight = _STRATEGY_REGISTRY.get(strategy, {}).get("weight", 1.0)
    weight = (rl_weights or {}).get(strategy, reg_weight)

    return {
        "uii":        alpha_msg["uii"],
        "strategy":   strategy,
        "signal":     float(alpha_msg["signal"]),
        "confidence": float(alpha_msg.get("confidence", 0.5)),
        "ts_signal":  alpha_msg.get("ts", datetime.now(timezone.utc).isoformat()),
        "ts_proposed": datetime.now(timezone.utc).isoformat(),
        "regime":     _current_regime,
        "weight":     round(weight, 4),   # RL-assigned allocation weight
        "quantity":   None,
        "notional":   None,
    }


# ── Kafka helpers ─────────────────────────────────────────────────────────────

def _make_consumer(group_id: str = "strategy-engine"):
    from kafka import KafkaConsumer
    return KafkaConsumer(
        TOPIC_ALPHA_IN,
        TOPIC_REGIMES_IN,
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


# ── Main consumer loop ────────────────────────────────────────────────────────

def run(dry_run: bool = False, max_messages: int = 0):
    """
    Consume alpha-signals and market-regimes; publish proposed-trades.
    max_messages=0 means run until SIGTERM.
    """
    # Sync strategy registry from Redis at startup
    redis_client = _get_redis()
    if redis_client:
        _load_registry_from_redis(redis_client)
        log.info("Connected to Redis — registry synced")
    else:
        log.warning("Redis unavailable — using in-memory registry only")

    consumer = _make_consumer()
    producer = _make_producer() if not dry_run else None
    processed = 0
    rl_weights: dict = {}
    _last_weight_refresh = 0.0

    log.info("Strategy engine running (dry_run=%s). Topics: %s, %s",
             dry_run, TOPIC_ALPHA_IN, TOPIC_REGIMES_IN)

    _stop = threading.Event()

    def _sigterm(*_):
        log.info("SIGTERM received — shutting down")
        _stop.set()

    signal.signal(signal.SIGTERM, _sigterm)
    signal.signal(signal.SIGINT,  _sigterm)

    try:
        for msg in consumer:
            if _stop.is_set():
                break

            # Refresh RL weights from Redis every 30 seconds
            now = time.monotonic()
            if redis_client and (now - _last_weight_refresh) > 30:
                rl_weights = _load_weights_from_redis(redis_client)
                _last_weight_refresh = now

            topic = msg.topic
            payload = msg.value

            if topic == TOPIC_REGIMES_IN:
                regime = payload.get("regime", "UNKNOWN")
                changes = apply_regime(regime)
                log.info("Regime update: %s (changed %d strategies)", regime, len(changes))
                if redis_client:
                    _save_registry_to_redis(redis_client)

            elif topic == TOPIC_ALPHA_IN:
                proposed = build_proposed_trade(payload, rl_weights=rl_weights)
                if proposed is None:
                    continue

                log.info("ProposedTrade: %s signal=%.0f conf=%.2f regime=%s weight=%.2f",
                         proposed["uii"], proposed["signal"],
                         proposed["confidence"], proposed["regime"],
                         proposed.get("weight", 1.0))

                if dry_run:
                    print(json.dumps(proposed, indent=2))
                else:
                    producer.send(
                        TOPIC_PROPOSED_OUT,
                        value=proposed,
                        key=proposed["uii"].encode(),
                    )
                    producer.flush()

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
    print("Strategy Engine self-test")
    print("-" * 40)

    # Test 1: Default state
    assert get_strategy_state("SMA50x200") == "ACTIVE"
    print("[PASS] SMA50x200 starts ACTIVE")

    # Test 2: Bear regime deactivates SMA50x200
    changes = apply_regime("Bear-Volatile")
    assert _STRATEGY_REGISTRY["SMA50x200"]["state"] == "INACTIVE"
    assert "SMA50x200" in changes
    print("[PASS] Bear-Volatile deactivates SMA50x200")

    # Test 3: ProposedTrade blocked when INACTIVE
    alpha = {"uii": "EQ.US.AAPL", "strategy": "SMA50x200",
             "signal": 1.0, "confidence": 0.8, "ts": "2025-01-01T00:00:00Z"}
    result = build_proposed_trade(alpha)
    assert result is None
    print("[PASS] ProposedTrade blocked for INACTIVE strategy")

    # Test 4: Bull regime re-activates
    apply_regime("Bull-Quiet")
    assert _STRATEGY_REGISTRY["SMA50x200"]["state"] == "ACTIVE"
    result = build_proposed_trade(alpha)
    assert result is not None
    assert result["signal"] == 1.0
    print("[PASS] ProposedTrade produced after Bull-Quiet activation")

    # Test 5: Manual override
    ok = set_strategy_state("SMA50x200", "INACTIVE")
    assert ok
    assert get_strategy_state("SMA50x200") == "INACTIVE"
    print("[PASS] Manual override works")

    # Test 6: RL weight applied to ProposedTrade
    set_strategy_state("SMA50x200", "ACTIVE")
    result = build_proposed_trade(alpha, rl_weights={"SMA50x200": 0.42})
    assert result is not None
    assert abs(result["weight"] - 0.42) < 1e-9, f"Expected weight 0.42, got {result['weight']}"
    print("[PASS] RL weight applied to ProposedTrade")

    print("-" * 40)
    print("All tests passed.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                        help="Print ProposedTrades without publishing")
    parser.add_argument("--test", action="store_true",
                        help="Run self-tests and exit")
    parser.add_argument("--max-messages", type=int, default=0,
                        help="Stop after N alpha-signal messages (0=infinite)")
    args = parser.parse_args()

    if args.test:
        _run_tests()
        return

    run(dry_run=args.dry_run, max_messages=args.max_messages)


if __name__ == "__main__":
    main()
