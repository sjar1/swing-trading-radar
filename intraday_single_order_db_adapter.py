"""Account-bound Bot 2 ledger adapter for the one-shot PAPER pilot.

The caller injects a fresh account lookup using the pilot's dedicated PAPER
credentials. This adapter cannot authorize broker submission.
"""


class DurableAdapterBlocked(RuntimeError):
    pass

class DurablePilotAdapter:
    def __init__(self,connection_factory,session_date,*,fetch_paper_account):
        if not callable(connection_factory) or not callable(fetch_paper_account) or not hasattr(session_date,"isoformat"):
            raise DurableAdapterBlocked("invalid_database_adapter")
        self.connect=connection_factory
        self.day=session_date
        self.fetch_paper_account = fetch_paper_account

    def read_intent(self,client):
        if not isinstance(client,str) or not client.startswith("intraday-"):
            raise DurableAdapterBlocked("invalid_client")
        try:
            account = self.fetch_paper_account()
        except Exception:
            raise DurableAdapterBlocked("paper_account_lookup_failed") from None
        account_id = account.get("id") if isinstance(account, dict) else None
        if not isinstance(account_id, str) or not account_id.strip():
            raise DurableAdapterBlocked("paper_account_identity_missing")

        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("SELECT account_id FROM bot2_paper.account_binding WHERE singleton")
                binding = cur.fetchone()
                if not binding or binding[0] != account_id:
                    raise DurableAdapterBlocked("paper_account_binding_mismatch")
                cur.execute("""SELECT i.state, i.broker_order_id
                    FROM bot2_paper.order_intents i
                    JOIN bot2_paper.sessions s ON s.account_id = i.account_id
                        AND s.session_date = i.session_date
                    WHERE i.client_order_id = %s AND i.session_date = %s
                        AND i.account_id = %s AND s.trading_blocked = TRUE""",
                    (client, self.day, account_id))
                row=cur.fetchone()
        if row is None:
            raise DurableAdapterBlocked("missing_intent_or_blocked_session")
        return row

    def mark_unknown(self,client):
        # A BLOCKED session is never permission to prepare a broker POST.
        # No caller may use this adapter to change production intent state.
        raise DurableAdapterBlocked("production_submission_transition_disabled")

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
