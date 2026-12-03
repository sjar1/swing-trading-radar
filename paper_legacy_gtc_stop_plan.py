"""Review-only proposed GTC PAPER stops. Never submits, cancels, or replaces orders."""
from decimal import Decimal, InvalidOperation

REFERENCE = {"SNAP": ("91", "5.55"), "NU": ("55", "12.10"),
             "LUNR": ("31", "10.68"), "WULF": ("27", "12.07")}


def propose(positions, open_orders):
    """Candidate stops from Dec. 2 reference prices; NOT live-quote validated."""
    if not isinstance(positions, list) or not isinstance(open_orders, list):
        return {"mode": "PAPER_REVIEW_ONLY", "status": "BLOCKED_INVALID_BROKER_SNAPSHOT",
                "orders_submitted": 0, "proposals": []}
    proposals = []
    for ticker, (expected_qty, prior_stop) in REFERENCE.items():
        matches = [p for p in positions if isinstance(p, dict) and p.get("symbol") == ticker]
        related = [o for o in open_orders if isinstance(o, dict) and
                   o.get("symbol") == ticker and o.get("side") == "sell"]
        if len(matches) != 1:
            status = "POSITION_MISSING_OR_AMBIGUOUS"
        elif related:
            status = "OPEN_SELL_ORDER_CONFLICT_REVIEW"
        else:
            try:
                qty = Decimal(str(matches[0]["qty"]))
                if qty != Decimal(expected_qty):
                    status = "POSITION_QUANTITY_CHANGED_REVIEW"
                elif qty <= 0:
                    status = "INVALID_QUANTITY"
                else:
                    status = "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION"
            except (InvalidOperation, KeyError, TypeError):
                status = "INVALID_QUANTITY"
        proposals.append({
            "ticker": ticker, "status": status, "mode": "PAPER_REVIEW_ONLY",
            "historical_qty": expected_qty, "candidate_stop": prior_stop,
            "price_validated": False, "ready_to_submit": False,
            "proposed_order": ({
                "symbol": ticker, "qty": expected_qty, "side": "sell",
                "type": "stop", "time_in_force": "gtc", "stop_price": prior_stop
            } if status == "REQUIRES_LIVE_QUOTE_AND_EXPLICIT_APPROVAL" else None),
            "order_submitted": False,
        })
    return {"mode": "PAPER_REVIEW_ONLY", "status": "MANUAL_REVIEW_REQUIRED",
            "orders_submitted": 0, "orders_cancelled": 0, "proposals": proposals,
            "warning": "Reference prices only. Recheck live positions, open orders and fresh quotes. No order is approved for execution by this plan."}
