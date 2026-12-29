import unittest
from datetime import timedelta
from bot2_moomoo_cur_kline_asof import current_observations,audit,SOURCE
from test_bot2_moomoo_rest_benchmark_pilot import row,payload,OPEN,CLOSE,M

class CurrentAdapterTests(unittest.TestCase):
    def test_newest_and_duplicate_gap_are_invalid(self):
        r=[row('DIA',OPEN),row('DIA',OPEN+M),row('DIA',OPEN+M),row('DIA',OPEN+3*M)]
        x=current_observations(payload(r),'DIA',OPEN,CLOSE,OPEN+4*M,OPEN+4*M)
        self.assertEqual(len(x),4);self.assertEqual(x[0]['v'],100)
        self.assertTrue(all(y['o'] is None for y in x[1:]))
        self.assertTrue(all(y['source']==SOURCE for y in x))
    def test_later_response_not_visible_at_decision(self):
        d=OPEN+5*M;a=d+20*M
        x=current_observations(payload([row('DIA',OPEN+i*M) for i in range(6)]),'DIA',OPEN,CLOSE,d+M,d+2*M)
        r=audit(x,[],['DIA'],OPEN,CLOSE,d,a)['modes']['close']['DIA']
        self.assertEqual(r['asof_support']['minute_price_count'],0)
        self.assertEqual(r['later_support']['minute_price_count'],4)
        self.assertEqual(r['paired_asof'],{'both_missing':5})
    def test_cross_source_conflict_preserved(self):
        d=OPEN+5*M;a=d+20*M
        x=current_observations(payload([row('DIA',OPEN+i*M) for i in range(4)]),'DIA',OPEN,CLOSE,d-M,d-M+timedelta(seconds=1))
        ref=[dict(x[0],source='iex',o=20,h=21,l=19,c=20)]
        r=audit(x,ref,['DIA'],OPEN,CLOSE,d,a)['modes']['open']['DIA']
        self.assertEqual(r['paired_asof']['conflict'],1)
        self.assertEqual(r['paired_asof']['moomoo_only'],2)
    def test_later_invalid_gap_cannot_resurrect_earlier_bar(self):
        d=OPEN+5*M;a=d+20*M
        p=payload([row('DIA',OPEN+i*M) for i in range(4)])
        x=current_observations(p,'DIA',OPEN,CLOSE,OPEN+3*M,OPEN+3*M)
        q=payload([row('DIA',OPEN),row('DIA',OPEN+2*M),row('DIA',OPEN+3*M)])
        x+=current_observations(q,'DIA',OPEN,CLOSE,OPEN+4*M,OPEN+4*M)
        r=audit(x,[],['DIA'],OPEN,CLOSE,d,a)['modes']['open']['DIA']
        self.assertEqual(r['asof_support']['minute_price_count'],2)
    def test_scope_and_volume(self):
        a=OPEN+4*M
        with self.assertRaises(ValueError):current_observations(payload([row('QQQ',OPEN)]),'DIA',OPEN,CLOSE,a,a)
        with self.assertRaises(ValueError):current_observations(payload([]),'DIA',OPEN,CLOSE,a,a)
        x=current_observations(payload([row('DIA',OPEN,volume=0),row('DIA',OPEN+M)]),'DIA',OPEN,CLOSE,a,a)
        self.assertIsNone(x[0]['o'])
        with self.assertRaises(ValueError):audit([dict(x[0],source='moomoo_kline')],[],['DIA'],OPEN,CLOSE,a,a+M)
if __name__=='__main__':unittest.main()
