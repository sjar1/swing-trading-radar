"""Read-only signal feed quality. This does not validate options direction."""
from datetime import datetime,timezone,date
from decimal import Decimal,InvalidOperation

def positive(v):
    try:
        d=Decimal(str(v))
        return d if d.is_finite() and d>0 else None
    except (InvalidOperation,ValueError,TypeError):
        return None

def signal_feed_quality(payload,underlying,now):
    if not isinstance(payload,dict) or not isinstance(underlying,str) or not underlying or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("Invalid signal quality inputs")
    entries=payload.get("signals")
    if not isinstance(entries,list) or any(not isinstance(x,dict) for x in entries):
        raise ValueError("Invalid signal entries")
    duplicate=missing_ticker=invalid_price=invalid_date=future_date=qualified_unknown=0
    seen=set()
    for s in entries:
        ticker=s.get("ticker")
        if not isinstance(ticker,str) or not ticker.strip():
            missing_ticker+=1
        elif ticker in seen:
            duplicate+=1
        else:
            seen.add(ticker)
        if positive(s.get("price")) is None:
            invalid_price+=1
        try:
            raw=s.get("date")
            if not isinstance(raw,str):
                raise ValueError("No date")
            d=date.fromisoformat(raw)
            if d>now.astimezone(timezone.utc).date():
                future_date+=1
        except (ValueError,TypeError):
            invalid_date+=1
        if s.get("qualified") is True and s.get("strategy") not in ("momentum","breakout","pullback"):
            qualified_unknown+=1
    matches=[s for s in entries if s.get("ticker")==underlying]
    return {"signal_feed_entries_count":len(entries),
            "signal_feed_duplicate_ticker_count":duplicate,
            "signal_feed_missing_ticker_count":missing_ticker,
            "signal_feed_invalid_price_count":invalid_price,
            "signal_feed_invalid_date_count":invalid_date,
            "signal_feed_future_date_count":future_date,
            "signal_feed_qualified_unknown_strategy_count":qualified_unknown,
            "signal_feed_underlying_rows_count":len(matches),
            "signal_feed_integrity_verified":False,
            "option_direction_from_stock_signal_verified":False,
            "strategy_signal_verified":False,
            "execution_ready":False}
