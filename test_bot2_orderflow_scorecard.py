import copy
import unittest
from datetime import datetime,date,time,timedelta
from bot2_moomoo_readonly import NY,BENCHMARKS
from bot2_orderflow_challenger import VERSION,STEP
from bot2_orderflow_scorecard import EXPECTED,ENTRY_SLOTS,report,regime
from test_bot2_moomoo_cohort_pilot import C as COHORT

H='a'*64
def closed(at,net=100,qty=10,entry=1000):
    return dict(status='closed',attempt_at=at.isoformat(),original_guards_verified=True,
                quote_replay_verified=True,fill_at=(at+timedelta(seconds=1)).isoformat(),
                exit_at=(at+timedelta(minutes=2)).isoformat(),qty=qty,net_cents=net,
                entry_price_cents=entry,baseline_costs_included=True)
def receipt(day,index=0,empty=False):
    o=datetime.combine(date.fromisoformat(day),time(9,30),NY);c=o+timedelta(minutes=390)
    rows=[]
    if not empty:
        for j in range(4):
            d=o+timedelta(minutes=25+5*j)
            defer=j==0
            sym=COHORT[(index+j)%len(COHORT)]
            rows.append(dict(symbol=sym,decision=d.isoformat(),original_candidate_qualified=True,flow_feature_digest=H,
                original_benchmark_directions={s:1 if j%2==0 else -1 for s in BENCHMARKS},
                regime_known_at=(d-timedelta(seconds=1)).isoformat(),
                flow_status='deferred_confirmation_requires_all_guards' if defer else 'original_timing_requires_original_guards',
                control=closed(d),challenger=closed(d+STEP if defer else d,300 if defer else 100,entry=999 if defer else 1000)))
    r=dict(version=VERSION,mode='READ_ONLY_PAIRED_REPLAY',session=day,status='closed',
           orders_submitted=0,frozen_roster_digest=H,control_policy_digest=H,guardrail_digest=H,
           paired_data_digest=H,candidate_population_digest=H,frozen_at=(o-timedelta(hours=2)).isoformat(),
           published_at=(c+timedelta(minutes=30)).isoformat(),closed_through=c.isoformat(),
           candidate_population_complete=True,same_candidate_population=True,same_data_quote_cost_model=True,
           same_original_guardrails=True,portfolio_replayed_independently=True,
           cohort=list(COHORT),rows=rows,expected_candidates=len(rows),
           scan_slot_census=dict(eligible=len(rows),known_rejected=ENTRY_SLOTS-len(rows),missing_inputs=0))
    return r

