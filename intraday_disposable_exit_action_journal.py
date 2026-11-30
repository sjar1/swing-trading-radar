"""Disposable-only durable exit action journal; never calls Alpaca.

Records a cancel/close intent as ambiguous before any future network action.
No production schema or broker transport is exposed.
"""
class ExitActionBlocked(RuntimeError):
    pass

def mark_action_unknown(conn,*,schema,exit_id,expected_version,action):
    if not isinstance(schema,str) or len(schema)!=30 or not schema.startswith("intraday_test_") or any(c not in "0123456789abcdef" for c in schema[14:]):
        raise ExitActionBlocked("production_schema_disabled")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise ExitActionBlocked("invalid_exit_id")
    if type(expected_version) is not int or expected_version<0 or action not in ("cancel","close"):
        raise ExitActionBlocked("invalid_version_or_action")
    from psycopg import sql
    expected_state="cancel_ready" if action=="cancel" else "close_ready"
    unknown_state="cancel_unknown" if action=="cancel" else "close_unknown"
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql.SQL("SELECT state,version FROM {}.exit_actions WHERE exit_id=%s FOR UPDATE").format(sql.Identifier(schema)),(exit_id,))
                if cur.fetchone()!=(expected_state,expected_version):
                    raise ExitActionBlocked("missing_stale_or_ambiguous_exit")
                cur.execute(sql.SQL("UPDATE {}.exit_actions SET state=%s,version=%s WHERE exit_id=%s AND state=%s AND version=%s").format(sql.Identifier(schema)),(unknown_state,expected_version+1,exit_id,expected_state,expected_version))
                if cur.rowcount!=1:
                    raise ExitActionBlocked("concurrent_exit_attempt")
        return {"state":unknown_state,"version":expected_version+1,"retry_broker_action":False,"broker_writes":0}
    except ExitActionBlocked:
        raise
    except Exception as exc:
        raise ExitActionBlocked("exit_journal_database_failure") from exc
