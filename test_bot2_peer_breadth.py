import unittest
from test_bot2_expansion import T,M,SYM,bar,frozen
import bot2_peer_breadth as p
import bot2_data_cohort as cohort


def sample():
    f=frozen();f['prior'].sort()
    names=SYM+list(p.c.PROXIES)
    minute={s:{} for s in names};native={s:{} for s in names}
    for s in SYM[:200]:
        minute[s]={T+9*M:bar(10),T+24*M:bar(11)}
    for s in SYM[:450]:
        native[s]={T+5*M:bar(10),T+20*M:bar(11)}
    return f,minute,native


class Breadth(unittest.TestCase):
    def test_exact_bounds_and_threshold_equality(self):
        self.assertEqual(p.classify(100,50,30,60),'unknown')
        self.assertEqual(p.classify(100,75,60,60),'pass')
        self.assertEqual(p.classify(100,75,34,60),'fail')
        self.assertEqual(p.classify(100,75,35,60),'unknown')
        self.assertEqual(p.classify(100,0,0,50),'unknown')
        with self.assertRaises(ValueError):p.classify(100,101,0,50)

    def test_target_excluded(self):
        names={'A','B','C'};signs={'A':1,'B':0,'C':None}
        self.assertEqual(p.counts(names,signs,'A',p.totals(names,signs)),(2,1,0))
        self.assertEqual(p.counts(names,signs,'D',p.totals(names,signs)),(3,2,1))

    def test_sparse_minute_vs_native(self):
        f,m,n=sample();rows=p.directions(f,m,n,T+24*M)
        a=p.aggregate(f,rows)
        u=a['groups']['universe']
        self.assertEqual(a['entry_boundaries'],1)
        self.assertEqual(u['slots'],500)
        self.assertEqual(u['strict_peer_gate_pass'],0)
        self.assertEqual(u['native_gate_only'],500)
        self.assertEqual(u['thresholds']['60']['minute_unknown'],500)
        self.assertEqual(u['thresholds']['60']['native_pass'],500)
        self.assertNotIn(SYM[0],str(a))
        self.assertEqual(a['groups']['quality_cohort']['slots'],26)

    def test_cross_feed_observed_selection_bias(self):
        f,m,n=sample();left=p.directions(f,m,n,T+24*M)
        # Remaining names decline on SIP, making its full breadth below 50%.
        for s in SYM[200:]:m[s]={T+9*M:bar(10),T+24*M:bar(9)}
        right=p.directions(f,m,n,T+24*M)
        u=p.matched(f,left,right)['groups']['universe']
        self.assertEqual(u['direction_pairs'],{'agree':200,'iex_missing':300})
        self.assertEqual(u['native_direction_pairs'],{'agree':200,'disagree':250,'iex_missing':50})
        t=u['thresholds']['50']
        self.assertEqual(t['sip_fail'],500)
        self.assertEqual(t['iex_minute_observed_failed_gate_disagree'],500)
        self.assertEqual(t['iex_minute_bounds_unknown'],500)
        self.assertEqual(t['iex_cohort_bounds_disagree'],500)
        self.assertEqual(t['iex_native_bounds_disagree'],500)
        self.assertEqual(t['iex_native_observed_failed_gate_disagree'],500)

    def test_directional_risk_and_boundary_denominators(self):
        f,_,_=sample()
        up={s:1 for s in SYM};down={s:-1 for s in SYM}
        missing={s:None for s in SYM}
        stamps=[(T+(25+5*j)*M).isoformat() for j in range(3)]
        left={t:dict(minute=missing,native=v) for t,v in zip(stamps,(up,up,down))}
        right={t:dict(minute=v,native=v) for t,v in zip(stamps,(down,missing,up))}
        sole={t:{SYM[0]} for t in stamps}
        result=p.matched(f,left,right,sole)['groups']['universe']
        risk=result['directional_risk']['60']['iex_native_bounds']
        self.assertEqual(sum(risk['cells'].values()),1500)
        self.assertEqual(risk['cells']['ref_fail_proxy_pass'],500)
        self.assertEqual(risk['cells']['ref_unknown_proxy_pass'],500)
        self.assertEqual(risk['cells']['ref_pass_proxy_fail'],500)
        self.assertEqual(risk['boundaries'],dict(any_proxy_pass=2,any_false_pass=1,
            any_false_fail=1,any_unresolved_pass=1,any_confirmed_pass=0,with_targets=3))
        h=result['sole_peer_headroom']['60']
        self.assertEqual(h['native_coverage_gate_pass'],3)
        self.assertEqual(h['native_gate_pass_ref_fail'],1)
        self.assertEqual(h['native_gate_pass_ref_unknown'],1)
        self.assertEqual(h['boundaries']['with_targets'],3)
        with self.assertRaises(ValueError):p.matched(f,left,right,{})
        with self.assertRaises(ValueError):p.matched(f,left,right,{**sole,stamps[0]:{'FOREIGN'}})
        with self.assertRaises(ValueError):p.matched(f,right,right,sole)

    def test_sole_peer_sidecar_matches_prequote_counts(self):
        f,m,n=sample()
        target=SYM[0]
        for s in [target,*p.c.PROXIES]:
            m[s]={T+j*M:bar(10+j/100) for j in range(25)}
        sidecar={}
        a=p.c.entry_window_audit(f,m,n,'iex',T+24*M,sidecar)
        self.assertEqual(sidecar,{(T+25*M).isoformat():{target}})
        self.assertEqual(a['groups']['universe']['sole_missing_input_slots']['peer_coverage'],1)
        self.assertNotIn(target,str(a))
        directions=p.directions(f,m,n,T+24*M)
        h=p.matched(f,directions,directions,sidecar)['groups']['universe']['sole_peer_headroom']['60']
        self.assertEqual(h['native_gate_pass_ref_unknown'],1)

    def test_mismatched_cutoff_and_foreign_rows(self):
        f,m,n=sample()
        m[SYM[0]][T+25*M]=bar()
        with self.assertRaises(ValueError):p.directions(f,m,n,T+24*M)
        with self.assertRaises(ValueError):p.matched(f,{}, {'later':{}})
