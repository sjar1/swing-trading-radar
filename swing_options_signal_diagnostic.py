"""Read-only signal freshness diagnostics; never authorizes option trades."""
from datetime import datetime, timezone, timedelta

def signal_diagnostic(payload, now):
    if not isinstance(payload, dict) or not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("Invalid signal inputs")
    entries = payload.get("signals")
    if not isinstance(entries, list) or any(not isinstance(x, dict) for x in entries):
        raise ValueError("Invalid signal entries")
    timestamp = payload.get("generated_at")
    age_ok = False
    if isinstance(timestamp, str):
        try:
            stamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                age_ok = timedelta(0) <= now.astimezone(timezone.utc) - stamp.astimezone(timezone.utc) <= timedelta(hours=24)
        except ValueError:
            pass
    qualified = sum(x.get("qualified") is True and x.get("strategy") in ("momentum", "breakout", "pullback") for x in entries)
    return {"signals_file_retrieved": True,
            "signals_timestamp_recent_24h": age_ok,
            "qualified_directional_stock_signals_count": qualified,
            "options_signal_mapping_verified": False,
            "strategy_signal_verified": False,
            "execution_ready": False}
