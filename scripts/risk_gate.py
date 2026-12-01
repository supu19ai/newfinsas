"""
Sprint 3 — Task 3.3
gRPC Pre-Trade Risk Gate.

Pre-trade risk checks (synchronous, blocking) per the spec Section 4.3:
  - Max order notional
  - Max position notional (per instrument)
  - Daily loss limit (cumulative realized PnL today)
  - Max concentration (single-asset % of total notional)

Usage:
    python scripts/risk_gate.py          # start gRPC server on port 50051
    python scripts/risk_gate.py --test   # run self-test
"""
import argparse
import json
import logging
import sys
import threading
from concurrent import futures
from datetime import date
from math import isfinite

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

GRPC_PORT = 50051

# ── Risk limits (operator-tunable at startup) ─────────────────────────────────
PORTFOLIO_NAV = 1_000_000.0  # reference NAV for concentration denominator
LIMITS = {
    "max_order_notional":    50_000.0,   # USD per single order
    "max_position_notional": 200_000.0,  # USD per instrument at any time
    "daily_loss_limit":      10_000.0,   # USD loss allowed today (positive = limit)
    "max_concentration":     0.25,       # 25% of portfolio NAV per single order
}

# ── In-memory state (reset on restart; production would use Redis) ────────────
_lock = threading.Lock()
_state = {
    "positions":    {},   # uii -> current notional (signed)
    "daily_pnl":    0.0,  # realised PnL today (negative = loss)
    "pnl_date":     str(date.today()),
    "total_notional": 0.0,
}


def _refresh_date():
    today = str(date.today())
    if _state["pnl_date"] != today:
        _state["daily_pnl"] = 0.0
        _state["pnl_date"] = today


def check_order(uii: str, strategy: str, signal: float,
                quantity: float, notional: float, confidence: float
                ) -> dict:
    """Pure Python check — returns dict with approved, reason, adjusted_qty."""
    if not isfinite(notional) or notional <= 0:
        return {"approved": False, "reason": "invalid notional", "adjusted_qty": 0.0}

    with _lock:
        _refresh_date()

        # 1. Concentration check on raw (pre-reduction) notional vs portfolio NAV
        raw_conc = notional / PORTFOLIO_NAV
        if raw_conc > LIMITS["max_concentration"]:
            return {
                "approved": False,
                "reason": f"concentration {raw_conc:.1%} > limit {LIMITS['max_concentration']:.0%}",
                "adjusted_qty": 0.0,
            }

        # 2. Max single-order notional (reduce, don't reject)
        if notional > LIMITS["max_order_notional"]:
            adj = LIMITS["max_order_notional"]
            log.warning("Order %s notional %.0f > limit %.0f; reducing to %.0f",
                        uii, notional, LIMITS["max_order_notional"], adj)
            quantity = quantity * (adj / notional)
            notional = adj

        # 3. Daily loss limit
        if _state["daily_pnl"] <= -LIMITS["daily_loss_limit"]:
            return {
                "approved": False,
                "reason": f"daily loss limit hit: {_state['daily_pnl']:.0f}",
                "adjusted_qty": 0.0,
            }

        # 4. Max position notional per instrument (reduce, don't reject unless no headroom)
        current_pos = _state["positions"].get(uii, 0.0)
        new_pos = current_pos + signal * notional
        if abs(new_pos) > LIMITS["max_position_notional"]:
            headroom = LIMITS["max_position_notional"] - abs(current_pos)
            if headroom <= 0:
                return {
                    "approved": False,
                    "reason": f"position limit reached for {uii}",
                    "adjusted_qty": 0.0,
                }
            quantity = quantity * (headroom / notional)
            notional = headroom
            new_pos = current_pos + signal * notional
            log.warning("Position limit for %s: reducing qty to %.4f", uii, quantity)

        # All checks passed — update state
        _state["positions"][uii] = new_pos
        _state["total_notional"] = _state["total_notional"] + notional

        return {"approved": True, "reason": "", "adjusted_qty": round(quantity, 6)}


def record_pnl(pnl: float) -> None:
    """Call after a trade closes to update daily PnL tracking."""
    with _lock:
        _refresh_date()
        _state["daily_pnl"] += pnl


# ── gRPC server (optional — requires grpcio + generated stubs) ────────────────

