import unittest
from intraday_alpaca_paper_readonly_adapter import fetch_paper_snapshot,SnapshotBlocked
BASE="https://paper-api.alpaca.markets"
class AdapterTests(unittest.TestCase):
    def test_read_only_routes(self):
        urls=[]
        def get(url):
            urls.append(url)
            return [{"symbol":"F","qty":"2"}] if url.endswith("/positions") else [{"id":"fill1"}]
        result=fetch_paper_snapshot(get)
        self.assertEqual(len(urls),2)
        self.assertTrue(all(u.startswith(BASE+"/v2/") for u in urls))
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["account_lifetime_history_verified"])
    def test_reject_live_host(self):
        with self.assertRaises(SnapshotBlocked):
            fetch_paper_snapshot(lambda _:[],base_url="https://api.alpaca.markets")
    def test_reject_credentials_in_url(self):
        with self.assertRaises(SnapshotBlocked):
            fetch_paper_snapshot(lambda _:[],base_url="https://user:pass@paper-api.alpaca.markets")
    def test_reject_invalid_positions(self):
        with self.assertRaises(SnapshotBlocked):
            fetch_paper_snapshot(lambda _:{"unexpected":1})
    def test_reject_duplicate_activity(self):
        def get(url):
            return [] if url.endswith("/positions") else [{"id":"same"},{"id":"same"}]
        with self.assertRaises(SnapshotBlocked):fetch_paper_snapshot(get)
    def test_reject_invalid_activity(self):
        def get(url):
            return [] if url.endswith("/positions") else [{"id":None}]
        with self.assertRaises(SnapshotBlocked):fetch_paper_snapshot(get)
    def test_empty_history_remains_uncertified(self):
        r=fetch_paper_snapshot(lambda _:[])
        self.assertEqual(r["activities"],[])
        self.assertFalse(r["independent_reconciliation_verified"])
    def test_reject_invalid_page_limit(self):
        with self.assertRaises(SnapshotBlocked):fetch_paper_snapshot(lambda _:[],max_pages=0)
if __name__=="__main__":unittest.main()
