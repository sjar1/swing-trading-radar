"""Read-only disposable PostgreSQL exit state adapter.

No production schema access. Requires a dedicated disposable test schema.
"""
import re
class ExitStateReadBlocked(RuntimeError):pass
def read(conn,*,schema,exit_id):
    if not isinstance(schema,str) or re.fullmatch(r"intraday_test_[0-9a-f]{16}",schema) is None:
        raise ExitStateReadBlocked("production_schema_disabled")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise ExitStateReadBlocked("invalid_exit_id")
    from psycopg import sql
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(sql.SQL("SELECT state,version FROM {}.exit_actions WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                row=cur.fetchone()
        if row is None or not isinstance(row[0],str) or type(row[1]) is not int or row[1]<0:
            raise ExitStateReadBlocked("missing_or_invalid_exit")
        return row
    except ExitStateReadBlocked:raise
    except Exception as exc:raise ExitStateReadBlocked("disposable_exit_read_failed") from exc
