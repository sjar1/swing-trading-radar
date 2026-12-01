"""Strict Alpaca FILL activity normalization for offline validation only.

Representative fixtures are synthetic; live semantics remain uncertified.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

class FillParseBlocked(ValueError):
    pass

def parse_fill(activity, expected_account_id):
    if not isinstance(activity,dict) or not isinstance(expected_account_id,str) or not expected_account_id.strip():
        raise FillParseBlocked("invalid_input")
    required=("id","order_id","symbol","side","qty","price","transaction_time")
    if any(not isinstance(activity.get(k),str) or not activity[k].strip() for k in required):
        raise FillParseBlocked("missing_or_invalid_field")
    if activity.get("activity_type")!="FILL":
        raise FillParseBlocked("non_fill_activity")
    side=activity["side"].lower()
    if side not in ("buy","sell") or activity["side"]!=side:
        raise FillParseBlocked("invalid_side")
    try:
        qty=Decimal(activity["qty"])
        price=Decimal(activity["price"])
    except InvalidOperation as exc:
        raise FillParseBlocked("invalid_decimal") from exc
    if not qty.is_finite() or not price.is_finite() or qty<=0 or price<=0:
        raise FillParseBlocked("invalid_amount")
    if -qty.as_tuple().exponent>8 or -price.as_tuple().exponent>8:
        raise FillParseBlocked("excess_precision")
    try:
        stamp=datetime.fromisoformat(activity["transaction_time"].replace("Z","+00:00"))
    except ValueError as exc:
        raise FillParseBlocked("invalid_timestamp") from exc
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise FillParseBlocked("timezone_required")
    return {"account_id":expected_account_id,"fill_id":activity["id"],
        "order_id":activity["order_id"],"symbol":activity["symbol"],
        "side":side,"quantity":qty,"price":price,
        "filled_at":stamp.astimezone(timezone.utc)}

def normalize_fills(activities,account_id):
    if not isinstance(activities,list):
        raise FillParseBlocked("invalid_activities")
    normalized=[]
    seen=set()
    for item in activities:
        fill=parse_fill(item,account_id)
        if fill["fill_id"] in seen:
            raise FillParseBlocked("duplicate_fill")
        seen.add(fill["fill_id"])
        normalized.append(fill)
    return normalized
