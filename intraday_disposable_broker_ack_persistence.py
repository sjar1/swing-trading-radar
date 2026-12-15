"""Persist verified broker order observations in disposable PostgreSQL only.

This is NOT a production acknowledgment adapter. The broker observation is
provided by the caller; this module makes no network or broker writes.
"""
import re
from intraday_paper_durable_order_evidence import inspect as verify,DurableEvidenceBlocked,PAPER
class AckPersistenceBlocked(RuntimeError):pass
MAP={"pending_new":"submitted","new":"accepted","accepted":"accepted",
     "partially_filled":"partially_filled","filled":"filled","canceled":"canceled",
     "rejected":"rejected","expired":"expired"}
def persist(conn,*,schema,client_order_id,broker_base,account_verified,get):
    if not isinstance(schema,str) or re.fullmatch(r"intraday_test_[0-9a-f]{16}",schema) is None:
        raise AckPersistenceBlocked("production_schema_disabled")
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise AckPersistenceBlocked("paper_account_unverified")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in client_order_id):
        raise AckPersistenceBlocked("invalid_client_id")
    from psycopg import sql
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s FOR UPDATE").format(sql.Identifier(schema)),(client_order_id,))
                row=cur.fetchone()
                if row is None or row[0]!="unknown" or row[1] is not None or type(row[2]) is not int or row[2]<0:
                    raise AckPersistenceBlocked("not_ambiguous_unreconciled_intent")
                # Hold row lock while observing broker; timeout rolls back.
                evidence=verify(get=get,broker_base=broker_base,account_verified=account_verified,
                    client_order_id=client_order_id,durable_state=row[0],durable_broker_id=row[1])
                status=evidence["broker_status"]
                if status not in MAP:
                    raise AckPersistenceBlocked("broker_status_not_persistable")
                cur.execute(sql.SQL("UPDATE {}.order_intents SET state=%s,broker_order_id=%s,version=version+1 WHERE client_order_id=%s AND state='unknown' AND broker_order_id IS NULL AND version=%s").format(sql.Identifier(schema)),(MAP[status],evidence["broker_order_id"],client_order_id,row[2]))
                if cur.rowcount!=1:raise AckPersistenceBlocked("concurrent_update")
        return {"status":"DISPOSABLE_BROKER_OBSERVATION_PERSISTED",
                "durable_state":MAP[status],"version":row[2]+1,
                "manual_reconciliation_required":True,"retry_submission":False,
                "position_flat_verified":False,"execution_enabled":False,
                "broker_writes":0,"database_writes":1}
    except AckPersistenceBlocked:raise
    except DurableEvidenceBlocked as exc:raise AckPersistenceBlocked("broker_observation_ambiguous_no_retry") from exc
    except Exception as exc:raise AckPersistenceBlocked("transaction_failed_no_retry") from exc
