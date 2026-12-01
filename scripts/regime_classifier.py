"""
Sprint 4 — Task 4.1
HMM Market Regime Classifier.

Reads daily close prices from ClickHouse `default.technical_candles`,
fits a 4-state Gaussian HMM (or falls back to a simple threshold classifier),
maps states to regime labels, publishes events to Kafka `market-regimes`,
and persists results to `platform.regime_log`.

Regime labels: Bull-Quiet, Bull-Volatile, Bear-Quiet, Bear-Volatile

Usage:
    python scripts/regime_classifier.py           # loop every 60 s
    python scripts/regime_classifier.py --once    # classify once and exit
    python scripts/regime_classifier.py --test    # self-test (no external connections)
"""
import argparse
import json
import logging
import math
import statistics
import sys
import time
from datetime import datetime, timezone

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

KAFKA_BOOTSTRAP = "localhost:19092"
TOPIC_REGIME_OUT = "market-regimes"
CH_HOST = "localhost"
CH_PORT = 19000
PG_DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"
REGIME_INTERVAL_S = 60
HMM_LOOKBACK = 60       # trading days
HMM_STATES = 4
ROLLING_WINDOW = 20     # days for return/vol rolling window
ANN_FACTOR = math.sqrt(252)

REGIME_LABELS = ["Bull-Quiet", "Bull-Volatile", "Bear-Quiet", "Bear-Volatile"]

# ---------------------------------------------------------------------------
# ClickHouse helpers
# ---------------------------------------------------------------------------

def _fetch_prices(uii: str) -> list[float]:
    """Return up to HMM_LOOKBACK+1 daily close prices (oldest→newest)."""
    from clickhouse_driver import Client as CHClient  # type: ignore

    ch = CHClient(host=CH_HOST, port=CH_PORT, user="default", password="")
    rows = ch.execute(
        """
        SELECT close
        FROM default.technical_candles
        WHERE uii = %(uii)s AND timeframe = '1d'
        ORDER BY ts DESC
        LIMIT %(lim)s
        """,
        {"uii": uii, "lim": HMM_LOOKBACK + 1},
    )
    prices = [float(r[0]) for r in rows]
    prices.reverse()   # oldest first
    return prices


# ---------------------------------------------------------------------------
# Feature computation
# ---------------------------------------------------------------------------

def _log_returns(prices: list[float]) -> list[float]:
    """Compute daily log returns from a price series."""
    rets = []
    for i in range(1, len(prices)):
        if prices[i - 1] > 0 and prices[i] > 0:
            rets.append(math.log(prices[i] / prices[i - 1]))
        else:
            rets.append(0.0)
    return rets


def _compute_features(prices: list[float]) -> tuple[float, float]:
    """
    Return (mean_daily_return, annualised_volatility) over the last
    ROLLING_WINDOW days of the supplied price series.
    """
    rets = _log_returns(prices)
    window_rets = rets[-ROLLING_WINDOW:] if len(rets) >= ROLLING_WINDOW else rets
    if not window_rets:
        return 0.0, 0.0
    mean_ret = statistics.mean(window_rets)
    if len(window_rets) >= 2:
        ann_vol = statistics.stdev(window_rets) * ANN_FACTOR
    else:
        ann_vol = 0.0
    return mean_ret, ann_vol


# ---------------------------------------------------------------------------
# Fallback threshold classifier
# ---------------------------------------------------------------------------

def _fallback_classify(mean_ret: float, ann_vol: float, median_vol: float) -> str:
    """
    Simple 2×2 threshold classifier used when hmmlearn is unavailable.

    - Return > 0  → Bull, else Bear
    - Vol > median_vol → Volatile, else Quiet
    """
    direction = "Bull" if mean_ret > 0 else "Bear"
    vol_label = "Volatile" if ann_vol > median_vol else "Quiet"
    return f"{direction}-{vol_label}"


# ---------------------------------------------------------------------------
# HMM classifier
# ---------------------------------------------------------------------------

def _map_states_to_labels(means: list[tuple[float, float]]) -> dict[int, str]:
    """
    Map HMM state indices to regime labels by sorting on (mean_return, mean_vol).

    Strategy:
      - Sort by mean return descending; break ties by volatility ascending.
      - Top-half returns → Bull; Bottom-half → Bear.
      - Within each pair, lower vol → Quiet, higher vol → Volatile.
    """
    # means: list of (mean_ret, mean_vol) indexed by state id
    indexed = sorted(enumerate(means), key=lambda x: (x[1][0], -x[1][1]), reverse=True)
    # indexed[0] = highest return; indexed[-1] = lowest return
    bull_states = indexed[:2]   # top 2 by return
    bear_states = indexed[2:]   # bottom 2 by return

    mapping: dict[int, str] = {}
    # Within bull: lower vol = Quiet, higher vol = Volatile
    bull_sorted = sorted(bull_states, key=lambda x: x[1][1])  # asc by vol
    mapping[bull_sorted[0][0]] = "Bull-Quiet"
    mapping[bull_sorted[1][0]] = "Bull-Volatile"

    bear_sorted = sorted(bear_states, key=lambda x: x[1][1])  # asc by vol
    mapping[bear_sorted[0][0]] = "Bear-Quiet"
    mapping[bear_sorted[1][0]] = "Bear-Volatile"

    return mapping


