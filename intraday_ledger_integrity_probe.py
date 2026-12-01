"""Read-only second PAPER ledger integrity inspection; no broker access or writes."""
import os
import sys

def inspect(conn):
    with conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute("SELECT count(*) FROM intraday_paper.order_intents")
        intents=cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM intraday_paper.order_events")
        events=cur.fetchone()[0]
        cur.execute("""SELECT count(*) FROM intraday_paper.order_events e
                       LEFT JOIN intraday_paper.order_intents i
                       ON e.client_order_id=i.client_order_id
                       WHERE i.client_order_id IS NULL""")
        orphan_events=cur.fetchone()[0]
        cur.execute("""SELECT count(*) FROM intraday_paper.order_intents
                       WHERE client_order_id NOT LIKE 'intraday-%' OR symbol IS NULL
                       OR btrim(symbol)='' OR state IS NULL OR btrim(state)=''""")
        invalid_intents=cur.fetchone()[0]
        cur.execute("""SELECT count(*) FROM intraday_paper.order_events e
                       JOIN intraday_paper.order_intents i
                       ON e.client_order_id=i.client_order_id
                       WHERE e.broker_order_id IS NOT NULL AND i.broker_order_id IS NOT NULL
                       AND e.broker_order_id<>i.broker_order_id""")
        broker_mismatch=cur.fetchone()[0]
    return dict(intents=intents,events=events,orphan_events=orphan_events,
                invalid_intents=invalid_intents,broker_id_mismatches=broker_mismatch)

if __name__=="__main__":
    if os.environ.get("INTRADAY_PAPER_ORDERS")!="0" or os.environ.get("INTRADAY_LEDGER_INTEGRITY_PROBE")!="YES":
        sys.exit("BLOCKED: diagnostic requires read-only mode")
    url=os.environ.get("INTRADAY_DATABASE_URL")
    if not url:
        sys.exit("BLOCKED: missing intraday database secret")
    try:
        import psycopg
        with psycopg.connect(url,connect_timeout=8,sslmode="require") as conn:
            result=inspect(conn)
        for key,value in result.items():
            print(key+":",value)
        print("RLS-visible rows only; broker reconciliation, backups, and execution: NOT VERIFIED")
        if any(result[key] for key in ("orphan_events","invalid_intents","broker_id_mismatches")):
            sys.exit(1)
    except Exception:
        print("BLOCKED: ledger integrity diagnostic failed; no changes made")
        sys.exit(1)
