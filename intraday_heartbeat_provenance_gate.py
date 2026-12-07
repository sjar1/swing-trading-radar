"""Fail-closed provenance gate for proposed heartbeat evidence.

No network, database or broker writes. A producer assertion is not independent proof.
"""
from datetime import datetime, timezone

REQUIRED=("account_identity_verified","broker_snapshot_complete","durable_intents_verified",
          "account_history_complete","position_attribution_certified")
class ProvenanceBlocked(ValueError): pass

def evaluate(evidence, *, now, max_age_seconds=90):
    if not isinstance(evidence,dict) or not isinstance(now,datetime) or now.tzinfo is None or type(max_age_seconds) is not int or not 1<=max_age_seconds<=300:
        raise ProvenanceBlocked("invalid_evidence")
    source=evidence.get("source")
    if source!="independent_reconciliation": raise ProvenanceBlocked("untrusted_source")
    timestamp=evidence.get("observed_at")
    if not isinstance(timestamp,str): raise ProvenanceBlocked("missing_timestamp")
    try: observed=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    except ValueError as exc: raise ProvenanceBlocked("invalid_timestamp") from exc
    if observed.tzinfo is None: raise ProvenanceBlocked("naive_timestamp")
    age=(now.astimezone(timezone.utc)-observed.astimezone(timezone.utc)).total_seconds()
    if age<0 or age>max_age_seconds: raise ProvenanceBlocked("stale_or_future")
    if any(type(evidence.get(k)) is not bool for k in REQUIRED): raise ProvenanceBlocked("invalid_flags")
    if any(type(evidence.get(k)) is not int or evidence[k]<0 for k in ("unmatched_fills","unattributed_positions")):
        raise ProvenanceBlocked("invalid_counts")
    missing=[k for k in REQUIRED if evidence[k] is not True]
    if evidence["unmatched_fills"]: missing.append("unmatched_fills")
    if evidence["unattributed_positions"]: missing.append("unattributed_positions")
    # Never promote self-reported producer fields to verified provenance.
    missing.extend(("authenticated_producer_not_verified","independent_evidence_not_verified"))
    return {"status":"PROVENANCE_NOT_CERTIFIED","blockers":missing,
        "producer_authenticated":False,"independent_reconciliation_verified":False,
        "heartbeat_healthy":False,"entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"database_writes":0}