def _fit_hmm(prices: list[float]) -> tuple[str, float]:
    """
    Fit a 4-state Gaussian HMM on daily log returns.

    Returns (regime_label, confidence) where confidence is the probability
    of the most-recent state according to the final posterior.

    Falls back to threshold classifier if hmmlearn is unavailable or the
    series is too short.
    """
    rets = _log_returns(prices)
    if len(rets) < ROLLING_WINDOW + 1:
        log.warning("Too few returns (%d) for HMM; using fallback", len(rets))
        mean_ret, ann_vol = _compute_features(prices)
        return _fallback_classify(mean_ret, ann_vol, 0.15), 1.0

    try:
        import numpy as np  # type: ignore
        from hmmlearn import hmm as hmmlib  # type: ignore

        X = np.array(rets).reshape(-1, 1)
        model = hmmlib.GaussianHMM(
            n_components=HMM_STATES,
            covariance_type="full",
            n_iter=100,
            random_state=42,
        )
        model.fit(X)

        # Posterior state probabilities for each observation
        log_proba = model.predict_proba(X)
        last_proba = log_proba[-1]           # shape (n_states,)
        current_state = int(last_proba.argmax())
        confidence = float(last_proba[current_state])

        # Build (mean_return, mean_vol) per state
        state_means: list[tuple[float, float]] = []
        for s in range(HMM_STATES):
            m = float(model.means_[s][0])
            cov = float(model.covars_[s][0][0]) if model.covariance_type == "full" else float(model.covars_[s][0])
            v = math.sqrt(max(cov, 0.0)) * ANN_FACTOR
            state_means.append((m, v))

        label_map = _map_states_to_labels(state_means)
        return label_map[current_state], confidence

    except ImportError:
        log.info("hmmlearn not available; using fallback classifier")
        mean_ret, ann_vol = _compute_features(prices)
        # estimate a rough median vol from all rolling windows
        rets_all = _log_returns(prices)
        vols = []
        for i in range(ROLLING_WINDOW, len(rets_all) + 1):
            w = rets_all[i - ROLLING_WINDOW:i]
            if len(w) >= 2:
                vols.append(statistics.stdev(w) * ANN_FACTOR)
        median_vol = statistics.median(vols) if vols else 0.15
        return _fallback_classify(mean_ret, ann_vol, median_vol), 1.0

    except Exception as exc:  # noqa: BLE001
        log.error("HMM fit failed (%s); using fallback", exc)
        mean_ret, ann_vol = _compute_features(prices)
        return _fallback_classify(mean_ret, ann_vol, 0.15), 1.0


# ---------------------------------------------------------------------------
# Kafka publishing
# ---------------------------------------------------------------------------

def _build_producer():
    from confluent_kafka import Producer  # type: ignore

    return Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})


def _publish_regime(producer, uii: str, regime: str, confidence: float) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = json.dumps(
        {"uii": uii, "regime": regime, "confidence": round(confidence, 4), "ts": ts}
    ).encode()
    producer.produce(TOPIC_REGIME_OUT, value=payload)
    producer.poll(0)
    log.info("Published regime %s → %s (conf=%.2f)", uii, regime, confidence)


# ---------------------------------------------------------------------------
# PostgreSQL persistence
# ---------------------------------------------------------------------------

def _persist_regime(uii: str, regime: str, confidence: float) -> None:
    import psycopg2  # type: ignore

    ts = datetime.now(timezone.utc)
    conn = psycopg2.connect(PG_DSN)
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO platform.regime_log (uii, regime, confidence, classified_at)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (uii, regime, confidence, ts),
                )
    finally:
        conn.close()
    log.info("Persisted regime_log: %s %s", uii, regime)


# ---------------------------------------------------------------------------
# Asset registry
# ---------------------------------------------------------------------------

