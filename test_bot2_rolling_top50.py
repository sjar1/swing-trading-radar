from datetime import timedelta
import unittest
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
from test_bot2_moomoo_regular_quote_pool import item,payload
from test_bot2_joint_input_readiness import rows
from bot2_moomoo_breadth_context_shadow import _batches
from bot2_joint_context_pilot import _iex_batches
from bot2_rolling_top50 import RollingTop50

M=timedelta(minutes=1);S=timedelta(seconds=1)
D=O+25*M

def engine():
    s=snapshot();s['window']['entry_start']=(O+15*M).isoformat()
    return RollingTop50(s,PUB,PRIOR)

def receipts(p,t,base=10,*,overrides=None,mm_overrides=None,miss_ix=(),miss_mm=(),stale=()):
    overrides=overrides or {};mm_overrides=mm_overrides or {};m={};ix={}
    for j,b in enumerate(_batches(p)):
        at=t-(3-2*j)*S
        m[j]=dict(names=b,requested_at=at-S,received_at=at,
            payload=payload([item(s,at-(8 if s in stale else 1)*S,last_price=mm_overrides.get(s,overrides.get(s,base))) for s in b if s not in miss_mm]))
    for j,b in enumerate(_iex_batches(p)):
        at=t-((4 if j<3 else 2) if j<5 else 1)*S
        prices={s:overrides.get(s,base) for s in b}
        ix[j]=dict(names=b,requested_at=at-S,received_at=at,feed='iex',
            payload={'quotes':{s:dict(t=at-(7 if s in stale else .25)*S,bp=prices[s],ap=prices[s]+.01,bs=100,**{'as':100})
                               for s in b if s not in miss_ix}})
    return m,ix

class RollingTests(unittest.TestCase):
    def add(self,e,t,base=10,**kwargs):
        e.record(t,*receipts(e.p,t,base,**kwargs))
    def first(self,e,**kwargs):
        self.add(e,D-15*M)
        self.add(e,D,10.2,**kwargs)
        return e.refresh(D)
    def test_warmup_and_rank_full_500(self):
        e=engine();self.assertEqual(e.current(O)['status'],'prior_only_warmup')
        a=self.first(e,overrides={N[-1]:10.8})
        self.assertEqual(a['full_universe'],500);self.assertEqual(a['rankable_count'],500)
        self.assertEqual(a['selected_count'],50);self.assertEqual(a['selected'][0],N[-1])
        self.assertEqual(a['full_market_paired'],500);self.assertEqual(a['peer_gate_pass_selected'],50)
        self.assertEqual(a['overlap_fixed50'],49);self.assertFalse(a['execution_admitted'])
    def test_budget_proposal_only(self):
        b=engine().budget();self.assertEqual(b['nominal_minute_and_book_units'],108)
        self.assertLessEqual(b['max_iex_context_gets'],402);self.assertFalse(b['subscription_authorized']);self.assertEqual(b['network_calls'],0)
    def test_actual_replacement_every_five_minutes_and_anchor_reuse(self):
        e=engine();self.add(e,D-15*M);self.add(e,D-10*M)
        self.add(e,D,10.2,overrides={N[-1]:10.8})
        a=e.refresh(D);self.add(e,D+5*M,10.2,overrides={N[-2]:10.9,N[-1]:10.03})
        b=e.refresh(D+5*M)
        self.assertEqual(a['selected'][0],N[-1]);self.assertEqual(b['selected'][0],N[-2])
        self.assertIn(N[-2],b['added']);self.assertIn(N[-1],b['removed'])
        self.assertEqual(b['full_universe'],500);self.assertEqual(b['selected_count'],50)
        self.assertNotEqual(a['selected_sha256'],b['selected_sha256'])
    def test_missing_and_stale_not_filled_to_force_50(self):
        e=engine();a=self.first(e,miss_ix=N[40:],miss_mm=N[40:],stale=N[:10])
        self.assertEqual(a['selected_count'],30);self.assertEqual(a['shortfall'],20)
        self.assertEqual(a['full_market_paired'],30);self.assertEqual(a['peer_gate_pass_selected'],0)
    def test_same_provider_reserve_and_conflict(self):
        e=engine();a=self.first(e,miss_ix=N[40:],mm_overrides={N[0]:9.8})
        self.assertNotIn(N[0],a['selected']);self.assertEqual(a['rankable_by_reason']['provider_conflict'],1)
        self.assertEqual(a['selected_source_counts'],{'iex_rankable':39,'moomoo_context_rankable':11})
        self.assertEqual(a['selected_count'],50);self.assertFalse(a['execution_admitted'])
    def test_no_cross_provider_endpoints(self):
        e=engine();self.add(e,D-15*M,miss_mm=N)
        self.add(e,D,10.2,miss_ix=N);a=e.refresh(D)
        self.assertEqual(a['selected_count'],0);self.assertEqual(a['full_market_paired'],0)
    def test_spy_conflict_blocks_ranking_not_fabricate(self):
        e=engine();a=self.first(e,mm_overrides={'SPY':9.8})
        self.assertEqual(a['selected_count'],0);self.assertEqual(a['rankable_by_reason']['benchmark_conflict'],500)
    def test_prior_ineligible_cannot_enter_with_best_price(self):
        s=snapshot();s['window']['entry_start']=(O+15*M).isoformat()
        for j in range(3):s['volumes'][N[-1]][j][0]=None
        e=RollingTop50(s,PUB,PRIOR);a=self.first(e,overrides={N[-1]:10.9})
        self.assertNotIn(N[-1],a['selected']);self.assertEqual(a['rankable_by_reason']['prior_ineligible'],1)
        self.assertEqual(a['full_market_paired'],500)
    def test_missing_refresh_expiry_and_no_backdating(self):
        e=engine();a=self.first(e);self.assertEqual(e.current(D+4*M)['selected_count'],50)
        self.assertEqual(e.current(D+5*M)['selected_count'],0)
        for fn in (lambda:e.refresh(D),lambda:e.record(D-15*M),lambda:e.current(D-M)):
            with self.assertRaises(ValueError):fn()
        b=e.refresh(D+10*M);self.assertEqual(b['selected_count'],0);self.assertEqual(b['skipped_refreshes'],1)
    def test_late_and_duplicate_receipt_no_retry(self):
        e=engine();self.add(e,D-15*M)
        m,i=receipts(e.p,D,10.2,miss_ix=e.roster[396:])
        m[1]['received_at']=D+S;i[5]['received_at']=D+S
        e.record(D,m,i);a=e.refresh(D)
        self.assertLess(a['full_market_paired'],500)
        with self.assertRaises(ValueError):e.record(D,m,i)
    def test_promoted_history_must_be_verified_asof(self):
        e=engine();a=self.first(e,overrides={N[-1]:10.8})
        self.assertEqual(e.target_history(D,None)['status'],'target_receipts_unavailable')
        r=rows(N[-1],range(24));r[15]['received_at']=D+S
        b=e.target_history(D,r)
        self.assertEqual(b['groups']['iex/open']['promoted_shape_count'],0)
        r=rows(N[-1],range(24));b=e.target_history(D,r)
        self.assertEqual(b['groups']['iex/open']['promoted_shape_count'],1)
        self.assertFalse(b['execution_admitted']);self.assertFalse(b['prior_RVOL_verified'])
    def test_future_anchor_cannot_refresh_past(self):
        e=engine();self.add(e,D-15*M);self.add(e,D+5*M,10.2)
        with self.assertRaises(ValueError):e.refresh(D)

if __name__=='__main__':unittest.main()
