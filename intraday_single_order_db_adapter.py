"""Production-schema durable adapter for one-shot PAPER pilot.

No broker network calls and no workflow entry point. The existing BLOCKED
session remains blocked. Writes are limited to an already-reserved intent's
state and broker acknowledgment; never creates or unblocks a session.
"""
from datetime import datetime,timezone
from intraday_durable_ack import transition,TransitionBlocked

class DurableAdapterBlocked(RuntimeError):
    pass

STATUS_TO_STATE={"new":"accepted","accepted":"accepted","pending_new":"submitted",
                 "partially_filled":"partially_filled","filled":"filled",
                 "canceled":"canceled","rejected":"rejected","expired":"expired"}

class DurablePilotAdapter:
    def __init__(self,connection_factory,session_date):
        if not callable(connection_factory) or not hasattr(session_date,"isoformat"):
            raise DurableAdapterBlocked("invalid_database_adapter")
        self.connect=connection_factory
        self.day=session_date

    def read_intent(self,client):
        if not isinstance(client,str) or not client.startswith("intraday-"):
            raise DurableAdapterBlocked("invalid_client")
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""SELECT i.state,i.broker_order_id
                    FROM intraday_paper.order_intents i
                    JOIN intraday_paper.sessions s ON s.session_date=i.session_date
                    WHERE i.client_order_id=%s AND i.session_date=%s
                    AND s.trading_blocked=TRUE""",(client,self.day))
                row=cur.fetchone()
        if row is None:
            raise DurableAdapterBlocked("missing_intent_or_blocked_session")
        return row

    def mark_unknown(self,client):
        # Only an already-reserved intent can transition. Transactional
        # row locking in transition prevents concurrent double-submission.
        if self.read_intent(client)!=("reserved",None):
            raise DurableAdapterBlocked("intent_not_fresh")
        with self.connect() as conn:
            result=transition(conn,client,"unknown")
        return result["state"]=="unknown"

    def record_ack(self,client,ack):
        if not isinstance(ack,dict) or ack.get("client_order_id")!=client:
            raise DurableAdapterBlocked("ack_identity_mismatch")
        broker_id=ack.get("broker_order_id")
        if not isinstance(broker_id,str) or not broker_id:
            raise DurableAdapterBlocked("missing_broker_id")
        # Transport's minimal ack is insufficient to establish broker status.
        # Observe exact order via read-only Alpaca lookup, then persist the
        # verified broker status in a separate, reviewed reconciliation step.
        raise DurableAdapterBlocked("broker_status_observation_required")
