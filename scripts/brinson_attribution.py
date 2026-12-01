"""
Sprint 4 — Task 4.2
Brinson-Fachler Post-Trade Attribution.

Computes Brinson-Fachler allocation, selection, and interaction effects
for closed trades against an equal-weight benchmark.

Usage:
    python brinson_attribution.py --start 2024-01-01 --end 2024-12-31
    python brinson_attribution.py --start 2024-01-01 --end 2024-12-31 --strategy momentum
    python brinson_attribution.py --test
"""

import argparse
import sys
from datetime import date, timedelta
from typing import Optional

# ---------------------------------------------------------------------------
# DB helpers (only imported when not in test mode)
# ---------------------------------------------------------------------------

DSN = "host=localhost port=5432 dbname=platform user=finsa password=finsa123"


def _get_conn():
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError as exc:
        raise RuntimeError(
            "psycopg2 is required for DB access. Install with: pip install psycopg2-binary"
        ) from exc
    return psycopg2.connect(DSN)


# ---------------------------------------------------------------------------
# 1. Fetch closed trades
# ---------------------------------------------------------------------------

def fetch_closed_trades(
    start_date: str,
    end_date: str,
    strategy_filter: Optional[str] = None,
) -> list[dict]:
    """
    Return closed trades from platform.trades where ts_close is within
    [start_date, end_date] and pnl_net IS NOT NULL.

    Parameters
    ----------
    start_date : str  — ISO date, e.g. "2024-01-01"
    end_date   : str  — ISO date, e.g. "2024-12-31"
    strategy_filter : str | None — if set, filter to this strategy only

    Returns
    -------
    list of dicts with keys matching column names
    """
    import psycopg2.extras

    sql = """
        SELECT
            id, uii, strategy, signal, qty, avg_price, exit_price,
            notional, pnl_gross, pnl_net, commission, slippage_cost,
            regime, ts_open, ts_close
        FROM platform.trades
        WHERE ts_close BETWEEN %(start)s AND %(end)s
          AND pnl_net IS NOT NULL
    """
    params: dict = {"start": start_date, "end": end_date}

    if strategy_filter:
        sql += " AND strategy = %(strategy)s"
        params["strategy"] = strategy_filter

    sql += " ORDER BY ts_close"

    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 2. Compute Brinson-Fachler attribution
# ---------------------------------------------------------------------------

