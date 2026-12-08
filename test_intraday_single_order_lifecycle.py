from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock
from intraday_single_order_lifecycle import execute_exit_step, execute_one, LifecycleBlocked, recovery_action, run_supervised_entry, run_supervised_exit, reconcile_supervised_entry

def payload():
    return {"symbol":"HIMS","qty":"1","side":"buy","type":"limit",
            "time_in_force":"day","limit_price":"100.00","order_class":"bracket",
            "take_profit":{"limit_price":"103.00"},
            "stop_loss":{"stop_price":"99.00"},"client_order_id":"intraday-test-once"}

class LifecycleTests(unittest.TestCase):
    def setup(self):
        events=[]
        def read(client):
            events.append("read")
            return ("reserved",None)
        def mark(client):
            events.append("commit_unknown")
            return True
        def post(path,data):
            events.append("post")
            return {"id":"paper-1","client_order_id":data["client_order_id"]}
        def ack(client,response):
            events.append("commit_ack")
            return True
        args=dict(payload=payload(),account_isolated=True,flatten_executor_verified=True,
                  session_authorized=True,read_intent=read,mark_unknown=mark,
                  post=post,record_ack=ack)
        return events,args
    def test_commit_before_post_then_ack(self):
        events,args=self.setup()
        self.assertTrue(execute_one(**args)["ack_durable"])
        self.assertEqual(events,["read","commit_unknown","post","commit_ack"])
    def test_no_flatten_no_post(self):
        events,args=self.setup();args["flatten_executor_verified"]=False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_no_session_no_post(self):
        events,args=self.setup();args["session_authorized"]=False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_existing_unknown_no_post(self):
        events,args=self.setup();args["read_intent"]=lambda client:("unknown",None)
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_failed_commit_no_post(self):
        events,args=self.setup();args["mark_unknown"]=lambda client:False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertNotIn("post",events)
    def test_commit_exception_no_post(self):
        events,args=self.setup()
        def fail(client):raise RuntimeError("database")
        args["mark_unknown"]=fail
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertNotIn("post",events)
    def test_network_timeout_never_retries(self):
        events,args=self.setup()
        def timeout(path,data):
            events.append("post")
            raise TimeoutError("ambiguous")
        args["post"]=timeout
        with self.assertRaisesRegex(LifecycleBlocked,"never_retry"):execute_one(**args)
        self.assertEqual(events,["read","commit_unknown","post"])
    def test_ack_commit_failure_never_reposts(self):
        events,args=self.setup();args["record_ack"]=lambda client,ack:False
        with self.assertRaisesRegex(LifecycleBlocked,"no_retry"):execute_one(**args)
        self.assertEqual(events,["read","commit_unknown","post"])
    def test_invalid_payload_never_claims_or_posts(self):
        events, args = self.setup()
        args["payload"]["qty"] = "2"
        with self.assertRaisesRegex(LifecycleBlocked, "invalid_pilot_order_no_submission"):
            execute_one(**args)
        self.assertEqual(events, ["read"])

    def test_unknown_recovery_is_manual(self):
        self.assertEqual(recovery_action("unknown",None),"manual_broker_reconciliation_no_retry")

class ExitStepTests(unittest.TestCase):
    def setUp(self):
        self.approved = {"environment": "PAPER", "kind": "cancel_protection", "order_id": "stop"}
        self.read = Mock(return_value={"reason": "protective_cancellation_required",
                                       "cancel_order_ids": ["stop", "target"]})
        self.claim, self.cancel, self.sell = Mock(return_value=True), Mock(), Mock()

    def run_exit(self):
        return execute_exit_step(approved_action=self.approved, read_exit_plan=self.read,
                                 claim_once=self.claim, cancel_order=self.cancel,
                                 submit_exit=self.sell)

    def test_only_exact_approved_leg_can_be_canceled(self):
        self.cancel.side_effect = lambda _: self.claim.assert_called_once_with(self.approved)
        self.assertTrue(self.run_exit()["reconciliation_required"])
        self.cancel.assert_called_once_with("stop")
        self.sell.assert_not_called()

    def test_close_waits_for_fresh_confirmation(self):
        order = {"symbol": "HIMS", "side": "sell", "qty": "1", "type": "market",
                 "time_in_force": "day", "client_order_id": "intraday-exit-pilot"}
        self.approved = {"environment": "PAPER", "kind": "close_position", "order": order}
        with self.assertRaisesRegex(LifecycleBlocked, "does_not_match_fresh_plan"):
            self.run_exit()
        self.claim.assert_not_called()
        self.sell.assert_not_called()
        self.read.return_value = {"reason": "verified_position_ready_for_exit_review",
                                  "close": {"symbol": "HIMS", "side": "sell", "qty": "1"}}
        self.assertTrue(self.run_exit()["reconciliation_required"])
        self.sell.assert_called_once_with(order)

    def test_ambiguous_cancel_cannot_run_again_after_consumed_claim(self):
        self.claim.side_effect = [True, False]
        self.cancel.side_effect = TimeoutError()
        with self.assertRaisesRegex(LifecycleBlocked, "reconcile_no_retry"):
            self.run_exit()
        with self.assertRaisesRegex(LifecycleBlocked, "missing_no_broker_write"):
            self.run_exit()
        self.cancel.assert_called_once_with("stop")
        self.sell.assert_not_called()

    def test_wrong_order_or_live_environment_stops_before_claim(self):
        self.approved["order_id"] = "unrelated"
        with self.assertRaisesRegex(LifecycleBlocked, "does_not_match_fresh_plan"):
            self.run_exit()
        self.approved["environment"] = "LIVE"
        with self.assertRaisesRegex(LifecycleBlocked, "paper_exit_approval_required"):
            self.run_exit()
        self.claim.assert_not_called()
        self.cancel.assert_not_called()


