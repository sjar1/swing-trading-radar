"""Read-only validation of the durable PAPER ledger's minimum schema.

Never modifies schema, submits orders, or authorizes execution.
"""
from intraday_durable_fill_reconciliation import DurableFillBlocked

REQUIRED = {
    "sessions": {"session_date", "trading_blocked", "revision", "prior_close_equity", "peak_equity", "last_equity"},
    "order_intents": {"client_order_id", "session_date", "symbol", "strategy", "reserved_risk", "state", "broker_order_id"},
    "order_events": {"client_order_id", "broker_order_id", "broker_status", "event_at", "payload"},
    "equity_samples": {"session_date"},
}

def inspect(db_url):
    if not isinstance(db_url, str) or not db_url:
        raise DurableFillBlocked("database_url_required")
    import psycopg
    try:
        with psycopg.connect(db_url, connect_timeout=8, sslmode="require") as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""SELECT table_name,column_name
                    FROM information_schema.columns
                    WHERE table_schema='intraday_paper'""")
                rows = cur.fetchall()
                observed = {}
                for table, column in rows:
                    observed.setdefault(table, set()).add(column)
                missing = {table: sorted(columns - observed.get(table, set()))
                           for table, columns in REQUIRED.items()
                           if columns - observed.get(table, set())}
                if missing:
                    raise DurableFillBlocked("durable_schema_incomplete:" + ",".join(sorted(missing)))
                cur.execute("""SELECT COUNT(*) FROM intraday_paper.sessions
                    WHERE trading_blocked=FALSE""")
                count = cur.fetchone()
                if count is None or type(count[0]) is not int:
                    raise DurableFillBlocked("session_gate_unreadable")
                return {"status": "durable_schema_readable",
                        "unblocked_session_count": count[0],
                        "execution_enabled": False,
                        "entry_permitted": False,
                        "broker_writes": 0,
                        "database_writes_committed": 0}
    except DurableFillBlocked:
        raise
    except Exception as exc:
        raise DurableFillBlocked("schema_read_outcome_unknown") from exc
