"""Review-only proposed GTC PAPER stops. Never submits, cancels, or replaces orders."""
from decimal import Decimal, InvalidOperation

REFERENCE = {"SNAP": ("91", "5.03"), "NU": ("55", "11.38"),
             "LUNR": ("31", "9.13"), "WULF": ("27", "10.30")}


def propose(positions, open_orders):
    """Historical stop references are NOT validated against current market quotes."""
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
                    status = "REQUIRES_LIVE_QUOTE_AND_EXPLICIT_APPROVAL"
            except (InvalidOperation, KeyError, TypeError):
                status = "INVALID_QUANTITY"
        proposals.append({
            "ticker": ticker, "status": status, "mode": "PAPER_REVIEW_ONLY",
            "historical_qty": expected_qty, "historical_stop": prior_stop,
            "proposed_order": ({
                "symbol": ticker, "qty": expected_qty, "side": "sell",
                "type": "stop", "time_in_force": "gtc", "stop_price": prior_stop
            } if status == "REQUIRES_LIVE_QUOTE_AND_EXPLICIT_APPROVAL" else None),
            "order_submitted": False,
        })
    return {"mode": "PAPER_REVIEW_ONLY", "status": "MANUAL_REVIEW_REQUIRED",
            "orders_submitted": 0, "orders_cancelled": 0, "proposals": proposals,
            "warning": "Historical prices only. Recheck live positions, all open orders, quotes, buying power and stop validity before approval."}