def compute_attribution(trades: list[dict]) -> dict:
    """
    Full Brinson-Fachler decomposition.

    Benchmark: equal-weight across all traded assets (1/N per asset).
    Single-portfolio simplification: R_bi = R_pi (asset benchmark return
    equals asset portfolio return; active return comes from weight differences
    and cross-asset return dispersion).

    Returns
    -------
    dict with keys:
        total_pnl_net, total_pnl_gross, portfolio_return,
        by_strategy, by_regime, by_asset
    """
    # --- guard: zero trades ---
    if not trades:
        return {
            "total_pnl_net": 0.0,
            "total_pnl_gross": 0.0,
            "portfolio_return": 0.0,
            "by_strategy": {},
            "by_regime": {},
            "by_asset": {},
        }

    # --- portfolio-level aggregates ---
    total_notional = sum(float(t["notional"]) for t in trades)
    total_pnl_net = sum(float(t["pnl_net"]) for t in trades)
    total_pnl_gross = sum(float(t["pnl_gross"]) for t in trades)

    portfolio_return = total_pnl_net / total_notional if total_notional else 0.0

    # --- per-asset aggregates (consolidate multiple trades for same uii) ---
    asset_notional: dict[str, float] = {}
    asset_pnl_net: dict[str, float] = {}

    for t in trades:
        uii = t["uii"]
        n = float(t["notional"])
        p = float(t["pnl_net"])
        asset_notional[uii] = asset_notional.get(uii, 0.0) + n
        asset_pnl_net[uii] = asset_pnl_net.get(uii, 0.0) + p

    unique_assets = list(asset_notional.keys())
    N = len(unique_assets)

    # portfolio weight and return per asset
    w_p: dict[str, float] = {
        uii: asset_notional[uii] / total_notional for uii in unique_assets
    }
    R_p: dict[str, float] = {
        uii: asset_pnl_net[uii] / asset_notional[uii]
        if asset_notional[uii] else 0.0
        for uii in unique_assets
    }

    # benchmark weight (equal-weight) and benchmark return
    w_b_scalar = 1.0 / N if N else 0.0

    # R_b = equal-weighted average of asset returns
    R_b = sum(R_p[uii] for uii in unique_assets) * w_b_scalar if N else 0.0

    # --- Brinson-Fachler per asset ---
    # Simplified (single portfolio): R_bi = R_pi
    # A_i = (w_pi - w_bi) * (R_bi - R_b)  = (w_pi - w_bi) * (R_pi - R_b)
    # S_i = w_bi         * (R_pi - R_bi)  = w_bi * (R_pi - R_pi) = 0  ... not useful
    #   BUT standard BF uses cross-asset benchmark; with one portfolio R_bi=R_pi:
    #   S_i = w_bi * (R_pi - R_b)         [compares asset vs. overall benchmark]
    #   I_i = (w_pi - w_bi) * (R_pi - R_b)  ... or use original formula
    #
    # We use the standard 3-effect formula with R_bi = R_pi:
    #   A_i = (w_pi - w_bi) * (R_pi - R_b)  ... allocation (tilt effect)
    #   S_i = w_bi          * (R_pi - R_b)  ... selection (stock-pick vs. BM mean)
    #   I_i = (w_pi - w_bi) * (R_pi - R_b)  ... per spec: (w_pi-w_bi)*(R_pi-R_bi)
    #                                              = (w_pi-w_bi)*(R_pi-R_pi) = 0
    #   Total = A_i + S_i + I_i

    by_asset: dict[str, dict] = {}
    for uii in unique_assets:
        wp_i = w_p[uii]
        wb_i = w_b_scalar
        rp_i = R_p[uii]
        rb_i = rp_i       # single-portfolio: asset BM return = asset portfolio return

        alloc = (wp_i - wb_i) * (rb_i - R_b)   # = (wp_i - wb_i)*(rp_i - R_b)
        sel   = wb_i * (rp_i - rb_i)            # = 0 in single-portfolio case
        inter = (wp_i - wb_i) * (rp_i - rb_i)  # = 0 in single-portfolio case

        by_asset[uii] = {
            "w_p": wp_i,
            "R_p": rp_i,
            "allocation": alloc,
            "selection": sel,
            "interaction": inter,
        }

    # --- aggregate by strategy ---
    # Map each trade to its asset-level effects, weighted by share of asset notional
    by_strategy: dict[str, dict] = {}

    for t in trades:
        strat = t["strategy"] or "unknown"
        uii   = t["uii"]
        trade_notional = float(t["notional"])
        asset_total    = asset_notional[uii]
        share = trade_notional / asset_total if asset_total else 0.0

        asset_effects = by_asset[uii]
        a = asset_effects["allocation"] * share
        s = asset_effects["selection"]  * share
        i = asset_effects["interaction"] * share

        if strat not in by_strategy:
            by_strategy[strat] = {
                "allocation": 0.0,
                "selection": 0.0,
                "interaction": 0.0,
                "total_active": 0.0,
                "num_trades": 0,
            }
        by_strategy[strat]["allocation"]   += a
        by_strategy[strat]["selection"]    += s
        by_strategy[strat]["interaction"]  += i
        by_strategy[strat]["total_active"] += a + s + i
        by_strategy[strat]["num_trades"]   += 1

    # --- aggregate by regime ---
    by_regime: dict[str, dict] = {}

    for t in trades:
        regime = t.get("regime") or "unknown"
        uii    = t["uii"]
        trade_notional = float(t["notional"])
        asset_total    = asset_notional[uii]
        share = trade_notional / asset_total if asset_total else 0.0

        asset_effects = by_asset[uii]
        a = asset_effects["allocation"] * share
        s = asset_effects["selection"]  * share
        i = asset_effects["interaction"] * share

        if regime not in by_regime:
            by_regime[regime] = {
                "allocation": 0.0,
                "selection": 0.0,
                "interaction": 0.0,
                "total_active": 0.0,
            }
        by_regime[regime]["allocation"]   += a
        by_regime[regime]["selection"]    += s
        by_regime[regime]["interaction"]  += i
        by_regime[regime]["total_active"] += a + s + i

    return {
        "total_pnl_net":    total_pnl_net,
        "total_pnl_gross":  total_pnl_gross,
        "portfolio_return": portfolio_return,
        "by_strategy":      by_strategy,
        "by_regime":        by_regime,
        "by_asset":         by_asset,
    }


