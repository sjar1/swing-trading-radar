import copy
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
from urllib.parse import parse_qs,urlsplit
import bot2_data_capture as capture
import bot2_gap_retry as retry
from bot2_peer_market_review import review,eval_audit,compare_receipts,temporal_compare,validate_endpoint_recovery,RANGE,QUOTES
from bot2_peer_temporal_review import period_review
from bot2_peer_endpoint_review import opportunity,fixed_plan,empirical_score,screen_first_five
import bot2_peer_breadth as p
from test_bot2_peer_breadth import sample
from test_bot2_expansion import T,M,SYM,bar,frozen


class PeerMarketReview(unittest.TestCase):
    def test_original_range_and_joint_partitions(self):
        f,minute,native=sample();t=T+25*M
        left=p.directions(f,minute,native,T+24*M)
        right={t.isoformat():{'minute':{s:1 for s in SYM}}}
        quotes={t-15*M:{s:(10,10.01) for s in SYM},t:{s:(11,11.01) for s in SYM}}
        r=p.recovery_audit(f,p.recovery_maps(f,left,minute,native),right)
        a=eval_audit(r,[t.isoformat()],RANGE,500,26,375,False)
        self.assertEqual(a['universe']['original_minute']['distinct']['observed'],200)
        q=p.recovery_audit(f,p.recovery_maps(f,left,minute,native,quotes,[t]),right,minute,native,quotes,{},T+24*M)
        z=eval_audit(q,[t.isoformat()],QUOTES,500,26,375,True)
        self.assertEqual(z['universe']['quote_band_hybrid']['coverage']['target_gate_pass'],500)
        self.assertEqual(q['quote_pair_support']['universe']['original_missing']['both_fresh'],300)
        for field in ('gate','coverage','risk','headroom','cohort','pair'):
            bad=copy.deepcopy(q);v=bad['groups']['universe']['alternatives']['quote_band_hybrid']
            if field=='gate':v['boundary_rows'][0]['target_gate_pass']=499
            elif field=='coverage':v['coverage']['full_market_distinct_deficit']=1
            elif field=='risk':v['directional_risk']['50']['cells']['ref_fail_proxy_pass']=1
            elif field=='headroom':v['joint_headroom']['additional_total']=500
            elif field=='cohort':bad['groups']['quality_cohort']['alternatives']['quote_band_hybrid']['boundary_rows'][0]['full_market_observed']=499
            else:bad['quote_pair_support']['universe']['original_missing']['both_fresh']-=1
            with self.subTest(field=field),self.assertRaises(ValueError):eval_audit(bad,[t.isoformat()],QUOTES,500,26,375,True)

    def test_actual_capture_shaped_fixture_and_integrity(self):
        f=frozen();f['prior'].sort();cut=T+24*M
        def minutes(start,end,feed,names):
            result={s:{start+i*M:bar(v=100) for i in range(25)} for s in names}
            if feed=='iex':
                for s in set(names)&set(SYM[200:]):result[s].pop(end)
                if 'DIA' in result:result['DIA'].pop(end)
            return result
        def native(names,start,end,feed):return {s:{start+i*5*M:bar(v=500) for i in range(5)} for s in names}
        def qget(path):
            params=parse_qs(urlsplit(path).query);t=retry.x.parse(params['end'][0]);symbols=params['symbols'][0].split(',')
            bid=10 if t==T+10*M else 11
            return {'quotes':{s:[{'t':(t-M/60).isoformat(),'bp':bid,'ap':bid+.01,'bs':20,'as':20}] for s in symbols},'next_page_token':None}
        real=retry.peer_quote_capture
        def mock_collect(f,t,get):return real(f,t,qget,clock=lambda:0,pause=lambda _:None)
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}),patch.object(capture.x,'history',side_effect=lambda names,opens,feed:{s:f['volumes'][s] for s in names}),patch.object(capture.x,'minutes',side_effect=minutes),patch.object(capture.bridge,'five',side_effect=native),patch.object(capture,'quote_snapshot',return_value={}),patch.object(capture,'quote_quality',return_value={}),patch.object(capture,'trade_gap_status',return_value='no_reported_trade'),patch.object(retry,'direct_minute',side_effect=lambda start,end,feed,names:{s:{} for s in names}),patch.object(retry,'dia_paths',return_value={}),patch.object(retry,'peer_quote_capture',side_effect=mock_collect):
            r=capture.capture(f,T+45*M,Path(tmp))
        z=review(r,f,T+46*M)
        self.assertEqual(z['status'],'measured');self.assertEqual(z['quote_capture']['status'],'complete')
        self.assertEqual(z['temporal_detail']['universe'][0]['anchor_pairs'],{'valid_valid':200,'valid_absent':300})
        self.assertEqual(z['temporal_quote_detail']['universe'][0]['original_missing']['both_fresh'],300)
        self.assertEqual(z['temporal_quote_detail']['universe'][0]['original_missing']['quote_band_observed'],300)
        self.assertEqual(z['endpoint_recovery']['universe']['incremental'][0]['additional'],0)
        empirical=empirical_score(r,f,T+46*M)
        self.assertEqual(empirical['groups']['universe']['incremental'],0)
        self.assertFalse(empirical['eligible_for_prospective_screen'])
        self.assertEqual(screen_first_five([empirical])['days'],0)
        with self.assertRaises(ValueError):screen_first_five([empirical,empirical])
        bounds=opportunity(r,f,T+46*M)
        self.assertEqual(bounds['groups']['universe'][0]['strict_complement_additions_bound'],[0,0])
        plan=fixed_plan(f,T+24*M,'morning')
        self.assertEqual(plan['selected'],[(T+25*M).isoformat()])
        self.assertEqual(len(plan['missing']),2)
        mid=fixed_plan(f,T+234*M,'midday')
        closed=fixed_plan(f,T+389*M,'closed')
        self.assertEqual(len(set(mid['selected'])&set(closed['selected'])),2)
        self.assertLessEqual(mid['planned_batches'],36);self.assertLessEqual(closed['planned_batches'],36)
        short=copy.deepcopy(f);short['window']['close']=(T+210*M).isoformat()
        self.assertEqual(fixed_plan(short,T+24*M,'morning')['status'],'excluded_nonregular_session')
        with self.assertRaises(ValueError):fixed_plan(f,T+24*M,'unknown')
        bad_endpoint=copy.deepcopy(r);bad_endpoint['peer_endpoint_recovery']['data']['incremental']['universe'][0]['additional']=1
        with self.assertRaises(ValueError):review(bad_endpoint,f,T+46*M)
        old=copy.deepcopy(r);old.pop('peer_endpoint_recovery')
        self.assertIsNone(review(old,f,T+46*M)['endpoint_recovery'])
        periods=period_review(r,f,T+46*M,[(T+25*M).isoformat()])
        self.assertEqual(periods['periods'][0]['groups']['universe']['slots'],500)
        self.assertEqual(periods['periods'][0]['full_market_deficit'],176)
        self.assertEqual(periods['periods'][0]['optimistic_cause_headroom']['range_overlap']['at_most_deficit_closed'],176)
        self.assertEqual(periods['periods'][0]['optimistic_cause_headroom']['range_overlap']['at_most_failed_boundaries_closed'],1)
        self.assertEqual(len(periods['periods'][0]['quote_samples']['universe']),1)
        self.assertEqual(periods['periods'][1]['boundaries'],0)
        self.assertEqual(periods['periods'][1]['groups']['universe']['slots'],0)
        with self.assertRaises(ValueError):period_review(r,f,T+46*M,[(T+26*M).isoformat()])
        no_detail=copy.deepcopy(r);no_detail.pop('peer_temporal_detail')
        with self.assertRaises(ValueError):period_review(no_detail,f,T+46*M)
        no_detail.pop('peer_endpoint_recovery')
        self.assertEqual(period_review(no_detail,f,T+46*M)['status'],'unavailable')
        bad_quote=copy.deepcopy(r);bad_quote['peer_temporal_quote_detail']['data']['groups']['universe'][0]['original_missing']['both_fresh']=301
        with self.assertRaises(ValueError):review(bad_quote,f,T+46*M)
        corrupt=copy.deepcopy(r);corrupt['peer_temporal_detail']['data']['groups']['universe'][0]['range_reasons']['original_exact']+=1
        with self.assertRaises(ValueError):review(corrupt,f,T+46*M)
        self.assertEqual(z['sampled']['universe']['quote_band_hybrid']['coverage']['target_gate_pass'],500)
        self.assertEqual(z['sampled']['universe']['original_minute']['coverage']['target_gate_pass'],0)
        second=copy.deepcopy(r);second['captured_at']=(T+46*M+timedelta(seconds=1)).isoformat()
        same=compare_receipts(r,f,T+46*M,second,f,T+47*M)
        self.assertEqual(same['groups']['universe']['quote_band_hybrid']['aggregate_identical'],1)
        self.assertEqual(same['independent_days_added'],0)
        drift=temporal_compare(r,f,T+46*M,second,f,T+47*M)
        self.assertEqual(drift['groups']['universe']['new_later']['boundaries'],0)
        self.assertEqual(drift['groups']['universe']['common_identical']['hybrid_range'],1)
        self.assertEqual(drift['groups']['universe']['temporal_reasons']['common_identical'],1)
        self.assertEqual(drift['independent_days_added'],0)
        with self.assertRaises(ValueError):compare_receipts(r,f,T+46*M,r,f,T+46*M)
        for mutate in ('budget','partition','sample','range'):
            bad=copy.deepcopy(r);q=bad['peer_quote_recovery']['data'];m=q['capture']
            if mutate=='budget':m['requests']=49
            elif mutate=='partition':q['group_endpoint_status']['quality_cohort']['fresh']-=1
            elif mutate=='sample':m['sampled_times']=[(T+30*M).isoformat()]
            else:q['evaluation']['groups']['universe']['alternatives']['hybrid_range']['boundary_rows'][0]['time']='wrong'
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):review(bad,f,T+46*M)

    def test_positive_endpoint_candidate_and_tampered_delta(self):
        f,m,n=sample();t=T+25*M;s=SYM[460]
        n[s]={T+5*M:bar(10,10)}
        left=p.directions(f,m,n,T+24*M)
        right={t.isoformat():{'minute':{x:1 for x in SYM}}}
        q={t-15*M:{},t:{s:(11,11.01)}}
        control=p.recovery_maps(f,left,m,n,q,[t])
        old=p.recovery_audit(f,control,right,m,n,q,{},T+24*M)
        detail=p.temporal_detail(f,left,right,m,n)['groups']
        states={stamp:{x:'not_requested' for x in SYM+['DIA']} for stamp in (t-15*M,t)}
        states[t][s]='fresh'
        temporal_q=p.temporal_quote_detail(f,control,states)['groups']
        data={'status':'ok','data':p.endpoint_complement(f,control,right,m,n,q,{},T+24*M)}
        args=({'evaluation':old},detail,temporal_q,[t.isoformat()],500,26,375)
        a=validate_endpoint_recovery(data,*args)
        self.assertEqual(a['universe']['incremental'][0]['additional'],1)
        self.assertEqual(a['universe']['incremental'][0]['reference'],{'agree':1})
        for field,value in (('source',{'first_quote_only':1}),('reference',{'disagree':1}),('additional',2)):
            bad=copy.deepcopy(data);bad['data']['incremental']['universe'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_endpoint_recovery(bad,*args)

    def test_prespecified_screen_first_five_and_reference_unknown(self):
        def result(day,added=2,gate=1,agree=2,disagree=0,unknown=0,false=0,unresolved=0,eligible=True):
            return {'status':'measured','version':'strict_endpoint_complement_v1','session':day,'eligible_for_prospective_screen':eligible,
                    'groups':{'universe':{'incremental':added,'new_full_target_gate_boundaries':gate,
                    'reference':{'agree':agree,'disagree':disagree,'unknown':unknown},
                    'control_reference':{'agree':8,'disagree':1,'unknown':1},
                    'challenger':{'risk':{'50':{'false_pass':false,'unresolved_pass':unresolved}}}}}}
        five=[result(day) for day in ('2026-12-29','2026-12-30','2026-12-31','2027-01-04','2027-01-05')]
        partial=result('2026-12-28',eligible=False)
        s=screen_first_five([partial]+five)
        self.assertEqual(s['status'],'passes_research_screen_only');self.assertEqual(s['days'],5)
        self.assertEqual(s['excluded_dates'],['2026-12-28'])
        self.assertEqual(screen_first_five(five[:4])['status'],'awaiting_independent_days')
        bad=copy.deepcopy(five);bad[0]['groups']['universe']['challenger']['risk']['50']['false_pass']=1
        self.assertEqual(screen_first_five(bad+[result('2027-01-06')])['status'],'reject_screening_batch')
        unknown=[result(day,agree=0,unknown=2) for day in ('2026-12-29','2026-12-30','2026-12-31','2027-01-04','2027-01-05')]
        self.assertEqual(screen_first_five(unknown)['status'],'inconclusive')
