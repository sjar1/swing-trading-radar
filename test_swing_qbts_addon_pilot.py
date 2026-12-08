from datetime import datetime
import unittest

from swing_qbts_addon_pilot import CLIENT_ID, run
import test_swing_split_stop_ledger


class QbtsPilotTests(unittest.TestCase):
    def setUp(self):
        fixture = test_swing_split_stop_ledger.SplitStopLedgerTests()
        fixture.setUp()
        self.position = {**fixture.position, "side": "long", "asset_class": "us_equity"}
        self.orders = [fixture.oco, fixture.target]
        self.history = [fixture.bracket]
        self.now = datetime.fromisoformat("2026-12-08T18:40:00+00:00")
        self.payload = {"generated_at": self.now.isoformat(), "signals": [
            {"ticker": "QBTS", "date": "2026-12-08", "qualified": True, "strategy": "momentum",
             "price": 9.63, "stop_reference": 7.76}]}
        self.equity = "10000"
        self.sent = []
        self.prior = False

    def broker(self, method, path, payload=None):
        if method == "POST":
            self.sent.append(payload)
            return {"client_order_id": CLIENT_ID, "status": "accepted"}
        self.assertEqual(method, "GET")
        if path == "/v2/account":
            return {"id": "bot1", "status": "ACTIVE", "trading_blocked": False,
                    "equity": self.equity, "buying_power": "3000"}
        if path == "/v2/clock":
            return {"is_open": True, "timestamp": self.now.isoformat()}
        if path == "/v2/positions":
            return [self.position]
        if path == "/v2/positions/QBTS":
            return self.position
        if path.startswith("/v2/orders?status=open"):
            return self.orders
        if path.startswith("/v2/orders?status=all"):
            return self.history
        if "by_client_order_id" in path:
            if self.prior:
                return {"client_order_id": CLIENT_ID, "status": "filled"}
            raise RuntimeError("Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404")
        raise AssertionError(path)

    def pilot(self, approval=""):
        return run(self.payload, "bot1", approval, self.broker, self.now)

    def test_review_and_exact_approval(self):
        review = self.pilot()
        self.assertEqual(review["status"], "review_only")
        self.assertFalse(self.sent)
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            self.pilot("wrong")
        self.assertFalse(self.sent)
        self.assertEqual(self.pilot(review["approval"])["status"], "broker_acknowledged")
        [order] = self.sent
        self.assertEqual((order["symbol"], order["qty"], order["order_class"], order["time_in_force"]),
                         ("QBTS", "1", "bracket", "gtc"))
        self.assertEqual(order["stop_loss"], {"stop_price": review["stop"]})
        self.assertEqual(order["take_profit"], {"limit_price": review["target"]})

    def test_todays_low_headroom_blocks(self):
        self.equity = "7184.74"
        with self.assertRaisesRegex(RuntimeError, "Zero eligible"):
            self.pilot()
        self.assertFalse(self.sent)

    def test_repeat_pilot_blocks(self):
        review = self.pilot()
        self.prior = True
        with self.assertRaisesRegex(RuntimeError, "already has"):
            self.pilot(review["approval"])
        self.assertFalse(self.sent)

    def test_pending_buy_blocks(self):
        self.orders.append({"id": "new-buy", "side": "buy", "symbol": "QBTS"})
        with self.assertRaisesRegex(RuntimeError, "Pending buys"):
            self.pilot()
        self.assertFalse(self.sent)
