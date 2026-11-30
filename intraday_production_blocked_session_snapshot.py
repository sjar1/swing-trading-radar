"""Read-only production-schema reconciliation of ambiguous PAPER order intent.

Queries the real production schema only with a blocked session. Never changes
durable state, submits orders, or certifies atomic broker/DB consistency.
"""
from intraday_paper_durable_order_evidence import inspect,DurableEvidenceBlocked,PAPER
class ProductionSnapshotBlocked(RuntimeError):pass
def reconcile(*,conn,session_date,client_order_id,broker_base,account_verified,get):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise ProductionSnapshotBlocked("verified_paper_reader_required")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128 or not all(c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in client_order_id):
        raise ProductionSnapshotBlocked("invalid_client_id")
    if not hasattr(session_date,"isoformat") or isinstance(session_date,str):
        raise ProductionSnapshotBlocked("invalid_session_date")
    if conn is None or not hasattr(conn,"transaction"):
        raise ProductionSnapshotBlocked("invalid_connection")
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""SELECT i.state,i.broker_order_id,s.trading_blocked
                    FROM intraday_paper.order_intents i
                    JOIN intraday_paper.sessions s ON s.session_date=i.session_date
                    WHERE i.client_order_id=%s AND i.session_date=%s""",
                    (client_order_id,session_date))
                row=cur.fetchone()
                if row is None or len(row)!=3 or row[2] is not True:
                    raise ProductionSnapshotBlocked("blocked_session_intent_required")
                state,broker_id,_=row
                if state!="unknown" or broker_id is not None:
                    raise ProductionSnapshotBlocked("only_unreconciled_ambiguous_intent_allowed")
        evidence=inspect(get=get,broker_base=broker_base,account_verified=True,
                         client_order_id=client_order_id,durable_state=state,
                         durable_broker_id=broker_id)
    except ProductionSnapshotBlocked:raise
    except DurableEvidenceBlocked as exc:raise ProductionSnapshotBlocked("broker_evidence_ambiguous_no_retry") from exc
    except Exception as exc:raise ProductionSnapshotBlocked("database_or_broker_read_failed_no_retry") from exc
    return {"status":"PRODUCTION_READ_ONLY_ORDER_OBSERVED",
            "client_order_id":client_order_id,"broker_order_id":evidence["broker_order_id"],
            "broker_status":evidence["broker_status"],
            "durable_ack_persisted":False,"atomic_broker_database_snapshot":False,
            "manual_reconciliation_required":True,"retry_submission":False,
            "position_flat_verified":False,"execution_enabled":False,
            "automatic_trading_enabled":False,"broker_writes":0,"database_writes":0}
