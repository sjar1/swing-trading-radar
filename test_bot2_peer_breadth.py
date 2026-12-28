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


class PeerRecovery(unittest.TestCase):
    def test_quote_interval_anchor_overlap_and_conflict(self):
        self.assertEqual(p.quote_hybrid(bar(10),None,None,(10.1,10.11)),(1,1))
        self.assertEqual(p.quote_hybrid(bar(10),None,None,(9.995,10.01)),(1,None))
        self.assertEqual(p.quote_hybrid(None,None,(10,10.01),(9.995,10.005)),(-1,None))
        self.assertEqual(p.quote_hybrid(bar(10),bar(9),None,None),(-1,-1))
        self.assertEqual(p.quote_hybrid({'c':10},None,(10,10.01),(11,11.01)),(None,None))
        with self.assertRaises(ValueError):p.quote_hybrid(None,None,(11,10),(12,12.01))
        self.assertIsNone(p.union_direction(1,-1));self.assertEqual(p.union_direction(1,None),1)

    def test_exact_500_recovery_false_pass_is_not_a_trade(self):
        f,minute,native=sample();decision=T+25*M
        left=p.directions(f,minute,native,T+24*M)
        # Missing original IEX names all have quote directions; intentionally
        # disagreeing delayed SIP establishes that coverage alone proves nothing.
        quotes={decision-15*M:{s:(10,10.01) for s in SYM},decision:{s:(11,11.01) for s in SYM}}
        right={decision.isoformat():{'minute':{s:1 if s in SYM[:200] else -1 for s in SYM}}}
        maps=p.recovery_maps(f,left,minute,native,quotes,[decision]);z=p.recovery_audit(f,maps,right)
        g=z['groups']['universe']['alternatives'];self.assertEqual(z['required_distinct_for_all_targets'],376)
        self.assertEqual(g['original_minute']['coverage']['target_gate_pass'],0)
        q=g['quote_band_hybrid'];self.assertEqual(q['distinct']['recovered_proxy'],300)
        self.assertEqual(q['distinct']['recovered_ref_disagree'],300);self.assertEqual(q['coverage']['target_gate_pass'],500)
        self.assertEqual(q['directional_risk']['60']['cells']['ref_fail_proxy_pass'],500)
        self.assertEqual(q['directional_risk']['60']['boundaries']['any_false_pass'],1)
        self.assertEqual(q['coverage']['full_market_distinct_deficit'],0)
        self.assertIsNone(q['joint_headroom']);self.assertNotIn(SYM[0],str(z))

    def test_exact_joint_peer_dia_headroom_keeps_all_other_gaps(self):
        f,minute,native=sample();target=SYM[0];t=T+25*M
        for s in [target,*p.c.PROXIES]:minute[s]={T+j*M:bar(10+j/100) for j in range(25)}
        minute['DIA'].pop(T+24*M)
        quotes={t-15*M:{s:(10,10.01) for s in [*SYM,'DIA']},t:{s:(11,11.01) for s in [*SYM,'DIA']}}
        left=p.directions(f,minute,native,T+24*M)
        right={t.isoformat():{'minute':{s:1 for s in SYM}}};dia_ref={T+9*M:bar(10),T+24*M:bar(11)}
        maps=p.recovery_maps(f,left,minute,native,quotes,[t]);z=p.recovery_audit(f,maps,right,minute,native,quotes,dia_ref,T+24*M)
        self.assertEqual(z['dia_joint_context']['band_reference_agree'],1)
        u=z['groups']['universe']['alternatives']['quote_band_hybrid'];h=u['joint_headroom']
        self.assertEqual(h['strict_original_complete'],0);self.assertEqual(h['additional_peer_only'],0)
        self.assertEqual(h['additional_peer_and_dia'],1);self.assertEqual(h['additional_total'],1)
        self.assertEqual(h['new_context_pass_60_ref_pass'],1)
        self.assertEqual(z['groups']['quality_cohort']['alternatives']['quote_band_hybrid']['joint_headroom']['additional_total'],1)
        # Removing the target's own price input cannot be repaired by a peer or DIA proxy.
        minute[target].pop(T+5*M)
        maps=p.recovery_maps(f,p.directions(f,minute,native,T+24*M),minute,native,quotes,[t]);z=p.recovery_audit(f,maps,right,minute,native,quotes,dia_ref,T+24*M)
        self.assertEqual(z['groups']['universe']['alternatives']['quote_band_hybrid']['joint_headroom']['additional_total'],0)

    def test_range_and_quote_disagreement_abstains(self):
        f,minute,native=sample();t=T+25*M;s=SYM[250]
        # Native direction points up, disjoint ranges; quote points down.
        native[s]={T+5*M:bar(10,o=10),T+20*M:bar(11,o=11)}
        left=p.directions(f,minute,native,T+24*M)
        maps=p.recovery_maps(f,left,minute,native,{t-15*M:{s:(11,11.01)},t:{s:(10,10.01)}},[t])[t.isoformat()]
        self.assertEqual(maps['hybrid_range'][s],1);self.assertEqual(maps['quote_band_hybrid'][s],-1)
        self.assertIsNone(maps['range_or_quote_band'][s]);self.assertIsNone(maps['range_and_quote_band'][s])


