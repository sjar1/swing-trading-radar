import json
import unittest
from copy import deepcopy
from datetime import date,timedelta
from pathlib import Path
from test_bot2_expanded_close import sample
from test_bot2_bridge_window_review import report as bridge_sample
import bot2_profit_robustness as p


def closed(day='2026-12-21',symbol='ABC'):
    r=sample();r['feed']='iex';r['session']=day;r['through']=day+'T15:59:00-05:00'
    t=r['variants']['spread']['closed'][0]
    t.update(symbol=symbol,decision=day+'T10:00:00-05:00',exit_minute=day+'T10:05:00-05:00')
    return r


def manifest():
    days=[(date(2027,1,4)+timedelta(days=i)).isoformat() for i in range(28)
          if (date(2027,1,4)+timedelta(days=i)).weekday()<5][:20]
    return dict(version=1,family='expanded_core',feed='iex',selection='all_24_fixed_no_winner_selection',
        registered_at='2026-12-23T13:40:00+00:00',development_through='2026-12-22',
        regular_evaluation_sessions=days,shortened_sessions_report_separately=[],rules=dict(p.RULES),
        checkout_revision='1'*40,artifact_name_suffix='2'*40,workflow_path='.github/workflows/bot2-expanded.yml')


def envelope(r,m,i):
    return dict(report=r,provenance=dict(checkout_revision=m['checkout_revision'],
        workflow_path=m['workflow_path'],head_branch='main',head_sha='3'*40,
        artifact_name='bot2-closed-'+r['session']+'-'+m['artifact_name_suffix'],run_id=i+1,artifact_id=i+101))


