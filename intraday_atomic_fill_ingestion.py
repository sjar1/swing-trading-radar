"""Disposable-only atomic, idempotent fill ingestion.

All records validated before writes; conflicting duplicates abort the whole batch.
"""
from intraday_alpaca_fill_parser import normalize_fills


FIELDS=("order_id","symbol","side","quantity","price","filled_at")
def ingest(conn,account_id,activities,fail_after=None):
    records=sorted(normalize_fills(activities,account_id), key=lambda r: (r["account_id"],r["fill_id"]))
    # Duplicate fill IDs within the batch are rejected by normalize_fills.
    inserted=0
    with conn.transaction():
        with conn.cursor() as cur:
            for record in records:
                cur.execute("""SELECT order_id,symbol,side,quantity,price,filled_at
                    FROM intraday_paper.broker_fills_disposable
                    WHERE account_id=%s AND fill_id=%s FOR UPDATE""",
                    (account_id,record["fill_id"]))
                existing=cur.fetchone()
                if existing is not None:
                    expected=tuple(record[k] for k in FIELDS)
                    if existing!=expected:
                        raise ValueError("conflicting_duplicate_fill")
                else:
                    cur.execute("""INSERT INTO intraday_paper.broker_fills_disposable
                        (account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT (account_id,fill_id) DO NOTHING
                        RETURNING fill_id""",
                        tuple(record[k] for k in ("account_id","fill_id","order_id","symbol","side","quantity","price","filled_at")))
                    if cur.fetchone() is None:
                        # A concurrent writer may have inserted a different record.
                        cur.execute("""SELECT order_id,symbol,side,quantity,price,filled_at
                            FROM intraday_paper.broker_fills_disposable
                            WHERE account_id=%s AND fill_id=%s FOR UPDATE""",
                            (account_id,record["fill_id"]))
                        if cur.fetchone()!=tuple(record[k] for k in FIELDS):
                            raise ValueError("concurrent_conflicting_fill")
                    else:
                        inserted+=1
                if fail_after is not None and inserted>=fail_after:
                    raise RuntimeError("simulated_interruption")
    return {"inserted":inserted,"replayed":len(records)-inserted,
        "certified":False,"entry_permitted":False,"execution_enabled":False}
