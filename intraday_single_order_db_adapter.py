"""Account-bound Bot 2 ledger adapter for the one-shot PAPER pilot.

The caller injects a fresh account lookup using the pilot's dedicated PAPER
credentials. This adapter cannot authorize broker submission.
"""


import hashlib
import json
from decimal import Decimal, InvalidOperation


class DurableAdapterBlocked(RuntimeError):
    pass

BROKER_STATES = {
    "new": "accepted", "accepted": "accepted", "pending_new": "submitted",
    "partially_filled": "partially_filled", "filled": "filled",
    "canceled": "canceled", "rejected": "rejected", "expired": "expired",
}


class DurablePilotAdapter:
    def __init__(self,connection_factory,session_date,*,fetch_paper_account,
                 allow_durable_writes=False, fetch_paper_order=None):
        if not callable(connection_factory) or not callable(fetch_paper_account) or not hasattr(session_date,"isoformat"):
            raise DurableAdapterBlocked("invalid_database_adapter")
        self.connect=connection_factory
        self.day=session_date
        self.fetch_paper_account = fetch_paper_account
        self.allow_durable_writes = allow_durable_writes is True
        self.fetch_paper_order = fetch_paper_order

    def _account_id(self, client):
        if not isinstance(client,str) or not client.startswith("intraday-"):
            raise DurableAdapterBlocked("invalid_client")
        try:
            account = self.fetch_paper_account()
        except Exception:
            raise DurableAdapterBlocked("paper_account_lookup_failed") from None
        account_id = account.get("id") if isinstance(account, dict) else None
        if not isinstance(account_id, str) or not account_id.strip():
            raise DurableAdapterBlocked("paper_account_identity_missing")

        return account_id

    @staticmethod
    def _verify_binding(cur, account_id):
        cur.execute("SELECT account_id FROM bot2_paper.account_binding WHERE singleton")
        binding = cur.fetchone()
        if not binding or binding[0] != account_id:
            raise DurableAdapterBlocked("paper_account_binding_mismatch")

    def read_intent(self, client):
        account_id = self._account_id(client)
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                self._verify_binding(cur, account_id)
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

    def reserve_entry(self, payload):
        """Reserve the one supervised client ID for the account's blocked session."""
        from intraday_single_order_transport import validate_order

        if not self.allow_durable_writes:
            raise DurableAdapterBlocked("entry_reservation_writes_disabled")
        validate_order(payload)
        client = payload["client_order_id"]
        original_client = "intraday-pilot-" + self.day.isoformat()
        second_attempt = self.day.isoformat() == "2026-12-15" and client == original_client + "-retest"
        wide_attempt = self.day.isoformat() == "2026-12-15" and client == original_client + "-wide"
        prior_clients = [original_client, original_client + "-retest"] if wide_attempt else (
            [original_client] if second_attempt else []
        )
        if client != original_client and not (second_attempt or wide_attempt):
            raise DurableAdapterBlocked("entry_reservation_client_id_mismatch")
        risk = Decimal(str(payload["limit_price"])) - Decimal(str(payload["stop_loss"]["stop_price"]))
        account_id = self._account_id(client)

        with self.connect() as conn, conn.transaction(), conn.cursor() as cur:
            self._verify_binding(cur, account_id)
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        ("bot2-paper-pilot:" + account_id + ":" + self.day.isoformat(),))
            cur.execute("""INSERT INTO bot2_paper.order_intents
                (account_id, client_order_id, session_date, symbol, strategy, reserved_risk)
                SELECT s.account_id, %s, s.session_date, %s, %s, %s
                FROM bot2_paper.sessions AS s
                WHERE s.account_id = %s AND s.session_date = %s AND s.trading_blocked
                    AND NOT EXISTS (
                        SELECT 1 FROM bot2_paper.order_intents AS i
                        WHERE i.account_id = s.account_id AND (
                            (i.session_date = s.session_date AND NOT (
                                i.client_order_id = ANY(%s::text[]) AND i.state = 'filled'
                            )) OR
                            i.state IN ('reserved', 'unknown', 'submitted', 'accepted', 'partially_filled')
                        )
                    )
                ON CONFLICT DO NOTHING
                RETURNING client_order_id""",
                (client, payload["symbol"], "supervised_paper_pilot", risk, account_id, self.day, prior_clients))
            reserved = cur.fetchone() == (client,)
        return reserved

    def mark_unknown(self, client):
        if not self.allow_durable_writes or not callable(self.fetch_paper_order):
            raise DurableAdapterBlocked("production_submission_transition_disabled")
        account_id = self._account_id(client)
        with self.connect() as conn, conn.transaction(), conn.cursor() as cur:
            self._verify_binding(cur, account_id)
            cur.execute("""UPDATE bot2_paper.order_intents AS i
                SET state = 'unknown', version = i.version + 1, updated_at = now()
                FROM bot2_paper.sessions AS s
                WHERE i.account_id = %s AND i.session_date = %s AND i.client_order_id = %s
                    AND i.state = 'reserved' AND i.broker_order_id IS NULL
                    AND s.account_id = i.account_id AND s.session_date = i.session_date
                    AND s.trading_blocked = TRUE
                RETURNING i.version""", (account_id, self.day, client))
            updated = cur.fetchone() is not None
        return updated

    def record_ack(self, client, ack):
        if not isinstance(ack, dict) or ack.get("client_order_id") != client:
            raise DurableAdapterBlocked("ack_identity_mismatch")
        broker_id = ack.get("broker_order_id")
        if not isinstance(broker_id, str) or not broker_id:
            raise DurableAdapterBlocked("missing_broker_id")
        if not self.allow_durable_writes or not callable(self.fetch_paper_order):
            raise DurableAdapterBlocked("broker_status_observation_required")
        account_id = self._account_id(client)
        try:
            order = self.fetch_paper_order(client)
        except Exception:
            raise DurableAdapterBlocked("broker_status_observation_failed") from None
        if not isinstance(order, dict) or order.get("client_order_id") != client or order.get("id") != broker_id:
            raise DurableAdapterBlocked("broker_order_observation_mismatch")
        status = order.get("status")
        state = BROKER_STATES.get(status) if isinstance(status, str) else None
        if state is None:
            raise DurableAdapterBlocked("broker_status_unrecognized")

        with self.connect() as conn, conn.transaction(), conn.cursor() as cur:
            self._verify_binding(cur, account_id)
            cur.execute("""UPDATE bot2_paper.order_intents
                SET state = %s, broker_order_id = %s, version = version + 1, updated_at = now()
                WHERE account_id = %s AND session_date = %s AND client_order_id = %s
                    AND state = 'unknown' AND broker_order_id IS NULL
                RETURNING version""", (state, broker_id, account_id, self.day, client))
            updated = cur.fetchone() is not None
            if updated:
                cur.execute("""INSERT INTO bot2_paper.order_events
                    (account_id, client_order_id, broker_order_id, broker_status, event_at)
                    VALUES (%s, %s, %s, %s, now())""",
                    (account_id, client, broker_id, status))
        return updated


    def claim_exit_once(self, client, action):
        """Commit a single attempt for this bound entry and exit action."""
        if not self.allow_durable_writes:
            raise DurableAdapterBlocked("exit_claim_writes_disabled")
        if not isinstance(action, dict) or action.get("environment") != "PAPER":
            raise DurableAdapterBlocked("invalid_exit_claim")
        kind = action.get("kind")
        if kind == "cancel_protection":
            target = action.get("order_id")
            if not isinstance(target, str) or not target.strip():
                raise DurableAdapterBlocked("invalid_exit_claim")
        elif kind == "close_position" and isinstance(action.get("order"), dict):
            target = ""
        else:
            raise DurableAdapterBlocked("invalid_exit_claim")
        digest = hashlib.sha256(json.dumps(
            action, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()).hexdigest()

        account_id = self._account_id(client)
        with self.connect() as conn, conn.transaction(), conn.cursor() as cur:
            self._verify_binding(cur, account_id)
            cur.execute("""INSERT INTO bot2_paper.pilot_exit_claims
                (account_id, entry_client_order_id, action_kind, target, action_digest)
                SELECT i.account_id, i.client_order_id, %s, %s, %s
                FROM bot2_paper.order_intents AS i
                JOIN bot2_paper.sessions AS s ON s.account_id = i.account_id
                    AND s.session_date = i.session_date
                WHERE i.account_id = %s AND i.session_date = %s AND i.client_order_id = %s
                    AND i.state = 'filled' AND i.broker_order_id IS NOT NULL AND s.trading_blocked
                ON CONFLICT DO NOTHING
                RETURNING action_kind""", (kind, target, digest, account_id, self.day, client))
            committed = cur.fetchone() is not None
        return committed


    def reconcile_filled_entry(self, client, broker_id):
        """Record a confirmed one-share fill for the already acknowledged entry."""
        if not self.allow_durable_writes or not callable(self.fetch_paper_order):
            raise DurableAdapterBlocked("fill_reconciliation_disabled")
        if not isinstance(broker_id, str) or not broker_id:
            raise DurableAdapterBlocked("missing_broker_id")
        account_id = self._account_id(client)
        try:
            order = self.fetch_paper_order(client)
        except Exception:
            raise DurableAdapterBlocked("broker_status_observation_failed") from None
        if (not isinstance(order, dict) or order.get("id") != broker_id
                or order.get("client_order_id") != client or order.get("status") != "filled"
                or order.get("side") != "buy" or order.get("order_class") != "bracket"):
            raise DurableAdapterBlocked("broker_entry_fill_unverified")
        try:
            quantity = Decimal(str(order.get("filled_qty")))
        except InvalidOperation:
            raise DurableAdapterBlocked("broker_entry_fill_unverified") from None
        if not quantity.is_finite() or quantity != 1:
            raise DurableAdapterBlocked("broker_entry_fill_unverified")

        with self.connect() as conn, conn.transaction(), conn.cursor() as cur:
            self._verify_binding(cur, account_id)
            cur.execute("""UPDATE bot2_paper.order_intents
                SET state = 'filled', version = version + 1, updated_at = now()
                WHERE account_id = %s AND session_date = %s AND client_order_id = %s
                    AND broker_order_id = %s AND symbol = %s
                    AND state IN ('submitted', 'accepted', 'partially_filled')
                RETURNING version""", (account_id, self.day, client, broker_id, order.get("symbol")))
            changed = cur.fetchone() is not None
            if changed:
                cur.execute("""INSERT INTO bot2_paper.order_events
                    (account_id, client_order_id, broker_order_id, broker_status, event_at)
                    VALUES (%s, %s, %s, 'filled', now())""", (account_id, client, broker_id))
        return changed
