"""Manual, isolated PostgreSQL transaction probe. No Alpaca network calls.

Uses an existing blocked intraday session and a transaction that is ALWAYS
rolled back. No committed writes, no order submission, no permission changes.
"""
import json,os,sys
from datetime import date
from uuid import uuid4

def inspect(db_url,session_date):
    if not isinstance(db_url,str) or not db_url:
        raise ValueError("database_url_required")
    import psycopg
    if session_date != date(2000,1,1):
        raise ValueError("probe_requires_fixed_historical_session")
    client="intraday-db-probe-"+uuid4().hex
    # Deliberately rollback even if every statement succeeds.
    try:
        conn=psycopg.connect(db_url,connect_timeout=8,sslmode="require")
    except psycopg.OperationalError as exc:
        raise ConnectionError("database_connection_failed") from exc
    with conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""INSERT INTO intraday_paper.sessions (session_date,prior_close_equity,peak_equity,last_equity,trading_blocked) VALUES (%s,10000,10000,10000,TRUE)""",(session_date,))
                cur.execute("""SELECT trading_blocked FROM intraday_paper.sessions
                               WHERE session_date=%s FOR UPDATE""",(session_date,))
                row=cur.fetchone()
                if row is None or row[0] is not True:
                    raise ValueError("session_not_blocked")
                cur.execute("""INSERT INTO intraday_paper.order_intents
                               (client_order_id,session_date,symbol,strategy,reserved_risk,state)
                               VALUES (%s,%s,'AMD','opening_range_breakout',1,'reserved')""",
                            (client,session_date))
                cur.execute("""SELECT state FROM intraday_paper.order_intents
                               WHERE client_order_id=%s""",(client,))
                if cur.fetchone()!=("reserved",):
                    raise ValueError("transaction_readback_failed")
        finally:
            conn.rollback()
    # Verify the rollback from an independent connection.
    try:
        verify_conn=psycopg.connect(db_url,connect_timeout=8,sslmode="require")
    except psycopg.OperationalError as exc:
        raise ConnectionError("database_verification_connection_failed") from exc
    with verify_conn:
        with verify_conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SELECT COUNT(*) FROM intraday_paper.order_intents WHERE client_order_id=%s",(client,))
            if cur.fetchone()!=(0,):
                raise ValueError("rollback_not_verified")
    return {"status":"isolated_transaction_rollback_verified",
            "database_writes_committed":0,"broker_writes":0,
            "entry_permitted":False,"execution_enabled":False,
            "restart_clear":False,"manual_approval_required":True}

def main():
    output={"status":"blocked","database_writes_committed":0,"broker_writes":0,
            "entry_permitted":False,"execution_enabled":False}
    try:
        session=date(2000,1,1)
        output=inspect(os.getenv("INTRADAY_DATABASE_URL"),session)
        print(json.dumps(output,sort_keys=True))
        return 0 if output["status"]=="isolated_transaction_rollback_verified" else 2
    except Exception as exc:
        output["reason"]=type(exc).__name__
        try:
            import psycopg
            if isinstance(exc,psycopg.Error):
                state=getattr(exc,"sqlstate",None)
                output["failure_category"]=({"42501":"database_permission_denied","42P01":"database_schema_missing","3F000":"database_schema_missing","23505":"historical_probe_session_already_exists","28P01":"database_authentication_failed","28000":"database_authentication_failed","08001":"database_connection_unavailable","08006":"database_connection_unavailable","57P03":"database_connection_unavailable"}).get(state,"database_error_unclassified")
            elif isinstance(exc,ConnectionError):output["failure_category"]=str(exc)
            else:output["failure_category"]="probe_validation_error"
        except ImportError:
            output["failure_category"]="database_driver_unavailable"
        print(json.dumps(output,sort_keys=True))
        return 3
if __name__=="__main__":sys.exit(main())
