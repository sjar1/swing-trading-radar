"""Offline cross-branch dry run for Bot 2.

From the strategy checkout, add the execution checkout to PYTHONPATH and run
python check_second_paper_integration.py. The existing pilot fixture injects
a fake broker and ledger. This check needs no credentials or network.
"""
from decimal import Decimal
import unittest

from intraday_single_order_lifecycle import LifecycleBlocked
from second_paper_capital_strategy import plan
import test_intraday_single_order_lifecycle as pilot_tests


class StrategyIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(equity=5000, cash=5000, price=100,
                           spread_pct="0.001", avg_dollar_volume=20_000_000,
                           quote_fresh=True, second_account_verified=True)
        self.pilot = pilot_tests.SupervisedEntryTests()
        self.pilot.setUp()

    def test_planner_limits(self):
        candidate = plan(**self.inputs)
        self.assertEqual(candidate["quantity"], 40)
        self.assertEqual(Decimal(candidate["planned_risk_dollars"]), 20)
        self.assertFalse(candidate["ready_to_submit"])
        for overrides, reason in (
            ({"second_account_verified": False}, "ACCOUNT_SEPARATION_UNVERIFIED"),
            ({"realized_daily_pnl": -100}, "DAILY_LOSS_LIMIT"),
            ({"existing_exposure": 4500}, "INSUFFICIENT_CAPITAL"),
            ({"positions_open": 3}, "POSITION_CAP"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(plan(**(self.inputs | overrides))["status"],
                                 "BLOCKED_" + reason)

    def test_planner_prices_pass_pilot_with_one_share(self):
        for price in ("100.00", "101.01"):
            with self.subTest(price=price):
                self.pilot.setUp()
                candidate = plan(**(self.inputs | {"price": price}))
                self.pilot.order.update(
                    qty=str(candidate["quantity"]), limit_price=candidate["entry_limit"],
                    take_profit={"limit_price": candidate["target_limit"]},
                    stop_loss={"stop_price": candidate["stop_price"]},
                )
                self.pilot.preflight["quote_ask"] = price
                self.pilot.approval["payload"] = self.pilot.order.copy()
                with self.assertRaisesRegex(LifecycleBlocked, "invalid_supervised_pilot_order"):
                    self.pilot.run_entry()
                self.pilot.order["qty"] = "1"
                self.pilot.approval["payload"] = self.pilot.order.copy()
                self.assertTrue(self.pilot.run_entry()["ack_durable"])
                self.pilot.broker.post_entry.assert_called_once_with("/v2/orders", self.pilot.order)

    def test_below_minimum_reward_risk_never_posts(self):
        self.pilot.order["take_profit"] = {"limit_price": "101.49"}
        self.pilot.approval["payload"] = self.pilot.order.copy()
        with self.assertRaisesRegex(LifecycleBlocked, "invalid_supervised_pilot_order"):
            self.pilot.run_entry()
        self.pilot.ledger.mark_unknown.assert_not_called()
        self.pilot.broker.post_entry.assert_not_called()

    def test_compatible_pilot_rejects_wrong_account_and_duplicate(self):
        self.pilot.preflight["account_id"] = "wrong-account"
        with self.assertRaisesRegex(LifecycleBlocked, "supervised_paper_preflight_blocked"):
            self.pilot.run_entry()
        self.pilot.broker.post_entry.assert_not_called()
        self.pilot.preflight["account_id"] = self.pilot.approval["account_id"]
        self.assertTrue(self.pilot.run_entry()["ack_durable"])
        self.pilot.ledger.read_intent.return_value = ("unknown", None)
        with self.assertRaises(LifecycleBlocked):
            self.pilot.run_entry()
        self.pilot.broker.post_entry.assert_called_once()


if __name__ == "__main__":
    unittest.main()
