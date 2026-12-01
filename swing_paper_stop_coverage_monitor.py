"""Read-only broker-side coverage monitor for existing swing PAPER positions."""
import os
import sys
import json
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal, InvalidOperation
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked

ACTIVE = {"new", "accepted", "partially_filled", "held"}
STOP_TYPES = {"stop", "stop_limit", "trailing_stop"}

def quantity(value):
    try: q = Decimal(str(value))
    except (ValueError, TypeError, InvalidOperation): raise PaperReadOnlyBlocked("invalid_quantity") from None
    if not q.is_finite() or q < 0: raise PaperReadOnlyBlocked("invalid_quantity")
    return q

def inspect(env=None, factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0" or env.get("SWING_STOP_MONITOR") != "YES":
        raise PaperReadOnlyBlocked("monitor_not_authorized")
    expected = env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "").strip()
    if not expected: raise PaperReadOnlyBlocked("expected_identity_missing")
    transport = factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict) or not account.get("id") or expected in (account.get("id"), account.get("account_number")):
        raise PaperReadOnlyBlocked("account_identity_invalid")
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    orders = fetch_paper_evidence("/v2/orders", {"status": "open", "limit": 500, "nested": "true"}, transport)
    if not isinstance(positions, list) or not isinstance(orders, list) or len(orders) >= 500:
        raise PaperReadOnlyBlocked("incomplete_open_order_inventory")
    holdings = {}
    for p in positions:
        if not isinstance(p, dict) or not isinstance(p.get("symbol"), str) or p["symbol"] in holdings:
            raise PaperReadOnlyBlocked("invalid_positions")
        holdings[p["symbol"]] = quantity(p.get("qty"))
    coverage = {}
    seen = set()
    def consider(o):
        if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not o["id"]:
            raise PaperReadOnlyBlocked("invalid_order")
        if o["id"] in seen: return
        seen.add(o["id"])
        if o.get("side") == "sell" and o.get("type") in STOP_TYPES and o.get("status") in ACTIVE:
            symbol = o.get("symbol")
            if not isinstance(symbol, str) or not symbol: raise PaperReadOnlyBlocked("invalid_order_symbol")
            coverage[symbol] = coverage.get(symbol, Decimal(0)) + quantity(o.get("qty")) - quantity(o.get("filled_qty", "0"))
    for order in orders:
        consider(order)
        legs = order.get("legs") or []
        if not isinstance(legs, list): raise PaperReadOnlyBlocked("invalid_order_legs")
        for leg in legs: consider(leg)
    findings = []
    for symbol, held in sorted(holdings.items()):
        if held <= 0: continue
        protected = coverage.get(symbol, Decimal(0))
        findings.append({"symbol": symbol, "shares": str(held), "visible_stop_remaining": str(protected),
                         "coverage": "VISIBLE_FULL" if protected == held else "MISSING_OR_PARTIAL" if protected < held else "OVERLAPPING_STOP_ORDERS"})
    return findings

if __name__ == "__main__":
    try:
        findings = inspect()
        print("Swing PAPER stop monitor: READ ONLY")
        report = {"checked_at": datetime.now(timezone.utc).isoformat(), "source": "alpaca_paper_readonly", "findings": findings, "all_visible_full": bool(findings) and all(f["coverage"] == "VISIBLE_FULL" for f in findings)}
        output = os.environ.get("SWING_STOP_REPORT_PATH", "")
        if output:
            path = Path(output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")
        for f in findings:
            print(f["symbol"], "held:", f["shares"], "visible stop remaining:", f["visible_stop_remaining"], "status:", f["coverage"])
        if any(f["coverage"] != "VISIBLE_FULL" for f in findings):
            print("ALERT: Missing, partial or overlapping visible stop coverage; review Alpaca PAPER.")
            sys.exit(2)
        print("Visible quantities match; order activation, trigger behavior and fill price NOT GUARANTEED.")
    except PaperReadOnlyBlocked:
        print("Swing PAPER stop monitor: BLOCKED; coverage unverified.")
        sys.exit(1)