def _get_all_uiis() -> list[str]:
    import psycopg2  # type: ignore

    conn = psycopg2.connect(PG_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT uii FROM platform.asset_registry ORDER BY uii")
            return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Core classify logic
# ---------------------------------------------------------------------------

def _classify_uii(uii: str, producer) -> None:
    """Fetch, classify, publish, and persist one UII."""
    try:
        prices = _fetch_prices(uii)
        if len(prices) < 2:
            log.warning("Insufficient price data for %s (%d rows); skipping", uii, len(prices))
            return
        regime, confidence = _fit_hmm(prices)
        _publish_regime(producer, uii, regime, confidence)
        _persist_regime(uii, regime, confidence)
    except Exception as exc:  # noqa: BLE001
        log.error("Error classifying %s: %s", uii, exc)


# ---------------------------------------------------------------------------
# Entry-point modes
# ---------------------------------------------------------------------------

def run_once() -> None:
    uiis = _get_all_uiis()
    if not uiis:
        log.warning("No UIIs found in platform.asset_registry")
        return
    producer = _build_producer()
    for uii in uiis:
        _classify_uii(uii, producer)
    producer.flush()
    log.info("run_once complete — classified %d UIIs", len(uiis))


def run_loop() -> None:
    producer = _build_producer()
    log.info("Starting regime classification loop (interval=%ds)", REGIME_INTERVAL_S)
    while True:
        try:
            uiis = _get_all_uiis()
            for uii in uiis:
                _classify_uii(uii, producer)
            producer.flush()
        except Exception as exc:  # noqa: BLE001
            log.error("Loop iteration error: %s", exc)
        time.sleep(REGIME_INTERVAL_S)


# ---------------------------------------------------------------------------
# Self-test (no external connections)
# ---------------------------------------------------------------------------

def _run_tests() -> None:
    """
    Test 1: Fallback → Bear-Quiet on flat-down low-vol prices
    Test 2: Fallback → Bull-Volatile on up high-vol prices
    Test 3: _fit_hmm on 61 synthetic prices → one of REGIME_LABELS
    Test 4: _compute_features → ann_vol > 0 for random-walk prices
    """
    import random

    random.seed(0)
    failures = 0

    # ── Test 1: Bear-Quiet ──────────────────────────────────────────────────
    # Flat-to-declining prices, low volatility
    base = 100.0
    prices_down_quiet = []
    p = base
    for _ in range(62):
        p *= 0.9995  # tiny daily drift down
        prices_down_quiet.append(p)

    mean_ret, ann_vol = _compute_features(prices_down_quiet)
    # median_vol set above ann_vol so we always land in Quiet
    result1 = _fallback_classify(mean_ret, ann_vol, ann_vol * 2)
    ok1 = result1 == "Bear-Quiet"
    print(f"[{'PASS' if ok1 else 'FAIL'}] Test 1 — Fallback Bear-Quiet: got '{result1}'")
    if not ok1:
        failures += 1

    # ── Test 2: Bull-Volatile ───────────────────────────────────────────────
    # Deterministic: alternating +8%/-5% → net positive drift, high daily vol
    # Each pair: 1.08 * 0.95 = 1.026 (> 1 → Bull); swings give high vol
    prices_up_vol = [100.0]
    mults = [1.08, 0.95]
    for i in range(61):
        prices_up_vol.append(prices_up_vol[-1] * mults[i % 2])

    mean_ret2, ann_vol2 = _compute_features(prices_up_vol)
    # median_vol set below ann_vol so we land in Volatile
    result2 = _fallback_classify(mean_ret2, ann_vol2, ann_vol2 * 0.5)
    ok2 = result2 == "Bull-Volatile"
    print(f"[{'PASS' if ok2 else 'FAIL'}] Test 2 — Fallback Bull-Volatile: got '{result2}'")
    if not ok2:
        failures += 1

    # ── Test 3: HMM or fallback on 61 synthetic prices → valid label ────────
    prices_rw = [100.0]
    for _ in range(60):
        prices_rw.append(prices_rw[-1] * (1 + random.gauss(0, 0.01)))

    regime3, conf3 = _fit_hmm(prices_rw)
    ok3 = regime3 in REGIME_LABELS and 0.0 <= conf3 <= 1.0
    print(
        f"[{'PASS' if ok3 else 'FAIL'}] Test 3 — HMM/fallback on 61 prices: "
        f"got '{regime3}' conf={conf3:.2f}"
    )
    if not ok3:
        failures += 1

    # ── Test 4: ann_vol > 0 for random-walk prices ──────────────────────────
    prices_rw2 = [50.0]
    for _ in range(30):
        prices_rw2.append(prices_rw2[-1] * (1 + random.gauss(0, 0.015)))

    _, ann_vol4 = _compute_features(prices_rw2)
    ok4 = ann_vol4 > 0.0
    print(
        f"[{'PASS' if ok4 else 'FAIL'}] Test 4 — Feature computation ann_vol > 0: "
        f"got {ann_vol4:.4f}"
    )
    if not ok4:
        failures += 1

    print()
    if failures == 0:
        print("All 4 tests passed.")
    else:
        print(f"{failures} test(s) FAILED.")
        sys.exit(1)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="HMM Market Regime Classifier")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--test",
        action="store_true",
        help="Run self-test without external connections and exit",
    )
    group.add_argument(
        "--once",
        action="store_true",
        help="Classify all UIIs from asset_registry once and exit",
    )
    args = parser.parse_args()

    if args.test:
        _run_tests()
    elif args.once:
        run_once()
    else:
        run_loop()


if __name__ == "__main__":
    main()
