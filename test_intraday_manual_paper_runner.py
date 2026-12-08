"""Exercise Bot 2's manual dispatch through its real lifecycle functions."""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock, patch

from intraday_manual_paper_runner import run_manual_paper_action, LifecycleBlocked


class ManualPaperRunnerTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 7, 16, tzinfo=timezone.utc)
        self.account = {"id": "paper-bot2", "status": "ACTIVE",
                        "trading_blocked": False, "account_blocked": False}
        self.entry = {
            "symbol": "HIMS", "qty": "1", "side": "buy", "type": "limit",
            "order_class": "bracket", "time_in_force": "day",
            "limit_price": "100.00", "take_profit": {"limit_price": "100.75"},
            "stop_loss": {"stop_price": "99.50"},
            "client_order_id": "intraday-pilot-2026-12-07",
        }
        self.client = self.entry["client_order_id"]
        self.quote = {
            "account_id": self.account["id"], "paper_account_distinct_and_bound": True,
            "entry_window_open": True, "blocked_session_verified": True,
            "broker_trading_blocked": False, "flatten_executor_verified": True,
            "open_positions": 0, "open_orders": 0, "unresolved_intents": 0, "exit_claims": 0,
            "quote_timestamp": self.now, "quote_symbol": "HIMS",
            "quote_ask": "100.00", "buying_power": "5000",
        }
        self.approval = {"environment": "PAPER", "account_id": self.account["id"],
                         "payload": self.entry, "expires_at": self.now + timedelta(minutes=5)}
        broker_patch = patch("intraday_manual_paper_runner.PaperPilotBroker")
        ledger_patch = patch("intraday_manual_paper_runner.DurablePilotAdapter")
        self.addCleanup(broker_patch.stop)
        self.addCleanup(ledger_patch.stop)
        self.broker_class = broker_patch.start()
        self.broker = self.broker_class.return_value
        self.ledger = ledger_patch.start().return_value
        self.broker.get.return_value = self.account
        self.ledger.reserve_entry.return_value = True
        self.ledger.read_intent.return_value = ("reserved", None)
        self.ledger.mark_unknown.return_value = True
        self.ledger.record_ack.return_value = True

    def dispatch(self, mode, request, **options):
        return run_manual_paper_action(
            mode=mode, request=request, account_id=self.account["id"], now=self.now,
            credentials={"key": "test-key", "secret": "test-secret"},
            connection_factory=Mock(), **options,
        )

    def test_entry_order_and_duplicate(self):
        def paper_post(path, payload):
            self.ledger.reserve_entry.assert_called_once_with(self.entry)
            self.ledger.mark_unknown.assert_called_once_with(self.client)
            self.assertEqual((path, payload), ("/v2/orders", self.entry))
            return {"id": "paper-entry", "client_order_id": self.client}

        self.broker.post_entry.side_effect = paper_post
        options = dict(approval=self.approval, preflight=self.quote, broker_writes_enabled=True)
        self.assertTrue(self.dispatch("entry", self.entry, **options)["ack_durable"])
        self.ledger.reserve_entry.return_value = False
        with self.assertRaisesRegex(LifecycleBlocked, "entry_already_reserved"):
            self.dispatch("entry", self.entry, **options)
        self.broker.post_entry.assert_called_once()

    def test_uncertified_exit_blocks_entry_before_reservation(self):
        quote = self.quote | {"flatten_executor_verified": False}
        with self.assertRaisesRegex(LifecycleBlocked, "preflight_blocked"):
            self.dispatch("entry", self.entry, approval=self.approval,
                          preflight=quote, broker_writes_enabled=True)
        self.ledger.reserve_entry.assert_not_called()
        self.broker.post_entry.assert_not_called()

    def test_reconcile_unknown_entry_without_broker_write(self):
        self.ledger.read_intent.side_effect = [("unknown", None), ("filled", "paper-entry")]
        legs = [
            {"symbol": "HIMS", "side": "sell", "qty": "1", "type": "limit", "limit_price": "100.75"},
            {"symbol": "HIMS", "side": "sell", "qty": "1", "type": "stop", "stop_price": "99.50"},
        ]
        self.broker.get.side_effect = [self.account, self.entry | {
            "id": "paper-entry", "status": "filled", "filled_qty": "1", "legs": legs,
        }]
        result = self.dispatch("reconcile_entry", self.entry)
        self.assertTrue(result["filled_entry_and_linked_exit_terms_verified"])
        self.assertFalse(self.broker_class.call_args.kwargs["allow_writes"])
        self.broker.post_entry.assert_not_called()

    @patch("intraday_manual_paper_runner.read_pilot_exit_plan")
    def test_close_requires_fresh_plan_and_durable_claim(self, read_plan):
        sell = {"symbol": "HIMS", "side": "sell", "qty": "1", "type": "market",
                "time_in_force": "day", "client_order_id": "intraday-exit-2026-12-07"}
        action = {"environment": "PAPER", "kind": "close_position", "order": sell}
        approval = self.approval | {"entry_client_order_id": self.client, "action": action}
        request = {"entry_client_order_id": self.client, "action": action}
        read_plan.return_value = {"reason": "protective_cancellation_required"}
        with self.assertRaisesRegex(LifecycleBlocked, "does_not_match_fresh_plan"):
            self.dispatch("exit", request, approval=approval, broker_writes_enabled=True)
        self.ledger.claim_exit_once.assert_not_called()
        self.broker.submit_exit.assert_not_called()
        read_plan.return_value = {"reason": "verified_position_ready_for_exit_review",
                                  "close": {"symbol": "HIMS", "side": "sell", "qty": "1"}}
        self.ledger.claim_exit_once.return_value = True
        self.broker.submit_exit.side_effect = lambda _: self.ledger.claim_exit_once.assert_called_once_with(
            self.client, action
        )
        self.assertTrue(self.dispatch("exit", request, approval=approval,
                                      broker_writes_enabled=True)["reconciliation_required"])
        self.broker.submit_exit.assert_called_once_with(sell)
