"""Aggregate-only coverage diagnostics; never imply exhaustive market discovery."""
from datetime import datetime,timezone

def discovery_coverage_diagnostic(contracts,pages,more,snapshots):
    if (not isinstance(contracts,list) or any(not isinstance(c,dict) for c in contracts)
            or not isinstance(pages,int) or isinstance(pages,bool) or pages<1
            or not isinstance(more,bool) or not isinstance(snapshots,dict)):
        raise ValueError("Invalid discovery coverage")
    missing=duplicate=unexpected=0
    seen=set()
    for c in contracts:
        symbol=c.get("symbol")
        if not isinstance(symbol,str) or not symbol:
            missing+=1
        elif symbol in seen:
            duplicate+=1
        else:
            seen.add(symbol)
    unexpected=sum(k not in seen for k in snapshots)
    absent=sum(k not in snapshots for k in seen)
    return {"discovery_pages_examined":pages,
            "discovery_more_pages_indicated":more,
            "discovery_missing_contract_symbols_count":missing,
            "discovery_duplicate_contract_symbols_count":duplicate,
            "discovery_snapshot_symbols_not_requested_count":unexpected,
            "discovery_requested_symbols_without_snapshot_count":absent,
            "discovery_contract_universe_complete":False,
            "discovery_snapshot_inventory_verified":False,
            "execution_ready":False}

def audit_time_quality_diagnostic(now,account):
    if not isinstance(now,datetime) or now.tzinfo is None or not isinstance(account,dict):
        raise ValueError("Invalid audit time/account")
    utc=now.astimezone(timezone.utc)
    timestamp=account.get("created_at")
    # Account creation timestamp is NOT account freshness.
    return {"audit_timestamp_timezone_aware":True,
            "audit_timestamp_utc":utc.utcoffset().total_seconds()==0,
            "account_creation_timestamp_present":isinstance(timestamp,str) and bool(timestamp),
            "account_data_freshness_verified":False,
            "portfolio_risk_verified":False,
            "execution_ready":False}