class ProfitRobustness(unittest.TestCase):
    def test_joint_union_does_not_double_remove(self):
        r=p.joint([('D1','A',120,10),('D1','B',20,10),('D2','B',50,10)])
        self.assertEqual(r['total_stress_cents'],130)
        self.assertEqual(r['best_symbol'],'A');self.assertEqual(r['best_day'],'D1')
        self.assertEqual(r['without_both'],30)
        # Removing a different symbol plus D1 is a stricter counterfactual.
        self.assertEqual(r['worst_joint_remaining'],0)

    def test_incremental_negative_baseline_and_zero_difference(self):
        a=[('D1','A',-100,10)]
        delta=p.signed([],a)
        r=p.joint(delta)
        self.assertEqual(r['total_stress_cents'],120)
        self.assertEqual(r['without_both'],0)
        self.assertIsNone(p.joint(p.signed(a,a))['best_symbol'])

    def test_max_flip_adjustment_and_zero(self):
        a=p.family_max_flip({'A':[1,1,1,1]},2)
        b=p.family_max_flip({'A':[1,1,1,1],'B':[-1,-1,-1,-1],'C':[0]*4},2)
        self.assertEqual(a['A'],.25)
        self.assertEqual(b['A'],.5)
        self.assertIsNone(b['C'])
        with self.assertRaises(ValueError):p.family_max_flip({'A':[1,1,1]},2)

    def test_historical_no_inference_and_no_duplicate(self):
        r=p.expanded_review([closed(),closed()],['2026-12-21'])
        self.assertFalse(r['family_inference_available'])
        a=r['variants']['spread']
        self.assertEqual(a['completed'],1);self.assertEqual(a['absolute_joint']['without_both'],0)
        self.assertEqual(a['incremental_cents']['2'],80)
        self.assertIsNone(a['adjusted_p'])

    def test_partial_and_empty_not_as_zero(self):
        a=closed();a['status']='partial'
        r=p.expanded_review([a],['2026-12-21'])
        self.assertEqual(r['partial_only'],['2026-12-21'])
        self.assertIsNone(r['variants']['spread']['net_cents'])
        self.assertEqual(r['missing_sessions'],['2026-12-21'])

    def test_shortened_not_pooled(self):
        a=closed();a['through']='2026-12-21T12:59:00-05:00'
        with self.assertRaisesRegex(ValueError,'regular'):p.expanded_review([a],['2026-12-21'])

    def test_shortened_review_all_variants_and_separate_bridge(self):
        from test_bot2_data_cohort import sample as frozen_sample
        f=frozen_sample();day=f['window']['date'];opening=p.stamp(f['window']['open'])
        f['window'].update(close=(opening+timedelta(minutes=210)).isoformat(),
            entry_end=(opening+timedelta(minutes=165)).isoformat(),
            flatten_start=(opening+timedelta(minutes=180)).isoformat())
        r=closed(day);r['through']=day+'T12:59:00-05:00'
        r.update(prior=list(f['prior']),frozen_at=f['frozen_at'])
        r['bridge']=bridge_sample(day,200)['bridge'];r['bridge']['through']=day+'T12:40:00-05:00'
        result=p.shortened_review([r],f)
        self.assertEqual(result['minutes'],210)
        self.assertFalse(result['regular_holdout_eligible']);self.assertFalse(result['regular_prior_history_eligible'])
        self.assertFalse(result['core']['family_inference_available'])
        self.assertTrue(result['core']['shortened_session'])
        self.assertEqual(len(result['core']['variants']),24)
        arm=result['core']['variants']['spread']
        self.assertEqual(arm['completed'],1);self.assertEqual(arm['net_cents']['2'],80)
        self.assertEqual(arm['absolute_joint']['without_both'],0)
        self.assertIsNone(result['bridge_full']['variants']['sip/quality/native']['net_cents'])
        self.assertEqual(result['bridge_truncated']['variants']['sip/quality/native']['net_cents']['2'],180)
        missing=p.shortened_review([],f)
        self.assertEqual(missing['core']['missing_sessions'],[day])
        self.assertIsNone(missing['core']['variants']['spread']['net_cents'])
        partial=deepcopy(r);partial['status']='partial'
        self.assertIsNone(p.shortened_review([partial],f)['core']['variants']['spread']['net_cents'])
        wrong=deepcopy(r);wrong['variants']['spread']['closed'][0]['exit_minute']=day+'T13:10:00-05:00'
        with self.assertRaisesRegex(ValueError,'Trade outside'):p.shortened_review([wrong],f)
        wrong=deepcopy(r);wrong['through']=day+'T12:58:00-05:00'
        with self.assertRaisesRegex(ValueError,'shortened closed-session'):p.shortened_review([wrong],f)
        wrong=deepcopy(r);wrong['prior']=wrong['prior'][1:]
        with self.assertRaisesRegex(ValueError,'original frozen selection'):p.shortened_review([wrong],f)
        with self.assertRaisesRegex(ValueError,'shortened market'):p.shortened_review([],frozen_sample())

    def test_prospective_complete_family_and_unknown_blocker(self):
        m=manifest();rs=[closed(d,'ABC' if i%2 else 'XYZ') for i,d in enumerate(m['regular_evaluation_sessions'])]
        r=p.prospective_review([envelope(v,m,i) for i,v in enumerate(rs)],m)
        self.assertTrue(r['family_inference_available'])
        self.assertEqual(r['variants']['spread']['status'],'exploratory_evidence_screen_pass')
        self.assertEqual(r['variants']['spread']['adjusted_p'],1/1024)
        self.assertEqual(r['variants']['spread']['completed'],20)
        rs[-1]['variants']['reference']['counts']['unknown']=1
        r=p.prospective_review([envelope(v,m,i) for i,v in enumerate(rs)],m)
        self.assertFalse(r['family_inference_available'])
        self.assertIsNone(r['variants']['spread']['adjusted_p'])

    def test_missing_prospective_and_changed_protocol(self):
        m=manifest();r=p.prospective_review([],m)
        self.assertEqual(len(r['missing_sessions']),20)
        self.assertIsNone(r['variants']['reference']['net_cents'])
        m['rules']['primary_extra_cents']=1
        with self.assertRaisesRegex(ValueError,'changed'):p.prospective_review([],m)
        m=manifest();m['registered_at']='2027-01-04T16:00:00+00:00'
        with self.assertRaisesRegex(ValueError,'separation'):p.prospective_review([],m)

    def test_prospective_verifies_revision_not_just_arm_names(self):
        m=manifest();day=m['regular_evaluation_sessions'][0];a=closed(day)
        r=p.prospective_review([a],m)
        self.assertIn(day,r['unverified_provenance'])
        e=envelope(a,m,0);e['provenance']['checkout_revision']='4'*40
        self.assertEqual(p.prospective_review([e],m)['closed_sessions'],[])
        good=envelope(a,m,0)
        self.assertEqual(p.prospective_review([good],m)['closed_sessions'],[day])

    def test_bridge_quality_increment_and_conflicting_cutoff(self):
        a=bridge_sample('2026-12-22',200)
        a['bridge']['feeds']['sip']['original']={'models':{'native':deepcopy(a['bridge']['feeds']['sip']['quality']['models']['native'])}}
        b=a['bridge']['feeds']['sip']['original']['models']['native']
        b['trades'][0][1]=-100;b['costs_cents']={str(c):-100-10*c for c in p.COSTS}
        wrong=deepcopy(a);wrong['bridge']['through']='2026-12-22T15:35:00-05:00'
        r=p.bridge_joint_review([a,wrong],['2026-12-22'])
        self.assertTrue(r['partial'])
        self.assertEqual(r['quality_vs_original']['sip/native']['incremental_cents']['2'],300)
        self.assertEqual(r['quality_vs_original']['sip/native']['incremental_joint']['without_both'],0)

    def test_descriptive_drawdown_frequency_and_costs(self):
        r=p.descriptive([('D1','A',120,10),('D2','B',-100,10),('D4','C',70,10)],
                        ['D1','D2','D3','D4'],0,['D1','D2','D3','D4'])
        self.assertEqual(r['completed_per_closed_day'],.75)
        self.assertEqual(r['trade_days'],3);self.assertEqual(r['no_completed_trade_days'],1)
        self.assertEqual(r['grid']['2']['net_cents'],30)
        self.assertEqual(r['grid']['2']['extra_round_trip_cost_cents'],60)
        self.assertEqual(r['grid']['2']['realized_close_drawdown_cents'],120)
        self.assertEqual(r['grid']['2']['net_per_trade_cents'],10)
        self.assertTrue(r['reported_outcomes_complete'])
        self.assertFalse(p.descriptive([],['D1'],1,['D1','D2'])['reported_outcomes_complete'])
        self.assertIsNone(p.descriptive([],['D1'],0,['D1'])['grid']['2']['realized_close_drawdown_cents'])
        self.assertIsNone(p.descriptive([],[],0,['D1']))
        self.assertIsNone(p.descriptive([],['D1'],0,['D1'])['grid']['2']['net_per_trade_cents'])
