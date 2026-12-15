import unittest
from unittest.mock import MagicMock, Mock
from datetime import datetime
from zoneinfo import ZoneInfo
from intraday_flatten_controller import liquidation_plan, pilot_exit_plan, read_pilot_exit_plan, rehearse_pilot_exit

NOW=datetime(2026,11,18,15,40,tzinfo=ZoneInfo("America/New_York"))
DAY={"date":"2026-11-18","open":"09:30","close":"16:00"}
EARLY={"date":"2026-11-18","open":"09:30","close":"13:00"}
LEDGER={"version":1,"session_date":"2026-11-18","entries":{}}
ORDER={"id":"a","symbol":"SPY","client_order_id":"intraday-20261118-SPY-a","status":"new"}

class FlattenControllerTests(unittest.TestCase):
    def run_plan(self, **kw):
        return liquidation_plan(kw.get("calendar",DAY),kw.get("clock",{"is_open":True}),
                                kw.get("now",NOW),kw.get("positions",[]),
                                kw.get("orders",[]),kw.get("ledger",LEDGER),
                                kw.get("dedicated",True))
    def test_never_executes(self):
        self.assertFalse(self.run_plan()["execution_enabled"])
    def test_empty_flatten_window(self):
        self.assertEqual(self.run_plan()["reason"],"no_positions")
    def test_owned_order_proposed_for_cancel(self):
        self.assertEqual(self.run_plan(orders=[ORDER])["cancel_order_ids"],["a"])
    def test_non_dedicated_blocks(self):
        self.assertEqual(self.run_plan(dedicated=False)["reason"],"dedicated_account_not_verified")
    def test_unowned_order_blocks(self):
        self.assertEqual(self.run_plan(orders=[{**ORDER,"client_order_id":"swing-SPY"}])["reason"],"unowned_open_order")
    def test_position_blocks_without_fill_attribution(self):
        self.assertEqual(self.run_plan(positions=[{"symbol":"SPY","qty":"1"}])["reason"],"position_fill_attribution_unverified")
    def test_missing_ledger_blocks(self):
        self.assertEqual(self.run_plan(ledger=None)["reason"],"durable_ledger_unverified")
    def test_outside_window_blocks(self):
        self.assertEqual(self.run_plan(now=NOW.replace(hour=14))["reason"],"outside_flatten_window")
    def test_early_close_flatten(self):
        self.assertEqual(self.run_plan(calendar=EARLY,now=NOW.replace(hour=12,minute=40))["reason"],"no_positions")
    def test_early_close_outside_window(self):
        self.assertEqual(self.run_plan(calendar=EARLY,now=NOW.replace(hour=12,minute=10))["reason"],"outside_flatten_window")
    def test_clock_disagreement_blocks(self):
        self.assertEqual(self.run_plan(clock={"is_open":False})["reason"],"calendar_unverified")
    def test_duplicate_order_blocks(self):
        self.assertEqual(self.run_plan(orders=[ORDER,ORDER])["reason"],"duplicate_order_id")
    def test_invalid_open_order_state_blocks(self):
        self.assertEqual(self.run_plan(orders=[{**ORDER,"status":"filled"}])["reason"],"unexpected_open_order_status")

