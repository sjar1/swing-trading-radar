"""Read-only freshness assessment for a persisted reconciliation observation.

An offline timestamp check never establishes Supabase persistence or authorizes trades.
"""
from datetime import datetime, timezone

class PersistedHeartbeatBlocked(ValueError):
    pass

def review(*, record, now, max_age_seconds=90):
    if not isinstance(record, dict) or not isinstance(now, datetime) or now.tzinfo is None:
        raise PersistedHeartbeatBlocked("invalid_heartbeat_evidence")
    if type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 300:
        raise PersistedHeartbeatBlocked("invalid_max_age")
    if record.get("source") != "supabase_read_only" or record.get("persisted") is not True:
        raise PersistedHeartbeatBlocked("persistence_not_verified")
    if record.get("execution_enabled") is not False or record.get("broker_writes") is not 0 or record.get("database_writes") is not 0:
        raise PersistedHeartbeatBlocked("unsafe_heartbeat")
    raw = record.get("observed_at")
    if not isinstance(raw, str):
        raise PersistedHeartbeatBlocked("missing_observation_time")
    try:
        observed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PersistedHeartbeatBlocked("invalid_observation_time") from exc
    if observed.tzinfo is None:
        raise PersistedHeartbeatBlocked("naive_observation_time")
    age = (now.astimezone(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds()
    if age < 0:
        raise PersistedHeartbeatBlocked("future_observation")
    fresh = age <= max_age_seconds
    return {"status": "PERSISTED_HEARTBEAT_OBSERVED" if fresh else "STALE_HEARTBEAT",
            "fresh": fresh, "age_seconds": int(age),
            "independent_reconciliation_certified": False,
            "account_history_complete": False, "position_attribution_certified": False,
            "entry_permitted": False, "execution_enabled": False,
            "broker_writes": 0, "database_writes": 0}
