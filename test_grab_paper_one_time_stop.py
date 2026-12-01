import unittest
from grab_paper_one_time_stop import preflight, submit, CLIENT_ID
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked

ENV = {"INTRADAY_PAPER_ORDERS": "0", "GRAB_PAPER_STOP_AUTHORIZATION": "SELL_139_GRAB_STOP_2.65",
       "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID": "intraday", "APCA_API_KEY_ID": "fake", "APCA_API_SECRET_KEY": "fake"}
ACCOUNT = {"id": "swing", "status": "ACTIVE", "trading_blocked": False, "account_blocked": False}
POSITIONS = [{"symbol": "GRAB", "qty": "139", "qty_available": "139", "current_price": "2.85"}]

def transport_factory(account=None, positions=None, orders=None, history=None):
    def factory(*args):
        def transport(method, url):
            if method != "GET": raise AssertionError("unexpected write")
            if "/v2/account" in url: return ACCOUNT if account is None else account
            if "/v2/positions" in url: return POSITIONS if positions is None else positions
            if "status=open" in url: return [] if orders is None else orders
            if "status=all" in url: return [] if history is None else history
            raise AssertionError(url)
        return transport
    return factory

class StopTests(unittest.TestCase):
    def test_missing_authorization_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight({}, transport_factory()("fake", "fake"))
    def test_other_account_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight(ENV, transport_factory(account={**ACCOUNT, "id": "intraday"})("fake", "fake"))
    def test_insufficient_available_shares_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight(ENV, transport_factory(positions=[{**POSITIONS[0], "qty_available": "100"}])("fake", "fake"))
    def test_existing_sell_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight(ENV, transport_factory(orders=[{"symbol": "GRAB", "side": "sell"}])("fake", "fake"))
    def test_previous_submission_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight(ENV, transport_factory(history=[{"client_order_id": CLIENT_ID}])("fake", "fake"))
    def test_stop_above_price_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            preflight(ENV, transport_factory(positions=[{**POSITIONS[0], "current_price": "2.60"}])("fake", "fake"))
    def test_exact_payload(self):
        submitted = []
        def sender(payload):
            submitted.append(payload)
            return {"client_order_id": CLIENT_ID, "symbol": "GRAB", "status": "accepted"}
        self.assertEqual(submit(ENV, transport_factory(), sender), "accepted")
        self.assertEqual(submitted, [{"symbol": "GRAB", "qty": "139", "side": "sell", "type": "stop",
                                     "stop_price": "2.65", "time_in_force": "gtc",
                                     "extended_hours": False, "client_order_id": CLIENT_ID}])

if __name__ == "__main__":
    unittest.main()
