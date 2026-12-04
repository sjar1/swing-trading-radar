"""Fail-closed PostgreSQL exit journal adapter for isolated test schemas only.

Requires an already-provisioned intraday_test_<16 hex> schema containing
exit_recovery rows (exit_id TEXT PRIMARY KEY, state TEXT NOT NULL,
version BIGINT NOT NULL) and exit_recovery_events rows
(exit_id TEXT, version BIGINT, event TEXT, state TEXT, reason TEXT,
PRIMARY KEY(exit_id,version)). Does not migrate production tables.
"""
from intraday_durable_exit_recovery import advance,STATES

class ExitJournalBlocked(RuntimeError):
    pass

def record(conn,*,schema,exit_id,expected_version,event,open_orders,
           position_qty,account_verified,snapshot_complete,owned_orders_verified):
    if not isinstance(schema,str) or not (schema.startswith("intraday_test_") and len(schema)==30 and all(c in "0123456789abcdef" for c in schema[14:])):
        raise ExitJournalBlocked("production_schema_disabled")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise ExitJournalBlocked("invalid_exit_id")
    if type(expected_version) is not int or expected_version<0:
        raise ExitJournalBlocked("invalid_version")
    from psycopg import sql
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql.SQL("SELECT state,version FROM {}.exit_recovery WHERE exit_id=%s FOR UPDATE").format(sql.Identifier(schema)),(exit_id,))
                row=cur.fetchone()
                if row is None or row[0] not in STATES:
                    raise ExitJournalBlocked("missing_or_invalid_exit")
                state,version=row
                if version!=expected_version:
                    raise ExitJournalBlocked("stale_replay_or_concurrent_writer")
                result=advance(state=state,event=event,open_orders=open_orders,
                    position_qty=position_qty,account_verified=account_verified,
                    snapshot_complete=snapshot_complete,owned_orders_verified=owned_orders_verified)
                if result["state"]==state:
                    raise ExitJournalBlocked("duplicate_or_terminal_transition")
                cur.execute(sql.SQL("UPDATE {}.exit_recovery SET state=%s,version=%s WHERE exit_id=%s AND version=%s").format(sql.Identifier(schema)),
                    (result["state"],version+1,exit_id,version))
                if cur.rowcount!=1:
                    raise ExitJournalBlocked("concurrent_update")
                cur.execute(sql.SQL("INSERT INTO {}.exit_recovery_events (exit_id,version,event,state,reason) VALUES (%s,%s,%s,%s,%s)").format(sql.Identifier(schema)),
                    (exit_id,version+1,event,result["state"],result["reason"]))
        return {**result,"version":version+1,"durable":True}
    except ExitJournalBlocked:
        raise
    except Exception as exc:
        raise ExitJournalBlocked("journal_transaction_failed") from exc
