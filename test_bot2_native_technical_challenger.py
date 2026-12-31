import unittest
from test_bot2_native_context_rolling50 import snap,bar,native,N,O,PUB,PRIOR,BENCHMARKS,S,M
from bot2_native_context_rolling50 import SOURCE
from bot2_native_technical_challenger import features,review,prior_support

D=O+30*M; SELECT=D-4*M; AUDIT=D+20*M
NAMES=N[:50]

def pattern():
    vals=[10.2,10,10.12,10.22,10.24]
    return [((v-.02,v,v-.13,v),130 if j==4 else 100) for j,v in enumerate(vals)]

def fixture():
    context=native(decision=D)
    for b in context:
        if b['label']==D-10*M:
            p=10.01 if b['symbol'] in BENCHMARKS else 10.24 if b['symbol'] in NAMES else 10.2
            b.update(o=p,h=p,l=p,c=p)
    history=[dict(bar(s,O+j*5*M,p[3]),o=p[0],h=p[1],l=p[2],c=p[3],v=v,
                  volume_unit='shares_per_5min') for s in NAMES for j,(p,v) in enumerate(pattern())]
    spy=[bar('SPY',D-(21-j)*M,10+.01*j/15,'iex',M) for j in range(16)]
    quote=[dict(source='iex',symbol=s,t=D-2*S,received_at=D-S,bp=10.23,ap=10.24,
                bs=100,**{'as':100}) for s in NAMES]
    return context,history,spy,quote

class NativeTechnicalTests(unittest.TestCase):
    def audit(self,inputs=None,s=None,verified=True):
        return review(s or snap(),PUB,PRIOR,D,SELECT,AUDIT,*(inputs or fixture()),prior_native_verified=verified)
    def test_confirmed_native_feature(self):
        f=features(pattern(),[100]*14,.01,'trend')
        self.assertEqual(f['status'],'technical_candidate')
        self.assertAlmostEqual(f['rvol'],1.3)
        self.assertIn('vwap_proxy',f)
    def test_first_breach_not_confirmation(self):
        p=pattern();p[-1]=((10.23,10.25,10.1,10.21),130)
        self.assertIn('confirmation',features(p,[100]*14,.01,'trend')['reasons'])
    def test_relative_volume_unchanged(self):
        p=pattern();p[-1]=(p[-1][0],124)
        self.assertIn('volume',features(p,[100]*14,.01,'trend')['reasons'])
    def test_missing_or_invalid_inputs(self):
        self.assertEqual(features(pattern(),[100]*13,.01,'trend')['status'],'prior_volume_missing')
        self.assertEqual(features(pattern()[:-1],[100]*14,.01,'trend')['status'],'native_history_missing')
    def test_full_synthetic_candidate_only(self):
        r=self.audit()
        self.assertEqual(r['candidate_only_count'],50)
        self.assertFalse(r['execution_admitted']);self.assertIsNone(r['later_outcomes'])
    def test_prior_flag_veto_and_missing_bin(self):
        r=self.audit(verified=False)
        self.assertEqual(r['status_counts'],{'prior_native_provenance_unverified':50})
        s=snap();s['volumes'][N[0]][0][4]=None
        r=self.audit(s=s)
        self.assertEqual(r['status_counts'].get('prior_volume_missing'),1)
    def test_missing_spy_minute_does_not_weaken_volatility(self):
        c,h,m,q=fixture()
        r=self.audit((c,h,m[:-1],q))
        self.assertEqual(r['status_counts'],{'market_unknown':50})
    def test_stale_or_wide_quote_blocks(self):
        c,h,m,q=fixture();q[0]['t']=D-6*S;q[1]['bp']=10.21
        r=self.audit((c,h,m,q))
        self.assertEqual(r['candidate_only_count'],48)
        self.assertEqual(r['status_counts']['quote_missing_or_stale'],1)
        self.assertEqual(r['status_counts']['spread_or_cost_screen'],1)
    def test_late_revisions_cannot_recover_history(self):
        c,h,m,q=fixture();h[0]['received_at']=D
        r=self.audit((c,h,m,q))
        self.assertEqual(r['status_counts']['native_history_missing'],1)
        self.assertEqual(r['candidate_only_count'],49)
    def test_revised_context_endpoint_veto(self):
        c,h,m,q=fixture();h[4].update(h=10.25,c=10.25)
        r=self.audit((c,h,m,q))
        self.assertEqual(r['status_counts']['native_endpoint_revision_conflict'],1)
    def test_missing_benchmark(self):
        c,h,m,q=fixture();c=[b for b in c if b['symbol']!='DIA']
        self.assertEqual(self.audit((c,h,m,q))['status_counts'],{'market_unknown':50})
    def test_no_delayed_sip_signal(self):
        c,h,m,q=fixture();m[0]['source']='sip'
        with self.assertRaises(ValueError):self.audit((c,h,m,q))
    def test_prior_support_uses_lagged_bins(self):
        s=snap();r=prior_support(s,PUB,PRIOR)
        self.assertEqual(r['decisions'],63)
        self.assertEqual(r['groups']['original26']['complete_prior14'],63*26)
        self.assertTrue(r['rolling_support_unknown'])
    def test_no_hindsight_missing_archives(self):
        c,h,m,q=fixture();r=self.audit((c,None,m,q))
        self.assertEqual(r['status_counts'],{'native_history_unavailable':50})

if __name__=='__main__':unittest.main()