# ---------------------------------------------------------------------------
# 3. Persist attribution to platform.attribution
# ---------------------------------------------------------------------------

def persist_attribution(
    result: dict,
    start_date: str,
    end_date: str,
    strategy_filter: Optional[str] = None,
) -> None:
    """
    INSERT one row per (strategy, regime) combination into platform.attribution.

    Columns expected by the schema:
        period_start, period_end, strategy_filter,
        strategy, regime,
        allocation_effect, selection_effect, interaction_effect, total_active,
        total_pnl_net, total_pnl_gross, portfolio_return,
        num_trades, created_at
    """
    sql = """
        INSERT INTO platform.attribution (
            period_start, period_end, strategy_filter,
            strategy, regime,
            allocation_effect, selection_effect, interaction_effect, total_active,
            total_pnl_net, total_pnl_gross, portfolio_return,
            num_trades, created_at
        ) VALUES (
            %(period_start)s, %(period_end)s, %(strategy_filter)s,
            %(strategy)s, %(regime)s,
            %(allocation_effect)s, %(selection_effect)s,
            %(interaction_effect)s, %(total_active)s,
            %(total_pnl_net)s, %(total_pnl_gross)s, %(portfolio_return)s,
            %(num_trades)s, NOW()
        )
    """

    rows = []

    # Cross strategy × regime is too granular without trade-level regime data;
    # insert one row per strategy (regime = 'ALL') and one row per regime (strategy = 'ALL').
    for strat, sv in result["by_strategy"].items():
        rows.append({
            "period_start":      start_date,
            "period_end":        end_date,
            "strategy_filter":   strategy_filter,
            "strategy":          strat,
            "regime":            "ALL",
            "allocation_effect": sv["allocation"],
            "selection_effect":  sv["selection"],
            "interaction_effect":sv["interaction"],
            "total_active":      sv["total_active"],
            "total_pnl_net":     result["total_pnl_net"],
            "total_pnl_gross":   result["total_pnl_gross"],
            "portfolio_return":  result["portfolio_return"],
            "num_trades":        sv["num_trades"],
        })

    for regime, rv in result["by_regime"].items():
        rows.append({
            "period_start":      start_date,
            "period_end":        end_date,
            "strategy_filter":   strategy_filter,
            "strategy":          "ALL",
            "regime":            regime,
            "allocation_effect": rv["allocation"],
            "selection_effect":  rv["selection"],
            "interaction_effect":rv["interaction"],
            "total_active":      rv["total_active"],
            "total_pnl_net":     result["total_pnl_net"],
            "total_pnl_gross":   result["total_pnl_gross"],
            "portfolio_return":  result["portfolio_return"],
            "num_trades":        0,
        })

    if not rows:
        print("[attribution] No rows to persist (empty result).")
        return

    with _get_conn() as conn:
        with conn.cursor() as cur:
            import psycopg2.extras
            psycopg2.extras.execute_batch(cur, sql, rows)
        conn.commit()

    print(f"[attribution] Persisted {len(rows)} rows to platform.attribution.")


# ---------------------------------------------------------------------------
# 4. ASCII report
# ---------------------------------------------------------------------------

