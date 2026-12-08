"""Production-shaped durable ACK rehearsal, disposable PostgreSQL ONLY.

Never accepts intraday_paper as a writable schema. No broker POST/DELETE.
"""
import re
from datetime import date
from intraday_paper_durable_order_evidence import inspect,DurableEvidenceBlocked,PAPER
from intraday_disposable_broker_ack_persistence import MAP
class RehearsalBlocked(RuntimeError):pass
def persist(*,conn,schema,session_date,client_order_id,broker_base,account_verified,get):
    if not isinstance(schema,str) or re.fullmatch(r"intraday_test_[0-9a-f]{16}",schema) is None:
        raise RehearsalBlocked("production_schema_writes_disabled")
    if type(session_date) is not date:
        raise RehearsalBlocked("invalid_session_date")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128 or not re.fullmatch(r"[A-Za-z0-9_-]+",client_order_id):
        raise RehearsalBlocked("invalid_client_order_id")
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise RehearsalBlocked("paper_identity_required")
    if conn is None or not callable(getattr(conn,"transaction",None)):
        raise RehearsalBlocked("invalid_connection")
    from psycopg import sql
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql.SQL("""SELECT i.state,i.broker_order_id,i.version,s.trading_blocked
                    FROM {}.order_intents i JOIN {}.sessions s ON s.session_date=i.session_date
                    WHERE i.client_order_id=%s AND i.session_date=%s
                    FOR UPDATE OF i,s""").format(sql.Identifier(schema),sql.Identifier(schema)),
                    (client_order_id,session_date))
                row=cur.fetchone()
                if row is None or len(row)!=4 or row[0]!="unknown" or row[1] is not None or type(row[2]) is not int or row[2]<0 or row[3] is not True:
                    raise RehearsalBlocked("blocked_unreconciled_intent_required")
                evidence=inspect(get=get,broker_base=broker_base,account_verified=True,
                    client_order_id=client_order_id,durable_state=row[0],durable_broker_id=row[1])
                status=evidence["broker_status"]
                if status not in MAP:raise RehearsalBlocked("unpersistable_broker_status")
                cur.execute(sql.SQL("""UPDATE {}.order_intents SET state=%s,broker_order_id=%s,version=version+1
                    WHERE client_order_id=%s AND session_date=%s AND state='unknown'
                    AND broker_order_id IS NULL AND version=%s""").format(sql.Identifier(schema)),
                    (MAP[status],evidence["broker_order_id"],client_order_id,session_date,row[2]))
                if cur.rowcount!=1:raise RehearsalBlocked("concurrent_update")
        return {"status":"DISPOSABLE_PRODUCTION_SHAPE_ACK_PERSISTED",
            "durable_state":MAP[status],"version":row[2]+1,
            "manual_reconciliation_required":True,"retry_submission":False,
            "position_flat_verified":False,"execution_enabled":False,
            "automatic_trading_enabled":False,"production_ack_writes_enabled":False,
            "broker_writes":0,"database_writes":1}
    except RehearsalBlocked:raise
    except DurableEvidenceBlocked as exc:raise RehearsalBlocked("broker_evidence_ambiguous_no_retry") from exc
    except Exception as exc:raise RehearsalBlocked("transaction_failed_no_retry") from exc