class PilotExitRehearsalTests(unittest.TestCase):
    def run_rehearsal(self, **overrides):
        account = "mock-paper-account"
        position = {"symbol": "SPY", "qty": "1"}
        entry = {"account_id": account, "symbol": "SPY", "side": "buy",
                 "status": "filled", "filled_qty": "1", "id": "entry"}
        before = {"account_id": account, "positions": [position],
                  "open_orders": [{**ORDER, "side": "sell"}]}
        after_cancel = {**before, "open_orders": []}
        after_exit = {**after_cancel, "positions": [],
                      "exit_fill": {**entry, "id": "exit", "side": "sell"}}
        args = dict(calendar_day=DAY, broker_clock={"is_open": True}, now=NOW,
                    bound_account=account, entry=entry, protective_order_ids={"a"},
                    before=before, after_cancel=after_cancel, after_exit=after_exit)
        args.update(overrides)
        return rehearse_pilot_exit(**args)

    def test_verified_exit_has_no_broker_writes(self):
        result = self.run_rehearsal()
        self.assertTrue(result["verified"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["orders_submitted"], 0)

    def test_early_close_uses_exchange_close_time(self):
        self.assertTrue(self.run_rehearsal(calendar_day=EARLY,
                        now=NOW.replace(hour=12, minute=40))["verified"])

    def test_untracked_protective_order_blocks(self):
        self.assertEqual(self.run_rehearsal(protective_order_ids={"other"})["reason"],
                         "open_order_ownership_unverified")

    def test_wrong_account_blocks(self):
        self.assertEqual(self.run_rehearsal(bound_account="other")["reason"],
                         "account_or_inventory_unverified")

    def test_unconfirmed_cancellation_blocks(self):
        observed = {"account_id": "mock-paper-account",
                    "positions": [{"symbol": "SPY", "qty": "1"}], "open_orders": [ORDER]}
        self.assertEqual(self.run_rehearsal(after_cancel=observed)["reason"],
                         "cancellation_unconfirmed")

    def test_flat_snapshot_without_exit_fill_blocks(self):
        observed = {"account_id": "mock-paper-account", "positions": [], "open_orders": []}
        self.assertEqual(self.run_rehearsal(after_exit=observed)["reason"],
                         "exit_fill_unverified")

    def test_residual_position_blocks(self):
        observed = {"account_id": "mock-paper-account",
                    "positions": [{"symbol": "SPY", "qty": "1"}], "open_orders": []}
        self.assertEqual(self.run_rehearsal(after_exit=observed)["reason"], "account_not_flat")


class PilotExitPlanTests(unittest.TestCase):
    def plan(self, statuses=("new", "held"), **overrides):
        account = "bot2-paper"
        intent = {"account_id": account, "state": "filled", "broker_order_id": "entry",
                  "client_order_id": "intraday-pilot", "symbol": "SPY"}
        legs = [{"id": order_id, "status": status, "side": "sell",
                 "symbol": "SPY", "filled_qty": "0"}
                for order_id, status in zip(("take-profit", "stop-loss"), statuses)]
        parent = {"id": "entry", "client_order_id": "intraday-pilot", "symbol": "SPY",
                  "side": "buy", "order_class": "bracket", "status": "filled",
                  "filled_qty": "1", "legs": legs}
        orders = [leg for leg in legs if leg["status"] not in {"canceled", "expired"}]
        options = dict(calendar_day=DAY, broker_clock={"is_open": True}, now=NOW,
                       account_id=account, bound_account=account, intent=intent,
                       parent=parent, positions=[{"symbol": "SPY", "qty": "1"}],
                       open_orders=orders)
        options.update(overrides)
        return pilot_exit_plan(**options)

    def test_proposes_only_exact_bracket_legs(self):
        result = self.plan()
        self.assertEqual(result["cancel_order_ids"], ["stop-loss", "take-profit"])
        self.assertIsNone(result["close"])
        self.assertFalse(result["execution_enabled"])

    def test_held_sibling_omitted_from_flat_list_allows_only_visible_cancel(self):
        result = self.plan(open_orders=[{"id": "take-profit"}])
        self.assertEqual(result["cancel_order_ids"], ["take-profit"])
        self.assertIsNone(result["close"])

    def test_missing_active_leg_and_held_leg_alone_both_block(self):
        missing_live = self.plan(open_orders=[{"id": "stop-loss"}])
        held_only = self.plan(statuses=("canceled", "held"), open_orders=[])
        for result in (missing_live, held_only):
            self.assertEqual(result["reason"], "protective_inventory_unverified")
            self.assertEqual(result["cancel_order_ids"], [])
            self.assertIsNone(result["close"])

    def test_requires_terminal_legs_before_proposing_close(self):
        result = self.plan(statuses=("canceled", "expired"))
        self.assertEqual(result["close"], {"symbol": "SPY", "qty": "1", "side": "sell"})
        self.assertEqual(result["cancel_order_ids"], [])
        self.assertFalse(result["execution_enabled"])

    def test_unrelated_order_or_missing_leg_fails_closed(self):
        self.assertEqual(self.plan(open_orders=[{"id": "unrelated"}])["reason"],
                         "open_order_ownership_unverified")
        self.assertEqual(self.plan(open_orders=[])["reason"], "protective_inventory_unverified")

    def test_wrong_account_or_mismatched_position_fails_closed(self):
        self.assertEqual(self.plan(account_id="bot1-paper")["reason"], "account_binding_mismatch")
        self.assertEqual(self.plan(positions=[{"symbol": "SPY", "qty": "2"}])["reason"],
                         "position_attribution_unverified")

    def test_supervised_early_exit_uses_entry_window_only(self):
        morning = NOW.replace(hour=11)
        self.assertEqual(self.plan(now=morning)["reason"], "outside_flatten_window")
        approved = self.plan(now=morning, supervised_early_exit=True)
        self.assertEqual(approved["reason"], "protective_cancellation_required")
        self.assertIsNone(approved["close"])
        too_early = self.plan(now=NOW.replace(hour=9, minute=35), supervised_early_exit=True)
        self.assertEqual(too_early["reason"], "outside_flatten_window")

    def test_after_close_fails_closed(self):
        self.assertEqual(self.plan(now=NOW.replace(hour=16), broker_clock={"is_open": False})["reason"],
                         "outside_flatten_window")


class ReadPilotExitPlanTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = self.connection.__enter__.return_value.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = ("filled", "entry", "SPY")
        legs = [{"id": key, "symbol": "SPY", "side": "sell", "status": "new",
                 "filled_qty": "0"} for key in ("stop", "target")]
        self.responses = {
            "/v2/account": {"id": "bot2-paper"},
            "/v2/clock": {"is_open": True, "timestamp": NOW.isoformat()},
            "/v2/calendar?start=2026-11-18&end=2026-11-18": [DAY],
            "/v2/orders/entry?nested=true": {
                "id": "entry", "client_order_id": "intraday-pilot", "symbol": "SPY",
                "side": "buy", "order_class": "bracket", "status": "filled",
                "filled_qty": "1", "legs": legs,
            },
            "/v2/positions": [{"symbol": "SPY", "qty": "1"}],
            "/v2/orders?status=open&limit=500&nested=false": legs,
        }
        self.get = Mock(side_effect=self.responses.__getitem__)

    def read(self):
        return read_pilot_exit_plan(connection_factory=lambda: self.connection,
                                    paper_get=self.get, client_order_id="intraday-pilot",
                                    now=NOW)

    def test_scoped_read_and_fresh_broker_snapshot_propose_only_protective_legs(self):
        result = self.read()
        self.assertEqual(result["cancel_order_ids"], ["stop", "target"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(self.cursor.execute.call_args_list[0].args, ("SET TRANSACTION READ ONLY",))
        self.assertEqual(self.cursor.execute.call_args.args[1],
                         ("bot2-paper", NOW.date(), "intraday-pilot"))
        self.get.assert_any_call("/v2/orders/entry?nested=true")

    def test_missing_bound_intent_stops_before_inventory_reads(self):
        self.cursor.fetchone.return_value = None
        self.assertEqual(self.read()["reason"], "durable_fill_unverified")
        self.get.assert_called_once_with("/v2/account")

    def test_stale_clock_and_incomplete_order_inventory_block(self):
        clock = self.responses["/v2/clock"]
        clock["timestamp"] = NOW.replace(minute=30).isoformat()
        self.assertEqual(self.read()["reason"], "broker_clock_stale")
        clock["timestamp"] = NOW.isoformat()
        self.responses["/v2/orders?status=open&limit=500&nested=false"] = [{}] * 500
        self.assertEqual(self.read()["reason"], "protective_inventory_unverified")


if __name__=="__main__":
    unittest.main()
