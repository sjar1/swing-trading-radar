import unittest
from intraday_paper_order_history_reader import fetch,OrderHistoryBlocked,PAPER
O={"id":"o1","client_order_id":"intraday-1","symbol":"AAPL","status":"filled"}
def run(*,pages=None,**overrides):
    pages=[[]] if pages is None else pages
    calls=[]
    def get(path):
        calls.append(path)
        return pages[len(calls)-1]
    kw=dict(get=get,broker_base=PAPER,account_verified=True,
            after="2026-11-01T00:00:00Z",until="2026-11-08T00:00:00Z")
    kw.update(overrides)
    return calls,fetch(**kw)
class OrderHistoryReaderTests(unittest.TestCase):
    def test_empty_window_not_certified(self):
        _,r=run()
        self.assertTrue(r["window_pages_complete"])
        self.assertFalse(r["account_history_complete"])
    def test_single_order(self):
        _,r=run(pages=[[O]])
        self.assertEqual(r["window_order_count"],1)
        self.assertEqual(r["broker_writes"],0)
    def test_foreign_order_is_preserved(self):
        _,r=run(pages=[[{**O,"client_order_id":"swing-1"}]])
        self.assertEqual(r["orders"][0]["client_order_id"],"swing-1")
    def test_pagination(self):
        calls,r=run(pages=[[O],[{**O,"id":"o2","client_order_id":"intraday-2"}],[]],page_size=1)
        self.assertEqual(r["window_order_count"],2)
        self.assertIn("page_token=o1",calls[1])
        self.assertIn("page_token=o2",calls[2])
    def test_limit_fail_closed(self):
        with self.assertRaisesRegex(OrderHistoryBlocked,"pagination_limit_reached"):run(pages=[[O]],page_size=1,max_pages=1)
    def test_duplicate_id(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[[O,O]])
    def test_duplicate_client(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[[O,{**O,"id":"o2"}]])
    def test_missing_id(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[[{"client_order_id":"x"}]])
    def test_invalid_status(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[[{**O,"status":None}]])
    def test_live_base_blocked(self):
        with self.assertRaises(OrderHistoryBlocked):run(broker_base="https://api.alpaca.markets")
    def test_account_unverified(self):
        with self.assertRaises(OrderHistoryBlocked):run(account_verified=False)
    def test_window_invalid(self):
        with self.assertRaises(OrderHistoryBlocked):run(after="z",until="a")
    def test_page_size_invalid(self):
        with self.assertRaises(OrderHistoryBlocked):run(page_size=501)
    def test_max_pages_invalid(self):
        with self.assertRaises(OrderHistoryBlocked):run(max_pages=0)
    def test_broker_error(self):
        with self.assertRaisesRegex(OrderHistoryBlocked,"broker_order_read_failed"):run(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_invalid_page(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[{}])
    def test_oversized_page(self):
        with self.assertRaises(OrderHistoryBlocked):run(pages=[[O,O]],page_size=1)
    def test_no_network_write(self):
        calls,_=run()
        self.assertTrue(all(p.startswith("/v2/orders?") for p in calls))
if __name__=="__main__":unittest.main()
