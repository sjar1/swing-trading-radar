"""Validate a one-share Bot 2 strategy handoff without broker or database access."""

from datetime import date
from decimal import Decimal, InvalidOperation

from intraday_single_order_transport import TransportBlocked, validate_order


def preview_handoff(scan):
    if scan.get("mode") != "PAPER_DRY_RUN" or scan.get("orders_submitted") != 0:
        raise ValueError("unexpected scanner mode")
    result = {"status": "scanner_not_ready", "preview": None, "rejections": []}
    if scan.get("status") != "scanned":
        return result

    capacity = scan["starting_capacity"]
    if capacity["open_positions"] or capacity["open_orders"]:
        return {**result, "status": "paper_account_not_flat"}

    session = date.fromisoformat(scan["session"]["date"]).isoformat()
    result["status"] = "no_valid_handoff"
    for signal in scan["signals"]:
        symbol = signal["symbol"]
        strategy = signal["strategy"]
        if strategy not in {"opening_range_breakout", "vwap_reclaim"}:
            result["rejections"].append({"symbol": symbol, "reason": "unsupported_strategy"})
            continue
        payload = {
            "symbol": symbol, "qty": "1", "side": "buy", "type": "limit",
            "time_in_force": "day", "order_class": "bracket",
            "limit_price": signal["limit_price"],
            "stop_loss": signal["stop_loss"], "take_profit": signal["take_profit"],
            "client_order_id": "intraday-shadow-" + session,
        }
        try:
            validate_order(payload)
            limit = Decimal(payload["limit_price"])
            risk = limit - Decimal(payload["stop_loss"]["stop_price"])
            if risk > Decimal("1.00") or limit > Decimal(str(capacity["exposure"])):
                raise ValueError("one-share pilot capacity exceeded")
        except (TransportBlocked, InvalidOperation, ValueError, TypeError, KeyError):
            result["rejections"].append({"symbol": symbol, "reason": "invalid_pilot_bracket_or_capacity"})
            continue
        return {
            **result, "status": "preview_ready",
            "preview": {"strategy": strategy, "planned_risk": str(risk), "order": payload},
        }

    return result
