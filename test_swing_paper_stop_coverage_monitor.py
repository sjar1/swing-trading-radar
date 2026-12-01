import unittest
from swing_paper_stop_coverage_monitor import inspect
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked
ENV={"INTRADAY_PAPER_ORDERS":"0","SWING_STOP_MONITOR":"YES","ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"intraday",
     "APCA_API_KEY_ID":"fake","APCA_API_SECRET_KEY":"fake"}
POSITIONS=[{"symbol":"F","qty":"14"},{"symbol":"GRAB","qty":"139"}]
ORDERS=[{"id":"ford","symbol":"F","side":"sell","type":"stop","status":"new","qty":"14","filled_qty":"0"},
        {"id":"grab","symbol":"GRAB","side":"sell","type":"stop","status":"new","qty":"139","filled_qty":"0"}]
def factory(orders=ORDERS,positions=POSITIONS):
    def create(*args):
        def get(method,url):
            assert method=="GET"
            if "/v2/account" in url:return {"id":"swing"}
            if "/v2/positions" in url:return positions
            if "/v2/orders" in url:return orders
            raise AssertionError(url)
        return get
    return create
class MonitorTests(unittest.TestCase):
    def test_full_coverage(self):
        self.assertEqual([x["coverage"] for x in inspect(ENV,factory())],["VISIBLE_FULL","VISIBLE_FULL"])
    def test_missing_stop(self):
        self.assertEqual(inspect(ENV,factory(orders=ORDERS[:1]))[1]["coverage"],"MISSING_OR_PARTIAL")
    def test_partial_stop(self):
        partial=[ORDERS[0],{**ORDERS[1],"qty":"100"}]
        self.assertEqual(inspect(ENV,factory(orders=partial))[1]["coverage"],"MISSING_OR_PARTIAL")
    def test_canceled_stop(self):
        canceled=[ORDERS[0],{**ORDERS[1],"status":"canceled"}]
        self.assertEqual(inspect(ENV,factory(orders=canceled))[1]["coverage"],"MISSING_OR_PARTIAL")
    def test_overlapping_stops(self):
        extra=[*ORDERS,{**ORDERS[1],"id":"extra"}]
        self.assertEqual(inspect(ENV,factory(orders=extra))[1]["coverage"],"OVERLAPPING_STOP_ORDERS")
    def test_requires_opt_in(self):
        with self.assertRaises(PaperReadOnlyBlocked):inspect({},factory())
if __name__=="__main__":unittest.main()
