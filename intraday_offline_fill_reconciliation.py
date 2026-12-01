"""Offline fail-closed comparison of broker fills and durable fill records.

Inputs are snapshots supplied by caller. No broker/database access or writes.
This cannot establish complete account history or independent provenance.
"""
from collections import Counter

class ReconciliationBlocked(ValueError): pass

def _normalize(rows, name):
    if not isinstance(rows,list): raise ReconciliationBlocked(name+"_not_list")
    out={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"fill_id","order_id","symbol","side","quantity"}:
            raise ReconciliationBlocked(name+"_invalid_row")
        fid=row["fill_id"]
        if not isinstance(fid,str) or not fid.strip() or fid in out:
            raise ReconciliationBlocked(name+"_duplicate_or_invalid_fill_id")
        if not isinstance(row["order_id"],str) or not row["order_id"].strip():
            raise ReconciliationBlocked(name+"_invalid_order")
        if not isinstance(row["symbol"],str) or not row["symbol"].strip():
            raise ReconciliationBlocked(name+"_invalid_symbol")
        if row["side"] not in ("buy","sell"): raise ReconciliationBlocked(name+"_invalid_side")
        qty=row["quantity"]
        if type(qty) is not int or qty<=0: raise ReconciliationBlocked(name+"_invalid_quantity")
        out[fid]=(row["order_id"],row["symbol"],row["side"],qty)
    return out

def reconcile(broker_fills,durable_fills,broker_positions,durable_positions):
    broker=_normalize(broker_fills,"broker")
    durable=_normalize(durable_fills,"durable")
    if not isinstance(broker_positions,dict) or not isinstance(durable_positions,dict):
        raise ReconciliationBlocked("invalid_positions")
    for label,positions in (("broker",broker_positions),("durable",durable_positions)):
        for symbol,qty in positions.items():
            if not isinstance(symbol,str) or not symbol.strip() or type(qty) is not int:
                raise ReconciliationBlocked(label+"_invalid_position")
    missing=sorted(set(broker)-set(durable))
    unexpected=sorted(set(durable)-set(broker))
    mismatched=sorted(k for k in set(broker)&set(durable) if broker[k]!=durable[k])
    position_mismatches=sorted(symbol for symbol in set(broker_positions)|set(durable_positions)
        if broker_positions.get(symbol,0)!=durable_positions.get(symbol,0))
    blockers=[]
    if missing: blockers.append("broker_fills_missing_from_ledger")
    if unexpected: blockers.append("ledger_fills_missing_from_broker")
    if mismatched: blockers.append("fill_details_mismatch")
    if position_mismatches: blockers.append("position_mismatch")
    # A snapshot match alone cannot prove lifetime history, ownership, or provenance.
    blockers.extend(("account_lifetime_history_unverified","snapshot_provenance_unverified",
                     "independent_position_attribution_unverified"))
    return {"status":"OFFLINE_RECONCILIATION_ONLY","broker_fill_count":len(broker),
            "durable_fill_count":len(durable),"missing_fill_ids":missing,
            "unexpected_fill_ids":unexpected,"mismatched_fill_ids":mismatched,
            "position_mismatch_symbols":position_mismatches,"blockers":blockers,
            "independent_reconciliation_verified":False,"entry_permitted":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