def _start_grpc_server():
    try:
        import grpc
        from grpc_tools import protoc
    except ImportError:
        log.error("grpcio / grpcio-tools not installed. Install: pip install grpcio grpcio-tools")
        sys.exit(1)

    import os
    import subprocess

    proto_path = os.path.join(os.path.dirname(__file__), "proto", "risk_gate.proto")
    proto_dir  = os.path.join(os.path.dirname(__file__), "proto")
    out_dir    = os.path.join(os.path.dirname(__file__), "proto")

    # Compile proto → Python stubs if needed
    stub_file = os.path.join(out_dir, "risk_gate_pb2.py")
    if not os.path.exists(stub_file):
        log.info("Compiling proto stubs...")
        ret = protoc.main([
            "grpc_tools.protoc",
            f"--proto_path={proto_dir}",
            f"--python_out={out_dir}",
            f"--grpc_python_out={out_dir}",
            proto_path,
        ])
        if ret != 0:
            log.error("protoc failed")
            sys.exit(1)

    sys.path.insert(0, out_dir)
    import risk_gate_pb2
    import risk_gate_pb2_grpc

    class RiskGateServicer(risk_gate_pb2_grpc.RiskGateServicer):
        def CheckOrder(self, request, context):
            result = check_order(
                request.uii, request.strategy, request.signal,
                request.quantity, request.notional, request.confidence,
            )
            return risk_gate_pb2.OrderResponse(
                approved=result["approved"],
                reason=result["reason"],
                adjusted_qty=result["adjusted_qty"],
            )

        def GetLimits(self, request, context):
            return risk_gate_pb2.LimitsResponse(**LIMITS)

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    risk_gate_pb2_grpc.add_RiskGateServicer_to_server(RiskGateServicer(), server)
    server.add_insecure_port(f"[::]:{GRPC_PORT}")
    server.start()
    log.info("Risk gate gRPC server listening on port %d", GRPC_PORT)
    server.wait_for_termination()


# ── Fallback HTTP server (when grpcio not available) ─────────────────────────

def _start_http_server():
    """Thin HTTP shim so the pipeline works without grpcio installed."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import urllib.parse

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.info(fmt, *args)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            result = check_order(**body)
            payload = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", len(payload))
            self.end_headers()
            self.wfile.write(payload)

    srv = HTTPServer(("0.0.0.0", GRPC_PORT), Handler)
    log.info("Risk gate HTTP fallback listening on port %d", GRPC_PORT)
    srv.serve_forever()


# ── Self-test ─────────────────────────────────────────────────────────────────

def _run_tests():
    print("Risk Gate self-test")
    print("-" * 40)

    # Test 1: Normal approve
    r = check_order("EQ.US.AAPL", "SMA50x200", 1.0, 100.0, 15000.0, 0.8)
    assert r["approved"], f"Expected approve: {r}"
    print(f"[PASS] Normal order approved, qty={r['adjusted_qty']}")

    # Test 2: Oversized order gets reduced
    r = check_order("EQ.US.MSFT", "SMA50x200", 1.0, 500.0, 60000.0, 0.7)
    assert r["approved"], f"Expected partial approve: {r}"
    assert r["adjusted_qty"] < 500.0, "Should reduce qty"
    print(f"[PASS] Oversized order reduced to qty={r['adjusted_qty']:.2f}")

    # Test 3: Daily loss limit
    record_pnl(-11000.0)
    r = check_order("EQ.US.TSLA", "SMA50x200", -1.0, 10.0, 5000.0, 0.5)
    assert not r["approved"], f"Expected reject due to loss limit: {r}"
    print(f"[PASS] Daily loss limit blocked: {r['reason']}")

    # Reset daily PnL for further tests
    _state["daily_pnl"] = 0.0

    # Test 4: Concentration limit
    # Total notional already ~65000 from above, add huge single trade
    r = check_order("CR.XX.BTC", "SMA50x200", 1.0, 10.0, 999999.0, 0.9)
    assert not r["approved"], f"Expected concentration reject: {r}"
    print(f"[PASS] Concentration limit blocked: {r['reason']}")

    print("-" * 40)
    print("All tests passed.")


def main():
    global GRPC_PORT
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Run self-tests and exit")
    parser.add_argument("--http", action="store_true", help="Force HTTP fallback mode")
    parser.add_argument("--port", type=int, default=GRPC_PORT)
    args = parser.parse_args()

    GRPC_PORT = args.port

    if args.test:
        _run_tests()
        return

    if args.http:
        _start_http_server()
    else:
        try:
            import grpc  # noqa: F401
            _start_grpc_server()
        except ImportError:
            log.warning("grpcio not found — using HTTP fallback on port %d", GRPC_PORT)
            _start_http_server()


if __name__ == "__main__":
    main()
