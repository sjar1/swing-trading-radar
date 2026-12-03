"""Review-only proposed GTC PAPER stops. Never submits, cancels, or replaces orders."""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

TERMINAL = frozenset(("canceled", "cancelled", "expired", "rejected", "filled", "done_for_day"))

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
        # History includes canceled/expired exits. Only currently active or
        # unknown-status sell orders block; terminal history is advisory.
        related = [leg for parent in open_orders if isinstance(parent, dict)
                   for leg in [parent, *(parent.get("legs") if isinstance(parent.get("legs"), list) else [])]
                   if isinstance(leg, dict) and leg.get("symbol") == ticker
                   and leg.get("side") == "sell"]
        conflicting = [o for o in related if str(o.get("status", "")).lower() not in TERMINAL]
        if len(matches) != 1:
            status = "POSITION_MISSING_OR_AMBIGUOUS"
        elif conflicting:
            status = "OPEN_SELL_ORDER_CONFLICT_REVIEW"
        else:
            try:
                qty = Decimal(str(matches[0]["qty"]))
                if not qty.is_finite():
                    status = "INVALID_QUANTITY"
                elif qty != Decimal(expected_qty):
                    status = "POSITION_QUANTITY_CHANGED_REVIEW"
                elif qty <= 0:
                    status = "INVALID_QUANTITY"
                else:
                    status = "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION"
            except (InvalidOperation, KeyError, TypeError, ValueError):
                status = "INVALID_QUANTITY"
        proposals.append({
            "ticker": ticker, "status": status, "mode": "PAPER_REVIEW_ONLY",
            "historical_qty": expected_qty, "candidate_stop": prior_stop,
            "price_validated": False, "ready_to_submit": False,
            "historical_terminal_sell_orders": sum(str(o.get("status", "")).lower() in TERMINAL for o in related),
            "proposed_order": ({
                "symbol": ticker, "qty": expected_qty, "side": "sell",
                "type": "stop", "time_in_force": "gtc", "stop_price": prior_stop
            } if status == "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION" else None),
            "order_submitted": False,
        })
    return {"mode": "PAPER_REVIEW_ONLY", "status": "MANUAL_REVIEW_REQUIRED",
            "orders_submitted": 0, "orders_cancelled": 0, "proposals": proposals,
            "warning": "Reference prices only. Recheck live positions, open orders and fresh quotes. No order is approved for execution by this plan."}


def validate_reference_quotes(plan, quotes, now=None, max_quote_age_seconds=120):
    """Read-only quote gate; never marks any order executable or approved.

    Quotes must be a mapping keyed by ticker with `bid` and `timestamp`.
    A fresh bid strictly above the stop is necessary, not sufficient, for
    submitting a sell stop. No network calls or order endpoints exist here.
    """
    now = now or datetime.now(timezone.utc)
    rows = []
    if not isinstance(plan, dict) or not isinstance(quotes, dict):
        return {"mode": "PAPER_REVIEW_ONLY", "all_quotes_valid": False,
                "orders_submitted": 0, "ready_to_submit": False, "rows": []}
    for item in plan.get("proposals", []):
        ticker = item.get("ticker")
        reason = "BROKER_POSITION_OR_ORDER_REVIEW_REQUIRED"
        valid = False
        if item.get("status") == "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION":
            quote = quotes.get(ticker)
            reason = "QUOTE_MISSING_OR_INVALID"
            if isinstance(quote, dict):
                try:
                    bid = Decimal(str(quote["bid"]))
                    stop = Decimal(str(item["candidate_stop"]))
                    stamp = datetime.fromisoformat(str(quote["timestamp"]).replace("Z", "+00:00"))
                    age = (now - stamp).total_seconds() if stamp.tzinfo else -1
                    if not bid.is_finite() or not stop.is_finite() or bid <= 0 or stop <= 0:
                        reason = "INVALID_PRICE"
                    elif not 0 <= age <= max_quote_age_seconds:
                        reason = "STALE_OR_FUTURE_QUOTE"
                    elif bid <= stop:
                        reason = "STOP_NOT_BELOW_CURRENT_BID"
                    else:
                        reason = "QUOTE_CHECK_PASSED_MANUAL_APPROVAL_REQUIRED"
                        valid = True
                except (ValueError, TypeError, KeyError, InvalidOperation, OverflowError):
                    pass
        rows.append({"ticker": ticker, "quote_check_passed": valid,
                     "reason": reason, "ready_to_submit": False})
    return {"mode": "PAPER_REVIEW_ONLY",
            "all_quotes_valid": bool(rows) and all(row["quote_check_passed"] for row in rows),
            "orders_submitted": 0, "orders_cancelled": 0,
            "ready_to_submit": False, "rows": rows}
