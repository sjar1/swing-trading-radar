"""Read-only inspection of latest disposable/production heartbeat row.

Only reports aggregate status; never returns account identifiers or authorizes orders.
"""
from datetime import datetime, timezone

class HeartbeatInspectionBlocked(ValueError):
    pass

def assess_row(row, *, now, max_age_seconds=90):
    if not isinstance(now, datetime) or now.tzinfo is None or type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 300:
        raise HeartbeatInspectionBlocked("invalid_inspection_parameters")
    if row is None:
        return {"status": "HEARTBEAT_MISSING", "fresh": False, "healthy": False,
                "remaining_blockers": ["persisted_heartbeat_missing"],
                "entry_permitted": False, "execution_enabled": False, "broker_writes": 0, "database_writes": 0}
    if not isinstance(row, (tuple, list)) or len(row) != 9:
        raise HeartbeatInspectionBlocked("invalid_row")
    observed, healthy, identity, snapshot, intents, history, attribution, unmatched, unattributed = row
    if not isinstance(observed, datetime) or observed.tzinfo is None or any(type(x) is not bool for x in (healthy, identity, snapshot, intents, history, attribution)) or any(type(x) is not int or x < 0 for x in (unmatched, unattributed)):
        raise HeartbeatInspectionBlocked("invalid_row_values")
    age = (now.astimezone(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds()
    if age < 0:
        raise HeartbeatInspectionBlocked("future_timestamp")
    blockers = []
    if age > max_age_seconds: blockers.append("heartbeat_stale")
    if not healthy: blockers.append("heartbeat_unhealthy")
    for key, value in (("account_identity_unverified",identity),("broker_snapshot_incomplete",snapshot),
                       ("durable_intents_unverified",intents),("account_history_incomplete",history),
                       ("position_attribution_unverified",attribution)):
        if not value: blockers.append(key)
    if unmatched: blockers.append("unmatched_fills")
    if unattributed: blockers.append("unattributed_positions")
    return {"status": "HEARTBEAT_OBSERVED", "fresh": age <= max_age_seconds,
            "healthy": healthy and not blockers, "age_seconds": int(age),
            "remaining_blockers": blockers, "independent_reconciliation_certified": False,
            "entry_permitted": False, "execution_enabled": False, "broker_writes": 0, "database_writes": 0}

def inspect(connection, *, now, max_age_seconds=90):
    # Caller owns connection. Read-only transaction required; never creates a table.
    with connection.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("""SELECT observed_at,healthy,account_identity_verified,
            broker_snapshot_complete,durable_intents_verified,account_history_complete,
            position_attribution_certified,unmatched_fills,unattributed_positions
            FROM intraday_paper.reconciliation_heartbeats ORDER BY observed_at DESC,id DESC LIMIT 1""")
        row = cur.fetchone()
    return assess_row(row, now=now, max_age_seconds=max_age_seconds)