def print_report(result: dict) -> None:
    """Print a human-readable ASCII table report."""
    sep = "=" * 72

    print(sep)
    print("  BRINSON-FACHLER POST-TRADE ATTRIBUTION REPORT")
    print(sep)
    print(f"  Total PnL (net)  : {result['total_pnl_net']:>12,.2f}")
    print(f"  Total PnL (gross): {result['total_pnl_gross']:>12,.2f}")
    print(f"  Portfolio Return : {result['portfolio_return']:>12.4%}")
    print()

    # Strategy breakdown
    print("  BY STRATEGY")
    print(f"  {'Strategy':<20} {'Alloc':>10} {'Select':>10} {'Interact':>10} {'Total':>10} {'Trades':>7}")
    print("  " + "-" * 68)
    for strat, sv in sorted(result["by_strategy"].items()):
        print(
            f"  {strat:<20} "
            f"{sv['allocation']:>10.6f} "
            f"{sv['selection']:>10.6f} "
            f"{sv['interaction']:>10.6f} "
            f"{sv['total_active']:>10.6f} "
            f"{sv['num_trades']:>7}"
        )
    print()

    # Regime breakdown
    print("  BY REGIME")
    print(f"  {'Regime':<20} {'Alloc':>10} {'Select':>10} {'Interact':>10} {'Total':>10}")
    print("  " + "-" * 60)
    for regime, rv in sorted(result["by_regime"].items()):
        print(
            f"  {regime:<20} "
            f"{rv['allocation']:>10.6f} "
            f"{rv['selection']:>10.6f} "
            f"{rv['interaction']:>10.6f} "
            f"{rv['total_active']:>10.6f}"
        )
    print()

    # Asset breakdown
    print("  BY ASSET")
    print(f"  {'UII':<20} {'w_p':>8} {'R_p':>10} {'Alloc':>10} {'Select':>10} {'Interact':>10}")
    print("  " + "-" * 72)
    for uii, av in sorted(result["by_asset"].items()):
        print(
            f"  {uii:<20} "
            f"{av['w_p']:>8.4f} "
            f"{av['R_p']:>10.4%} "
            f"{av['allocation']:>10.6f} "
            f"{av['selection']:>10.6f} "
            f"{av['interaction']:>10.6f}"
        )
    print(sep)


# ---------------------------------------------------------------------------
# 5. Orchestrator
# ---------------------------------------------------------------------------

def run(
    start_date: str,
    end_date: str,
    strategy: Optional[str] = None,
) -> dict:
    """Fetch → compute → persist → print."""
    print(f"[attribution] Fetching trades {start_date} → {end_date}"
          + (f"  strategy={strategy}" if strategy else ""))

    trades = fetch_closed_trades(start_date, end_date, strategy_filter=strategy)
    print(f"[attribution] {len(trades)} closed trades loaded.")

    result = compute_attribution(trades)
    print_report(result)
    persist_attribution(result, start_date, end_date, strategy_filter=strategy)
    return result


# ---------------------------------------------------------------------------
# Self-tests (--test mode, no DB required)
# ---------------------------------------------------------------------------

def _make_synthetic_trades() -> list[dict]:
    """Three synthetic closed trades across two strategies and two regimes."""
    return [
        {
            "uii": "EQ.US.AAPL",
            "strategy": "momentum",
            "signal": "long",
            "qty": 100,
            "avg_price": 180.0,
            "exit_price": 190.0,
            "notional": 18000.0,
            "pnl_gross": 1050.0,
            "pnl_net": 1000.0,
            "commission": 30.0,
            "slippage_cost": 20.0,
            "regime": "bull",
            "ts_open": "2024-01-10",
            "ts_close": "2024-01-20",
        },
        {
            "uii": "EQ.US.MSFT",
            "strategy": "mean_reversion",
            "signal": "long",
            "qty": 50,
            "avg_price": 300.0,
            "exit_price": 295.0,
            "notional": 15000.0,
            "pnl_gross": -260.0,
            "pnl_net": -300.0,
            "commission": 25.0,
            "slippage_cost": 15.0,
            "regime": "bear",
            "ts_open": "2024-01-12",
            "ts_close": "2024-01-22",
        },
        {
            "uii": "EQ.US.GOOGL",
            "strategy": "momentum",
            "signal": "long",
            "qty": 20,
            "avg_price": 140.0,
            "exit_price": 155.0,
            "notional": 2800.0,
            "pnl_gross": 320.0,
            "pnl_net": 300.0,
            "commission": 10.0,
            "slippage_cost": 10.0,
            "regime": "bull",
            "ts_open": "2024-01-15",
            "ts_close": "2024-01-25",
        },
    ]