class OrderFlowScorecardTests(unittest.TestCase):
    def test_registered_shadow_screen_and_cost_grid(self):
        r=report([receipt(d,i) for i,d in enumerate(EXPECTED)])
        self.assertEqual(r['status'],'screen_pass_requires_independent_followup')
        self.assertEqual(r['comparison']['control']['completed'],20)
        self.assertEqual(r['comparison']['challenger']['completed'],20)
        self.assertEqual(r['comparison']['control']['grid'],{'0':2000,'1':1800,'2':1600,'3':1400,'5':1000})
        self.assertEqual(r['comparison']['challenger']['grid']['2'],2600)
        self.assertEqual(r['comparison']['incremental_grid']['2'],1000)
        self.assertEqual(r['comparison']['control']['friction_capacity']['break_even_extra_cents_per_share'],10)
        self.assertEqual(r['comparison']['matched_deferred_closed_entry_comparison']['pairs'],5)
        self.assertEqual(r['comparison']['matched_deferred_closed_entry_comparison']['mean_challenger_minus_control_entry_cents'],-1)
        self.assertTrue(all(r['screen_checks'].values()))
        self.assertFalse(r['execution_admitted'])
        self.assertFalse(r['fixed_core_holdout_modified'])

    def test_empty_and_missing_days_are_inconclusive(self):
        r=report([])
        self.assertEqual(r['status'],'inconclusive_missing_registered_sessions')
        self.assertIsNone(r['comparison']['incremental_grid'])
        a=report([receipt(d,empty=True) for d in EXPECTED])
        self.assertEqual(a['status'],'inconclusive_sample_too_small')
        self.assertIsNone(a['comparison']['control']['descriptive']['grid']['2']['net_per_trade_cents'])
        self.assertEqual(a['registered_scan_slots'],8320)
        self.assertFalse(a['comparison']['control']['descriptive']['nonempty_trade_sample'])

    def test_missing_candidate_data_explicitly_blocks_screen(self):
        rows=[receipt(d,i) for i,d in enumerate(EXPECTED)]
        rows[0]['scan_slot_census']['known_rejected']-=1
        rows[0]['scan_slot_census']['missing_inputs']+=1
        r=report(rows)
        self.assertEqual(r['status'],'inconclusive_missing_inputs_or_outcomes')
        self.assertEqual(r['scan_slot_census']['missing_inputs'],1)

    def test_unknown_is_not_profitable_veto(self):
        rows=[receipt(d,i) for i,d in enumerate(EXPECTED)]
        cand=rows[0]['rows'][0];cand['flow_status']='unknown_origin_flow';cand['challenger']={'status':'flow_unknown'}
        r=report(rows)
        self.assertEqual(r['status'],'inconclusive_missing_inputs_or_outcomes')
        self.assertEqual(r['comparison']['challenger']['missing'],1)
        cand['challenger']={'status':'vetoed'}
        with self.assertRaises(ValueError):report(rows)

    def test_confirmation_cannot_fake_fill_or_original_entry_timestamp(self):
        r=receipt(EXPECTED[0])
        r['rows'][0]['challenger']=closed(datetime.fromisoformat(r['rows'][0]['decision']))
        with self.assertRaises(ValueError):report([r])
        r=receipt(EXPECTED[0]);r['rows'][0]['flow_status']='deferred_no_confirmation'
        with self.assertRaises(ValueError):report([r])
        r['rows'][0]['challenger']={'status':'vetoed'}
        self.assertEqual(report([r])['comparison']['challenger']['statuses']['vetoed'],1)

    def test_revalidate_guards_and_actual_quote(self):
        for key in ('original_guards_verified','quote_replay_verified','baseline_costs_included'):
            r=receipt(EXPECTED[0]);r['rows'][0]['challenger'][key]=False
            with self.assertRaises(ValueError):report([r])
        r=receipt(EXPECTED[0]);r['rows'][0]['challenger']={'status':'data_unavailable','net_cents':100}
        with self.assertRaises(ValueError):report([r])

    def test_regime_uses_predecision_current_info_only(self):
        r=receipt(EXPECTED[0]);cand=r['rows'][0]
        d=datetime.fromisoformat(cand['decision'])
        self.assertEqual(regime(cand['original_benchmark_directions'],d-timedelta(seconds=1),d),'all_up')
        self.assertEqual(regime(cand['original_benchmark_directions'],d,d),'unknown')
        self.assertEqual(regime(cand['original_benchmark_directions'],d-timedelta(days=1),d),'unknown')
        cand['regime_known_at']=d.isoformat()
        out=report([r])
        self.assertEqual(out['regime_descriptive']['unknown']['control']['completed'],1)

    def test_reject_scope_tampering_and_unknown_dates(self):
        for key,val in [('orders_submitted',1),('portfolio_replayed_independently',False),
                        ('candidate_population_complete',False),('expected_candidates',3),
                        ('closed_through','2026-12-30T13:00:00-05:00'),('version','wrong')]:
            r=receipt(EXPECTED[0]);r[key]=val
            with self.assertRaises(ValueError):report([r])
        r=receipt(EXPECTED[0]);r['scan_slot_census']['eligible']-=1
        with self.assertRaises(ValueError):report([r])
        with self.assertRaises(ValueError):report([receipt('2026-12-29')])
        r=receipt(EXPECTED[0]);r['rows'][1]=copy.deepcopy(r['rows'][0])
        with self.assertRaises(ValueError):report([r])

    def test_duplicate_partial_and_changed_config(self):
        r=receipt(EXPECTED[0])
        with self.assertRaises(ValueError):report([r,r])
        r1=receipt(EXPECTED[1]);r1['guardrail_digest']='b'*64
        with self.assertRaises(ValueError):report([r,r1])
        self.assertEqual(report([{'session':EXPECTED[0],'status':'partial'}])['partial_only'],[EXPECTED[0]])

    def test_frequency_or_profit_screen_failure_not_hidden(self):
        rows=[receipt(d,i) for i,d in enumerate(EXPECTED)]
        for x in rows:
            x['rows'][0]['challenger']['net_cents']=-50
        r=report(rows)
        self.assertEqual(r['status'],'screen_rejected')
        self.assertFalse(r['screen_checks']['positive_increment_primary'])
        self.assertLess(r['comparison']['incremental_grid']['2'],0)

if __name__=='__main__':unittest.main()