class TemporalCoverage(unittest.TestCase):
    def test_reasons_and_native_overlap(self):
        f,m,n=sample();t=T+25*M
        for s in SYM[:450]:
            n[s][T+5*M]=bar(10,10);n[s][T+20*M]=bar(11,11)
        # Native close direction known, but intervals overlap.
        for s in SYM[200:250]:
            n[s][T+5*M]=dict(bar(10),l=9,h=12)
            n[s][T+20*M]=dict(bar(11),l=9,h=12)
        # Current earlier anchor conflicts with its native envelope; no repair.
        s=SYM[250];m[s][T+9*M]=bar(99)
        # Invalid supplied anchor cannot be treated as an absent bar.
        m[SYM[251]][T+9*M]={'c':10}
        left=p.directions(f,m,n,T+24*M)
        right={t.isoformat():{'minute':{s:1 for s in SYM}}}
        z=p.temporal_detail(f,left,right,m,n)['groups']['universe'][0]
        self.assertEqual(z['range_reasons'],{'original_exact':200,'range_overlap':50,'native_conflict':1,'invalid_minute':1,'range_separated':198,'native_unavailable':50})
        self.assertEqual(z['native_close_observed_hybrid_unresolved'],52)
        self.assertEqual(z['anchor_pairs'],{'valid_valid':200,'absent_absent':298,'valid_absent':1,'invalid_absent':1})
        self.assertEqual(z['hybrid_reference'],{'agree':398,'unavailable':102})
        self.assertNotIn(SYM[0],str(z))
        with self.assertRaises(ValueError):p.temporal_detail(f,left,{},m,n)


class EndpointComplement(unittest.TestCase):
    def test_cross_anchor_not_intersection_or_wide_quote(self):
        self.assertEqual(p.endpoint_hull(None,bar(10,10),(10.1,10.11)),((9.95,10.11),'hull'))
        self.assertEqual(p.endpoint_hull(None,None,(11,11.01)),((11,11.01),'quote_only'))
        self.assertEqual(p.endpoint_hull({'c':1},None,(11,11.01)),(None,'invalid_minute'))
        self.assertEqual(p.endpoint_hull(bar(20,20),bar(10,10),(11,11.01)),(None,'native_conflict'))
        with self.assertRaises(ValueError):p.endpoint_hull(None,None,(10,11))

    def test_complement_recovers_only_cross_anchor_and_audits_reference(self):
        f,m,n=sample();t=T+25*M
        syms=SYM[460:466]
        a,b,overlap,invalid,conflict,uncertain=syms
        # a and b have complementary native and quote evidence, neither
        # original, whole native pair, nor whole strict quote pair available.
        n[a]={T+5*M:bar(10,10)};n[b]={T+20*M:bar(10,10)}
        n[overlap]={T+5*M:bar(11,11)}
        n[invalid]={T+5*M:bar(10,10)};m[invalid][T+24*M]={'c':11}
        n[conflict]={T+5*M:bar(10,10)};m[conflict][T+9*M]=bar(99,99)
        n[uncertain]={T+20*M:bar(11,11)}
        quotes={t-15*M:{b:(11,11.01),uncertain:(10,10.01)},t:{a:(11,11.01),overlap:(11,11.01),invalid:(11,11.01),conflict:(12,12.01)}}
        left=p.directions(f,m,n,T+24*M)
        right={t.isoformat():{'minute':{s:(-1 if s==a else None if s==uncertain else 1) for s in SYM}}}
        control=p.recovery_maps(f,left,m,n,quotes,[t])
        z=p.endpoint_complement(f,control,right,m,n,quotes,{},T+24*M)
        row=z['incremental']['universe'][0]
        self.assertEqual(row['additional'],3)
        self.assertEqual(row['source'],{'first_quote_only':2,'last_quote_only':1})
        self.assertEqual(row['reference'],{'disagree':2,'unknown':1})
        self.assertEqual(z['evaluation']['groups']['universe']['alternatives']['endpoint_complement']['distinct']['observed'],
                         z['evaluation']['groups']['universe']['alternatives']['range_or_quote_band']['distinct']['observed']+3)
        self.assertNotIn(SYM[0],str(z))
        # Tampered baseline must fail rather than silently change its support.
        control[t.isoformat()]['range_or_quote_band'][a]=1
        with self.assertRaises(ValueError):p.endpoint_complement(f,control,right,m,n,quotes,{},T+24*M)