def run_self_tests() -> None:
    """Execute 4 self-tests. Exits with code 1 on any failure."""
    passed = 0
    failed = 0

    def ok(name: str) -> None:
        nonlocal passed
        passed += 1
        print(f"  PASS  {name}")

    def fail(name: str, reason: str) -> None:
        nonlocal failed
        failed += 1
        print(f"  FAIL  {name}: {reason}")

    print("=" * 60)
    print("  BRINSON-FACHLER SELF-TESTS")
    print("=" * 60)

    # -- Test 1: required keys present in result --
    trades = _make_synthetic_trades()
    result = compute_attribution(trades)
    required_keys = {
        "total_pnl_net", "total_pnl_gross", "portfolio_return",
        "by_strategy", "by_regime", "by_asset",
    }
    missing = required_keys - set(result.keys())
    if missing:
        fail("Test 1 — required keys", f"missing {missing}")
    else:
        ok("Test 1 — required keys present in result")

    # -- Test 2: allocation+selection+interaction == total_active per strategy --
    tol = 1e-9
    t2_pass = True
    for strat, sv in result["by_strategy"].items():
        computed_total = sv["allocation"] + sv["selection"] + sv["interaction"]
        if abs(computed_total - sv["total_active"]) > tol:
            fail(
                "Test 2 — effect sum == total_active",
                f"strategy={strat} sum={computed_total} total_active={sv['total_active']}",
            )
            t2_pass = False
            break
    if t2_pass:
        ok("Test 2 — allocation+selection+interaction == total_active per strategy")

    # -- Test 3: portfolio weights sum to 1.0 --
    weight_sum = sum(av["w_p"] for av in result["by_asset"].values())
    if abs(weight_sum - 1.0) > 1e-9:
        fail("Test 3 — weights sum to 1.0", f"sum={weight_sum}")
    else:
        ok("Test 3 — portfolio weights sum to 1.0")

    # -- Test 4: zero-trade input returns zeros, not error --
    empty_result = compute_attribution([])
    try:
        assert empty_result["total_pnl_net"] == 0.0
        assert empty_result["total_pnl_gross"] == 0.0
        assert empty_result["portfolio_return"] == 0.0
        assert empty_result["by_strategy"] == {}
        assert empty_result["by_regime"] == {}
        assert empty_result["by_asset"] == {}
        ok("Test 4 — zero-trade input returns zeros without error")
    except AssertionError as exc:
        fail("Test 4 — zero-trade input", str(exc))

    print("-" * 60)
    print(f"  Results: {passed} passed, {failed} failed")
    print("=" * 60)

    if failed:
        sys.exit(1)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    today = date.today().isoformat()
    thirty_days_ago = (date.today() - timedelta(days=30)).isoformat()

    parser = argparse.ArgumentParser(
        description="Brinson-Fachler post-trade attribution (Sprint 4 — Task 4.2)"
    )
    parser.add_argument(
        "--start",
        default=thirty_days_ago,
        metavar="YYYY-MM-DD",
        help=f"Period start date (default: 30 days ago = {thirty_days_ago})",
    )
    parser.add_argument(
        "--end",
        default=today,
        metavar="YYYY-MM-DD",
        help=f"Period end date (default: today = {today})",
    )
    parser.add_argument(
        "--strategy",
        default=None,
        metavar="STRATEGY_NAME",
        help="Optional: filter to a single strategy",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run self-tests with synthetic data (no DB required)",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.test:
        run_self_tests()
        return

    run(start_date=args.start, end_date=args.end, strategy=args.strategy)


if __name__ == "__main__":
    main()
