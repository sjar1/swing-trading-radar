import unittest
from urllib.parse import parse_qs,urlsplit
from intraday_paper_activity_reader import fetch_paper_fills,ActivityHistoryBlocked

def fill(id="f1",**changes):
    d=dict(id=id,order_id="o1",symbol="AAPL",side="sell",qty="1")
    d.update(changes)
    return d

def args(get=None,**changes):
    d=dict(get=get or (lambda path:[fill()]),broker_base="https://paper-api.alpaca.markets",
      account_verified=True,after="2026-11-30T00:00:00Z",
      until="2026-11-30T23:59:59Z",owned_order_clients={"o1":"intraday-exit1"})
    d.update(changes)
    return d

class ActivityReaderTests(unittest.TestCase):
    def test_single_page(self):
        r=fetch_paper_fills(**args())
        self.assertEqual(r["fill_events"][0]["client_order_id"],"intraday-exit1")
        self.assertFalse(r["account_history_complete"])
        self.assertEqual(r["broker_writes"],0)
    def test_paginated(self):
        paths=[]
        def get(path):
            paths.append(path)
            return [fill("f1")] if len(paths)==1 else [fill("f2",qty="0.5")]
        r=fetch_paper_fills(**args(get=get,page_size=1))
        self.assertEqual(len(r["fill_events"]),2)
        self.assertEqual(parse_qs(urlsplit(paths[1]).query)["page_token"],["f1"])
    def test_foreign_fill_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(get=lambda path:[fill(order_id="foreign")]))
    def test_duplicate_page_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(get=lambda path:[fill()],page_size=1))
    def test_full_page_limit_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(page_size=1,max_pages=1))
    def test_live_endpoint_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(broker_base="https://api.alpaca.markets"))
    def test_unverified_account_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(account_verified=False))
    def test_bad_quantity_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(get=lambda path:[fill(qty="NaN")]))
    def test_missing_id_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(get=lambda path:[fill(id=None)]))
    def test_bad_window_blocks(self):
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(after="2026-12-01",until="2026-11-30"))
    def test_read_error_blocks(self):
        def broken(path):raise TimeoutError()
        with self.assertRaises(ActivityHistoryBlocked):
            fetch_paper_fills(**args(get=broken))
    def test_empty_page(self):
        r=fetch_paper_fills(**args(get=lambda path:[]))
        self.assertEqual(r["fill_events"],[])
if __name__=="__main__":unittest.main()
