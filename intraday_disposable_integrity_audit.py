"""Read-only disposable fill/checkpoint integrity audit against supplied broker evidence.

Caller-supplied broker evidence is not independently authenticated or lifetime-complete.
Never enables execution. No database writes or Alpaca requests.
"""
from intraday_alpaca_fill_parser import normalize_fills

def audit(conn,account_id,broker_activities,*,expected_sequence=None,broker_complete=False):
    if not isinstance(account_id,str) or not account_id.strip():
        raise ValueError("invalid_account")
    if broker_complete is not False:
        raise ValueError("broker_completeness_not_certifiable")
    if expected_sequence is not None and (type(expected_sequence) is not int or expected_sequence<1):
        raise ValueError("invalid_expected_sequence")
    broker=normalize_fills(broker_activities,account_id)
    # READ ONLY: all statements use SELECT; transaction is marked read-only.
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT fill_id,order_id,symbol,side,quantity,price,filled_at
                           FROM intraday_paper.broker_fills_disposable WHERE account_id=%s""",(account_id,))
            ledger=cur.fetchall()
            cur.execute("""SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable
                           WHERE account_id=%s""",(account_id,))
            checkpoint=cur.fetchone()
    ledger_map={row[0]:row[1:] for row in ledger}
    broker_map={r["fill_id"]:(r["order_id"],r["symbol"],r["side"],r["quantity"],r["price"],r["filled_at"]) for r in broker}
    missing=sorted(set(broker_map)-set(ledger_map))
    unexpected=sorted(set(ledger_map)-set(broker_map))
    mismatched=sorted(fid for fid in set(ledger_map)&set(broker_map)
                      if ledger_map[fid]!=broker_map[fid])
    blockers=[]
    if missing: blockers.append("broker_fills_missing_from_ledger")
    if unexpected: blockers.append("ledger_fills_missing_from_broker_snapshot")
    if mismatched: blockers.append("fill_details_mismatch")
    price_mismatches=sorted(fid for fid in set(ledger_map)&set(broker_map)
                            if ledger_map[fid][4]!=broker_map[fid][4])
    if price_mismatches: blockers.append("fill_price_mismatch")
    if checkpoint is None:
        blockers.append("checkpoint_missing")
    else:
        if checkpoint[1]!=len(ledger): blockers.append("checkpoint_fill_count_mismatch")
        if expected_sequence is not None and checkpoint[0]!=expected_sequence:
            blockers.append("checkpoint_sequence_mismatch")
    blockers.extend(("broker_snapshot_completeness_unverified",
                     "broker_snapshot_provenance_unverified",
                     "position_attribution_unverified"))
    return {"status":"DISPOSABLE_READ_ONLY_AUDIT","ledger_count":len(ledger),
            "broker_snapshot_count":len(broker),"checkpoint_sequence":checkpoint[0] if checkpoint else None,
            "checkpoint_fill_count":checkpoint[1] if checkpoint else None,
            "missing_fill_ids":missing,"unexpected_fill_ids":unexpected,
            "mismatched_fill_ids":mismatched,"price_mismatch_fill_ids":price_mismatches,"blockers":blockers,
            "independent_reconciliation_verified":False,"certified":False,
            "entry_permitted":False,"execution_enabled":False,"database_writes":0,"broker_writes":0}