class SupervisedEntryTests(unittest.TestCase):
    def setUp(self):
        now = datetime(2026, 12, 4, 15, tzinfo=timezone.utc)
        self.order = payload()
        self.ledger = Mock()
        self.ledger.reserve_entry.return_value = True
        self.ledger.read_intent.return_value = ("reserved", None)
        self.ledger.mark_unknown.return_value = True
        self.ledger.record_ack.return_value = True
        self.broker = Mock()
        self.broker.get.return_value = {"id": "bot2", "status": "ACTIVE",
                                        "trading_blocked": False, "account_blocked": False}
        self.broker.post_entry.return_value = {
            "id": "paper-order", "client_order_id": self.order["client_order_id"],
        }
        self.approval = {"environment": "PAPER", "account_id": "bot2",
                         "expires_at": now + timedelta(minutes=5), "payload": payload()}
        self.preflight = {
            "account_id": "bot2", "paper_account_distinct_and_bound": True,
            "entry_window_open": True, "blocked_session_verified": True,
            "broker_trading_blocked": False, "flatten_executor_verified": True,
            "open_positions": 0, "open_orders": 0, "unresolved_intents": 0, "exit_claims": 0,
            "quote_timestamp": now, "quote_symbol": "HIMS", "quote_ask": "100.00",
            "buying_power": "5000",
        }
        self.now = now

    def run_entry(self):
        return run_supervised_entry(payload=self.order, approval=self.approval,
                                    preflight=self.preflight, now=self.now,
                                    ledger=self.ledger, broker=self.broker)

    def test_durable_claim_precedes_broker_write(self):
        self.broker.post_entry.side_effect = lambda *args: (
            self.ledger.mark_unknown.assert_called_once_with(self.order["client_order_id"])
            or self.broker.post_entry.return_value
        )
        self.assertTrue(self.run_entry()["ack_durable"])
        self.broker.post_entry.assert_called_once_with("/v2/orders", self.order)
        self.ledger.record_ack.assert_called_once()

    def test_changed_order_or_expired_approval_blocks_all_callbacks(self):
        self.approval["payload"]["limit_price"] = "99.00"
        with self.assertRaisesRegex(LifecycleBlocked, "exact_unexpired"):
            self.run_entry()
        self.approval["payload"] = payload()
        self.approval["expires_at"] = self.now
        with self.assertRaisesRegex(LifecycleBlocked, "exact_unexpired"):
            self.run_entry()
        self.assertEqual(self.ledger.mock_calls, [])
        self.broker.post_entry.assert_not_called()

    def test_stale_quote_or_unverified_exit_blocks_before_reservation(self):
        self.preflight["quote_timestamp"] -= timedelta(seconds=31)
        with self.assertRaisesRegex(LifecycleBlocked, "fresh_pilot_quote_required"):
            self.run_entry()
        self.preflight["quote_timestamp"] = self.now
        self.preflight["flatten_executor_verified"] = False
        with self.assertRaisesRegex(LifecycleBlocked, "supervised_paper_preflight_blocked"):
            self.run_entry()
        self.assertEqual(self.ledger.mock_calls, [])
        self.broker.post_entry.assert_not_called()

    def test_quote_above_limit_does_not_change_approved_order(self):
        self.preflight["quote_ask"] = "100.01"
        with self.assertRaisesRegex(LifecycleBlocked, "approved_limit"):
            self.run_entry()
        self.assertEqual(self.ledger.mock_calls, [])
        self.broker.post_entry.assert_not_called()


    def test_duplicate_reservation_blocks_before_submission(self):
        self.ledger.reserve_entry.return_value = False
        with self.assertRaisesRegex(LifecycleBlocked, "entry_already_reserved"):
            self.run_entry()
        self.ledger.mark_unknown.assert_not_called()
        self.broker.post_entry.assert_not_called()

    def test_reconcile_unknown_filled_order_without_resubmitting(self):
        fills = [{
            "symbol": "HIMS", "side": "sell", "qty": "1",
            "type": kind, price_key: price,
        } for kind, price_key, price in (
            ("limit", "limit_price", "103.00"), ("stop", "stop_price", "99.00"),
        )]
        order = self.order | {"id": "paper-order", "status": "filled",
                              "filled_qty": "1", "legs": fills}
        self.broker.get.side_effect = [self.broker.get.return_value, order]
        self.ledger.read_intent.side_effect = [("unknown", None), ("filled", "paper-order")]
        result = reconcile_supervised_entry(payload=self.order, account_id="bot2",
                                            ledger=self.ledger, broker=self.broker)
        self.assertTrue(result["filled_entry_and_linked_exit_terms_verified"])
        self.ledger.record_ack.assert_called_once_with(
            self.order["client_order_id"],
            {"client_order_id": self.order["client_order_id"], "broker_order_id": "paper-order"},
        )
        self.broker.post_entry.assert_not_called()

    def test_missing_protective_legs_block_fill_reconciliation(self):
        order = self.order | {"id": "paper-order", "status": "filled",
                              "filled_qty": "1", "legs": []}
        self.broker.get.side_effect = [self.broker.get.return_value, order]
        self.ledger.read_intent.return_value = ("unknown", None)
        with self.assertRaisesRegex(LifecycleBlocked, "linked_exits_unverified"):
            reconcile_supervised_entry(payload=self.order, account_id="bot2",
                                       ledger=self.ledger, broker=self.broker)
        self.ledger.record_ack.assert_not_called()
        self.broker.post_entry.assert_not_called()


class SupervisedExitApprovalTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 7, 20, 50, tzinfo=timezone.utc)
        self.entry = "intraday-pilot-2026-12-07"
        self.order = {"symbol": "HIMS", "qty": "1", "side": "sell",
                      "type": "market", "time_in_force": "day",
                      "client_order_id": "intraday-exit-2026-12-07"}
        self.action = {"environment": "PAPER", "kind": "close_position", "order": self.order}
        self.approval = {"environment": "PAPER", "account_id": "bot2",
                         "entry_client_order_id": self.entry, "action": self.action,
                         "expires_at": self.now + timedelta(minutes=5)}
        self.broker = Mock()
        self.broker.get.return_value = {"id": "bot2", "status": "ACTIVE",
                                        "trading_blocked": False, "account_blocked": False}
        self.ledger = Mock()
        self.ledger.claim_exit_once.return_value = True
        self.read = Mock(return_value={"reason": "verified_position_ready_for_exit_review",
                                      "close": {"symbol": "HIMS", "qty": "1", "side": "sell"}})

    def run_exit(self):
        return run_supervised_exit(
            entry_client_order_id=self.entry, action=self.action, approval=self.approval,
            account_id="bot2", now=self.now, read_exit_plan=self.read,
            ledger=self.ledger, broker=self.broker,
        )

    def test_close_claim_is_scoped_and_replay_is_blocked(self):
        self.broker.submit_exit.side_effect = lambda _: self.ledger.claim_exit_once.assert_called_once_with(
            self.entry, self.action
        )
        self.assertTrue(self.run_exit()["reconciliation_required"])
        self.read.assert_called_once_with(self.entry)
        self.ledger.claim_exit_once.return_value = False
        with self.assertRaisesRegex(LifecycleBlocked, "missing_no_broker_write"):
            self.run_exit()
        self.broker.submit_exit.assert_called_once_with(self.order)

    def test_expired_approval_and_wrong_account_fail_before_claim(self):
        self.approval["expires_at"] = self.now
        with self.assertRaisesRegex(LifecycleBlocked, "exact_bound"):
            self.run_exit()
        self.broker.get.assert_not_called()
        self.approval["expires_at"] = self.now + timedelta(minutes=5)
        self.broker.get.return_value["id"] = "bot1"
        with self.assertRaisesRegex(LifecycleBlocked, "account_unverified"):
            self.run_exit()
        self.read.assert_not_called()
        self.ledger.claim_exit_once.assert_not_called()
        self.broker.submit_exit.assert_not_called()


if __name__=="__main__":unittest.main()
