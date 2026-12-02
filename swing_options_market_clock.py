"""Read-only PAPER market-clock diagnostics, never an options trading gate."""
from datetime import datetime, timezone

def market_clock_diagnostic(clock, now):
    if not isinstance(clock,dict) or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("Invalid market clock")
    timestamp=clock.get("timestamp")
    age_ok=False
    if isinstance(timestamp,str):
        try:
            dt=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
            if dt.tzinfo is not None:
                age=(now.astimezone(timezone.utc)-dt.astimezone(timezone.utc)).total_seconds()
                age_ok=0<=age<=120
        except ValueError:
            pass
    is_open=clock.get("is_open")
    return {"market_clock_retrieved":True,
            "market_clock_timestamp_recent_120s":age_ok,
            "market_clock_reports_open":is_open is True,
            "market_clock_reports_closed":is_open is False,
            "market_session_verified":age_ok and isinstance(is_open,bool),
            "options_market_session_verified":False,
            "execution_ready":False}
