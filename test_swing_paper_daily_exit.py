from datetime import datetime
import unittest
from unittest.mock import Mock

from swing_paper_daily_exit import run


class DailyExitTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-07T14:45:00-06:00")
        self.position = {"symbol": "LOSER", "qty": "3", "qty_available": "3",
                         "current_price": "10", "unrealized_pl": "-25",
                         "asset_class": "us_equity", "side": "long"}
        self.orders = []
        self.history = []
        self.exists = False
        self.market_open = True
        self.broker = Mock(side_effect=self.reply)

    def reply(self, method, path, payload=None):
        if method in {"PATCH", "POST"}:
            return {"client_order_id": payload["client_order_id"], "status": "accepted"}
        if path == "/v2/account":
            return {"id": "swing-paper"}
        if path == "/v2/clock":
            return {"is_open": self.market_open, "timestamp": self.now.isoformat()}
        if path.startswith("/v2/orders:by_client_order_id"):
            if self.exists:
                return {"status": "filled"}
            raise RuntimeError("Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404")
        if path == "/v2/positions":
            return [{**self.position, "symbol": "WINNER", "unrealized_pl": "5"}, self.position]
        if path == "/v2/positions/LOSER":
            return self.position
        if path.startswith("/v2/orders?"):
            self.assertIn("symbols=LOSER", path)
            return self.history if "status=all" in path else self.orders
        raise AssertionError(path)

    def mutations(self):
        return [call.args for call in self.broker.call_args_list if call.args[0] != "GET"]

    def test_rank_fresh_positions_by_dollar_pnl_and_sell_once(self):
        self.assertIn("acknowledged", run(self.now, True, "swing-paper", self.broker))
        self.exists = True
        self.assertIn("already exists", run(self.now, True, "swing-paper", self.broker))
        [(method, path, payload)] = self.mutations()
        self.assertEqual((method, path), ("POST", "/v2/orders"))
        self.assertEqual(payload, {"symbol": "LOSER", "qty": "3", "side": "sell",
                                   "type": "market", "time_in_force": "day",
                                   "client_order_id": "bot1-daily-exit-2026-12-07"})

    def test_reprice_linked_target_and_leave_stop_untouched(self):
        sell = {"symbol": "LOSER", "side": "sell", "time_in_force": "gtc",
                "qty": "3", "filled_qty": "0"}
        self.orders = [{"order_class": "bracket", "side": "buy", "status": "filled",
                        "legs": [{**sell, "id": "target", "status": "new",
                                  "type": "limit", "limit_price": "12"},
                                 {**sell, "id": "stop", "status": "held",
                                  "type": "stop", "stop_price": "9"}]}]
        self.history = self.orders
        self.orders = [self.history[0]["legs"][0]]
        run(self.now, True, "swing-paper", self.broker)
        self.assertEqual(self.mutations(), [("PATCH", "/v2/orders/target",
                                             {"limit_price": "9.95",
                                              "client_order_id": "bot1-daily-exit-2026-12-07"})])

    def test_preview_and_unknown_protection_do_not_write(self):
        self.assertIn("Preview: LOSER", run(self.now, False, "swing-paper", self.broker))
        self.orders = [{"order_class": "simple", "type": "stop"}]
        self.assertIn("blocks", run(self.now, True, "swing-paper", self.broker))
        self.assertFalse(self.mutations())

    def test_nonnegative_portfolio_does_not_propose_or_submit_exit(self):
        for pnl in ("0", "0.01"):
            self.position["unrealized_pl"] = pnl
            for execute in (False, True):
                self.assertIn("No negative", run(self.now, execute, "swing-paper", self.broker))
        self.assertFalse(self.mutations())

    def test_candidate_turns_nonnegative_before_submission(self):
        self.broker.side_effect = lambda method, path, payload=None: (
            {**self.position, "unrealized_pl": "0"} if path == "/v2/positions/LOSER"
            else self.reply(method, path, payload)
        )
        self.assertIn("no longer negative", run(self.now, True, "swing-paper", self.broker))
        self.assertFalse(self.mutations())

    def test_closed_or_late_runs_do_not_write(self):
        self.market_open = False
        self.assertIn("closed", run(self.now, True, "swing-paper", self.broker))
        self.assertIn("Outside", run(self.now.replace(minute=50), True, "swing-paper", self.broker))
        self.assertFalse(self.mutations())

    def test_reject_wrong_paper_account(self):
        with self.assertRaisesRegex(RuntimeError, "mismatch"):
            run(self.now, True, "wrong-paper", self.broker)
        self.assertFalse(self.mutations())
