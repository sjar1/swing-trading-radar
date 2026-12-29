import unittest
from bot2_moomoo_bar_stability import review,QUERY
from bot2_moomoo_bounded_review import BoundedReview
from test_bot2_moomoo_stream_review import kline,S,O,C,M,SEC,ms
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,D,receipt
from bot2_ranked_data_challenger import freeze,batches,select_snapshot_pool,stream_plan
from bot2_moomoo_readonly import NY

class StabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=freeze(snapshot(),PUB,PRIOR);a,_=batches(p)
        cls.p=stream_plan(p,select_snapshot_pool(p,[receipt(a)],D),300)
    def make(self):
        r=BoundedReview(self.p,O,C,S)
        for j in range(5):
            t=S+j*M
            f=kline('DIA',t,t+30*SEC)
            self.assertTrue(r.ingest(f['received_at'],f['frame'],100))
        r.finish(r.tail,transport_continuity_attested=True)
        return r
    def references(self,base,change=None,sym='DIA'):
        rows=[]
        for j in range(7):
            label=S+j*M
            rows.append(dict(code='US.'+sym,time_key=ms(label),date=int(S.astimezone(NY).strftime('%Y%m%d')),
                open_price=10,high_price=11,low_price=9,close_price=10.25 if j!=change else 10.5,volume=100))
        return [dict(symbol=sym,query=dict(QUERY),requested_at=base.isoformat(),received_at=(base+SEC).isoformat(),
                     payload=dict(ret_code=0,data=dict(kline_list=rows)))]
    def test_last_formation_update_can_match_without_post_close(self):
        r=self.make();a=self.references(r.end+2*M);b=self.references(r.end+4*M)
        x=review(r,a,b,receipts_attested=True)['pairs']['open_label__open_label']['benchmarks']['DIA']
        self.assertEqual(x['at_close_stable_match'],5)
        self.assertEqual(x['post_close_missing'],5)
        self.assertEqual(x['reference_stable'],5)
    def test_reference_revision_missing_and_no_finality(self):
        r=self.make();a=self.references(r.end+2*M);b=self.references(r.end+4*M,change=2)
        x=review(r,a,b,receipts_attested=True)
        d=x['pairs']['open_label__open_label']['benchmarks']['DIA']
        self.assertEqual(d['reference_changed'],1);self.assertEqual(d['at_close_stable_match'],4)
        self.assertEqual(x['pairs']['open_label__open_label']['total']['reference_missing'],15)
        self.assertFalse(x['final_bar_semantics_verified'])
        self.assertFalse(x['admitted_for_execution'])
    def test_no_lookahead_or_wrong_reference(self):
        r=self.make();a=self.references(r.end+2*M)
        self.assertEqual(review(r,a,a)['status'],'unavailable')
        with self.assertRaises(ValueError):review(r,a,a,receipts_attested=True)
        b=self.references(r.end+4*M);b[0]['query']['autype']=1
        with self.assertRaises(ValueError):review(r,a,b,receipts_attested=True)
    def test_latest_rest_row_not_assumed_final(self):
        r=self.make();a=self.references(r.end+2*M);b=self.references(r.end+4*M)
        a[0]['payload']['data']['kline_list']=a[0]['payload']['data']['kline_list'][:5]
        d=review(r,a,b,receipts_attested=True)['pairs']['open_label__open_label']['benchmarks']['DIA']
        self.assertEqual(d['reference_missing'],1)
        self.assertEqual(d['at_close_stable_match'],4)

if __name__=='__main__':unittest.main()
