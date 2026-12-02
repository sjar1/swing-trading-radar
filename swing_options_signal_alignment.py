"""Read-only exact-underlying signal alignment; never approves option execution."""
from datetime import datetime, timezone

def signal_underlying_alignment(payload, underlying, now):
    if not isinstance(payload,dict) or not isinstance(underlying,str) or not underlying or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("Invalid alignment inputs")
    entries=payload.get("signals")
    if not isinstance(entries,list) or any(not isinstance(x,dict) for x in entries):
        raise ValueError("Malformed signals")
    generated=payload.get("generated_at")
    recent=False
    if isinstance(generated,str):
        try:
            dt=datetime.fromisoformat(generated.replace("Z","+00:00"))
            if dt.tzinfo is not None:
                age=(now.astimezone(timezone.utc)-dt.astimezone(timezone.utc)).total_seconds()
                recent=0<=age<=86400
        except ValueError:
            pass
    matched=[x for x in entries if x.get("ticker")==underlying]
    qualified=[x for x in matched if x.get("qualified") is True and x.get("strategy") in ("momentum","breakout","pullback")]
    return {"signal_underlying":underlying,
            "matching_underlying_stock_signals_count":len(matched),
            "qualified_matching_underlying_stock_signals_count":len(qualified) if recent else 0,
            "signal_underlying_data_recent_24h":recent,
            "option_direction_from_stock_signal_verified":False,
            "option_contract_signal_mapping_verified":False,
            "strategy_signal_verified":False,
            "execution_ready":False}
