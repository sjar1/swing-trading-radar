import unittest
from urllib.parse import urlsplit,parse_qs
from intraday_paper_activity_coverage import scan
def activity(i):
    return {"id":str(i),"order_id":"o","symbol":"F","side":"buy","qty":"1","price":"10","transaction_time":"2026-12-01T12:00:00Z"}
class CoverageTests(unittest.TestCase):
    def test_empty(self):
        r=scan(lambda url:[])
        self.assertTrue(r["bounded_pagination_terminated"])
        self.assertFalse(r["lifetime_history_complete"])
    def test_partial_page(self):
        r=scan(lambda url:[activity(1)])
        self.assertEqual(r["required_fields_present_count"],1)
    def test_two_pages(self):
        calls=[]
        def get(url):
            calls.append(url)
            return [activity(1),activity(2)] if len(calls)==1 else [activity(3)]
        r=scan(get,page_size=2)
        self.assertEqual(r["fill_activities_seen"],3)
        self.assertEqual(parse_qs(urlsplit(calls[1]).query)["page_token"],["2"])
    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            scan(lambda url:[activity(1),activity(1)])
    def test_replayed_page_rejected(self):
        with self.assertRaises(ValueError):
            scan(lambda url:[activity(1)],page_size=1,max_pages=2)
    def test_bounded_nonterminal_is_not_complete(self):
        counter=[0]
        def get(url):
            counter[0]+=1
            return [activity(counter[0])]
        r=scan(get,page_size=1,max_pages=2)
        self.assertTrue(r["page_limit_reached"])
        self.assertFalse(r["lifetime_history_complete"])
    def test_missing_id_rejected(self):
        with self.assertRaises(ValueError):scan(lambda url:[{"order_id":"o"}])
    def test_missing_fields_not_certified(self):
        r=scan(lambda url:[{"id":"1"}])
        self.assertEqual(r["required_fields_present_count"],0)
        self.assertFalse(r["activity_semantics_verified"])
if __name__=="__main__":unittest.main()
