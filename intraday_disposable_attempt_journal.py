"""Disposable-schema durable single-order attempt journal; no broker requests.

Requires a pre-existing row in intraday_test_<16hex>.pilot_attempts
(client_order_id TEXT PRIMARY KEY, state TEXT NOT NULL, version BIGINT NOT NULL).
Production intraday_paper schema is deliberately rejected.
"""
class AttemptJournalBlocked(RuntimeError):
    pass

def mark_unknown(conn,*,schema,client_order_id,expected_version=0):
    if not isinstance(schema,str) or len(schema)!=30 or not schema.startswith("intraday_test_") or any(c not in "0123456789abcdef" for c in schema[14:]):
        raise AttemptJournalBlocked("production_schema_disabled")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128:
        raise AttemptJournalBlocked("invalid_client_id")
    if type(expected_version) is not int or expected_version<0:
        raise AttemptJournalBlocked("invalid_version")
    from psycopg import sql
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql.SQL("SELECT state,version FROM {}.pilot_attempts WHERE client_order_id=%s FOR UPDATE").format(sql.Identifier(schema)),(client_order_id,))
                row=cur.fetchone()
                if row is None or row!=("reserved",expected_version):
                    raise AttemptJournalBlocked("missing_stale_or_ambiguous_attempt")
                cur.execute(sql.SQL("UPDATE {}.pilot_attempts SET state='unknown',version=%s WHERE client_order_id=%s AND state='reserved' AND version=%s").format(sql.Identifier(schema)),(expected_version+1,client_order_id,expected_version))
                if cur.rowcount!=1:
                    raise AttemptJournalBlocked("concurrent_attempt")
        return True
    except AttemptJournalBlocked:
        raise
    except Exception as exc:
        raise AttemptJournalBlocked("database_write_failed") from exc
