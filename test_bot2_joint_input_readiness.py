import copy,unittest
import test_bot2_joint_context_pilot as fixtures
D,A,M,S,PUB,PRIOR,O,N=(getattr(fixtures,k) for k in ("D","A","M","S","PUB","PRIOR","O","N"))
from bot2_joint_input_readiness import review


def rows(s,indices=range(30),source='iex',delay=.5):
    out=[]
    for j in indices:
        p=O+j*M;end=p+M
        out.append(dict(source=source,symbol=s,label=p,revision_at=end,received_at=end+delay*S,
                        o=10,h=10.1,l=9.9,c=10,v=100,volume_unit='shares_per_minute'))
    return out

class JointReadiness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.JointContext.setUpClass();cls.fix=fixtures.JointContext();cls.s=copy.deepcopy(cls.fix.snap)
        cls.s['window']['entry_start']=D.isoformat();cls.stock=cls.fix.p['original_cohort'][0]
    def run_review(self,recs=None,mm=None,ix=None,sip=None):
        return review(self.s,PUB,PRIOR,D,A,self.fix.receipts('mm') if mm is None else mm,
            self.fix.receipts('iex') if ix is None else ix,recs,sip=sip)
    def lane(self,r,name='closed_minute_watermark',src='iex/open'):
        return r['lanes'][name]['groups'][src]
    def test_missing_target_receipts_not_a_success(self):
        r=self.run_review();self.assertEqual(r['full_market_paired'],500)
        self.assertEqual(r['status'],'target_receipts_unavailable');self.assertIsNone(r['lanes'])
    def test_exact_intersection_and_watermark(self):
        r=self.run_review(rows(self.stock));self.assertEqual(self.lane(r,'exact_0s')['stages']['shape'],0)
        v=self.lane(r);self.assertEqual(v['stages']['joint_peer_coverage'],1)
        self.assertEqual(v['conditional_breadth']['65']['pass_count'],1)
        self.assertEqual(v['conditional_breadth']['65']['reference_unknown'],1)
        self.assertFalse(r['execution_admitted']);self.assertFalse(r['prior_RVOL_verified'])
    def test_different_stocks_do_not_merge(self):
        r=self.run_review(rows(self.stock),ix=self.fix.receipts('iex',missing=(self.stock,)))
        v=self.lane(r);self.assertEqual(v['stages']['shape'],1);self.assertEqual(v['stages']['joint_peer_coverage'],0)
        self.assertEqual(v['first_block']['target_context_quote'],1)
    def test_cohort_not_market(self):
        missing=tuple(s for s in N if s not in self.fix.p['original_cohort'])
        r=self.run_review(rows(self.stock),mm=self.fix.receipts('mm',missing=missing),ix=self.fix.receipts('iex',missing=missing))
        self.assertEqual(r['full_market_paired'],26);self.assertEqual(self.lane(r)['first_block']['peer_coverage'],1)
    def test_375_including_target_is_one_peer_short(self):
        others=[s for s in N if s!=self.stock];missing=tuple(others[374:])
        r=self.run_review(rows(self.stock),mm=self.fix.receipts("mm",missing=missing),ix=self.fix.receipts("iex",missing=missing))
        self.assertEqual(r["full_market_paired"],375);self.assertEqual(self.lane(r)["first_block"]["peer_coverage"],1)
    def test_benchmark_missing(self):
        r=self.run_review(rows(self.stock),mm=self.fix.receipts('mm',missing=('DIA',)),ix=self.fix.receipts('iex',missing=('DIA',)))
        self.assertEqual(r['benchmark_context_directions'],3);self.assertEqual(self.lane(r)['first_block']['benchmark_context'],1)
    def test_provider_conflict_veto(self):
        r=self.run_review(rows(self.stock),mm=self.fix.receipts('mm',sign=-1))
        self.assertEqual(r['market_pair_partition']['conflict'],500);self.assertEqual(self.lane(r)['first_block']['own_direction'],1)
    def test_partial_feeds_cannot_make_technical_lane(self):
        recs=rows(self.stock,range(15))+rows(self.stock,range(15,30),'moomoo_cur_kline')
        r=self.run_review(recs)
        for src in ('iex/open','moomoo_cur_kline/open','moomoo_cur_kline/close'):
            self.assertEqual(self.lane(r,src=src)['stages']['shape'],0)
    def test_later_sip_only_labels_outcome(self):
        a=self.run_review(rows(self.stock),sip=self.fix.receipts('sip',sign=-1));b=self.run_review(rows(self.stock),sip=self.fix.receipts('sip'))
        x,y=self.lane(a),self.lane(b);self.assertEqual(x['stages'],y['stages']);self.assertEqual(x['conditional_breadth']['50']['reference_disagree'],1);self.assertEqual(y['conditional_breadth']['50']['reference_confirmed'],1)
    def test_foreign_target_and_delayed_feed_rejected(self):
        for r in (rows(N[-1]),rows(self.stock,source='sip')):
            with self.assertRaises(ValueError):self.run_review(r)
    def test_late_volume_revision_not_usable(self):
        r=rows(self.stock);r[15]['received_at']=D+S
        self.assertEqual(self.lane(self.run_review(r))['stages']['shape'],0)
