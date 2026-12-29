import itertools
import unittest
from datetime import timedelta
from unittest.mock import patch
from bot2_benchmark_gap_fusion import three_source_bounds,aggregate_review,review_asof
from bot2_moomoo_readonly import BENCHMARKS
from test_bot2_crossfeed_asof import O,C,D,M,rec

A=D+25*M
def row(s='iex',i=0,sym='DIA',label='open',price=10,**kw):
    return rec(s,sym,i,label,price,**kw)
def audit(rows,lag='2',mode='moomoo_rt/open',a=A):
    r=review_asof(rows,O,C,a,[D])
    return r['entries'][0]['delays'][lag]['hypotheses'][mode]
def dia(rows,**kw):
    return audit(rows,**kw)['benchmarks']['DIA']

class BenchmarkGapTests(unittest.TestCase):
    def test_sharp_third_source_bounds_exhaustively(self):
        # Exhaust every membership configuration for a 3-minute universe.
        n=3;u=set(range(n));sets=[set(i for i in u if bits>>i&1) for bits in range(2**n)]
        observed={}
        for a,b,c in itertools.product(sets,repeat=3):
            vals=(len(a|b),len(b-a),len(u-(a|b)),len(c-(a|b)),
                  len(a|b|c),len(u-(a|b|c)),len(a&b&c))
            observed.setdefault((len(a),len(b),len(c)),[]).append(vals)
        keys=('two_source_union','moomoo_increment','residual_after_two','sip_only_increment',
              'three_source_union','residual_after_three','all_three_overlap')
        for (a,b,c),rows in observed.items():
            v=three_source_bounds(n,a,b,c)
            self.assertEqual([v[k] for k in keys],[[min(r[i] for r in rows),max(r[i] for r in rows)] for i in range(len(keys))])

    def test_invalid_and_actual_dia_margins(self):
        for v in ((0,0,0,0),(275,70,276,274),(275,True,274,274),(275,70,274,-1)):
            with self.assertRaises(ValueError):three_source_bounds(*v)
        r=three_source_bounds(275,70,274,274)
        self.assertEqual(r['sip_only_increment'],[0,1])
        self.assertEqual(r['residual_after_three'],[0,1])
        self.assertEqual(three_source_bounds(275,70,275,274)['sip_only_increment'],[0,0])

    def test_aggregate_stratification(self):
        fixture={'session':'2026-12-28','cohort':{'expected_minutes':7150},
            'benchmarks':{s:dict(iex=70 if s=='DIA' else 275,sip=274 if s=='DIA' else 275,
                moomoo={'open_label':274,'close_label':275},
                same_count_by_label={'open_label':True,'close_label':True}) for s in BENCHMARKS}}
        with patch('bot2_benchmark_gap_fusion.review_cohort',return_value=fixture):
            a=aggregate_review(None,None,None,None)
            self.assertEqual(a['by_label']['open_label']['all_four']['residual_after_three'],[0,1])
            self.assertFalse(a['live_gap_recovery_measured'])
            self.assertFalse(a['execution_admitted'])
            fixture['benchmarks']['DIA']['same_count_by_label']['close_label']=False
            with self.assertRaises(ValueError):aggregate_review(None,None,None,None)

    def test_exact_missing_and_conflicting_minute_partition(self):
        rows=[row(i=0),row('moomoo_rt',i=1),row(i=2),row('moomoo_rt',i=2),
              row(i=3),row('moomoo_rt',i=3,price=11),row('sip',i=1),row('sip',i=3),row('sip',i=4)]
        v=dia(rows)
        self.assertEqual(v['partition'],{'both_missing':21,'iex_only':1,'moomoo_only':1,'both_agree':1,
                                          'cross_source_conflict':1,'invalid_source_revision':0})
        self.assertEqual(v['increment_diagnostic'],0)
        self.assertEqual(v['alternate_only_reference']['agree'],1)
        self.assertEqual(v['unresolved_with_delayed_reference'],2)
        self.assertEqual(v['both_missing_with_delayed_reference'],1)

    def test_late_data_and_invalid_correction_are_not_fills(self):
        rows=[row(i=0,price=0),row('moomoo_rt',i=0),
              row('moomoo_rt',i=1,arrival=D+timedelta(seconds=2)),row('sip',i=1),
              row('moomoo_rt',i=2,arrival=D),row('moomoo_rt',i=3,revision=O+M)]
        v=dia(rows,lag='0')
        self.assertEqual(v['partition']['invalid_source_revision'],1)
        self.assertEqual(v['moomoo_price_present'],1)
        self.assertEqual(v['potential_price_support_diagnostic'],0)
        v=dia(rows,lag='2')
        self.assertEqual(v['moomoo_price_present'],2)
        self.assertEqual(v['potential_price_support_diagnostic'],1)
        v=dia(rows,lag='5')
        self.assertEqual(v['potential_price_support_diagnostic'],2)
        self.assertEqual(v['alternate_only_reference']['agree'],1)
        self.assertEqual(v['alternate_only_reference']['unknown'],1)

    def test_delayed_sip_is_not_live_and_reference_maturity(self):
        rows=[row('moomoo_rt',i=0),row('sip',i=0,price=12),row('sip',i=1)]
        v=dia(rows,a=D+timedelta(seconds=10))
        self.assertEqual(v['alternate_only_reference']['disagree'],1)
        self.assertEqual(v['potential_price_support_diagnostic'],1)
        self.assertEqual(v['both_missing_with_delayed_reference'],1)
        v=dia([row('moomoo_rt',i=24),row('sip',i=24)],a=D+timedelta(seconds=10))
        self.assertEqual(v['alternate_only_reference']['not_mature'],1)
        self.assertFalse(v['same_source_direction']['reference_pair_observed'])

    def test_split_endpoints_never_create_a_direction(self):
        rows=[row(i=9),row('moomoo_rt',i=24,price=11),row('sip',i=9),row('sip',i=24,price=11)]
        v=dia(rows)
        self.assertEqual(v['same_source_direction']['status'],'both_missing')
        self.assertTrue(v['same_source_direction']['reference_pair_observed'])
        self.assertFalse(v['same_source_direction']['moomoo_pair'])
        self.assertFalse(v['same_source_direction']['iex_pair'])

    def test_full_benchmark_context_and_label_separation(self):
        rows=[]
        for s in BENCHMARKS:
            source='moomoo_rt' if s=='DIA' else 'iex'
            for i,p in ((9,10),(24,11)):
                rows.extend([row(source,i=i,sym=s,price=p,label='close' if s=='DIA' else 'open'),
                             row('sip',i=i,sym=s,price=p)])
        out=audit(rows,mode='moomoo_rt/close')
        self.assertFalse(out['all_four_original_directions'])
        self.assertTrue(out['new_all_four_diagnostic'])
        self.assertTrue(out['all_four_later_reference_agree'])
        self.assertFalse(audit(rows,mode='moomoo_rt/open')['all_four_diagnostic_directions'])
        self.assertFalse(audit(rows,lag='0',mode='moomoo_rt/close')['all_four_diagnostic_directions'])

    def test_conflicting_directions_and_invalid_latest_do_not_get_overruled(self):
        rows=[row(i=9),row(i=24,price=11),row('moomoo_rt',i=9),row('moomoo_rt',i=24,price=9),
              row('sip',i=9),row('sip',i=24,price=11)]
        v=dia(rows)
        self.assertEqual(v['same_source_direction']['status'],'cross_source_conflict')
        rows.append(row('moomoo_rt',i=9,price=0,revision=O+15*M))
        self.assertEqual(dia(rows)['same_source_direction']['status'],'invalid_source_revision')

    def test_previous_session_and_other_symbols_fail_closed(self):
        for r in ({**row(),'label':O-timedelta(days=1)},row(sym='AAPL'),{**row(),'source':'unverified'}):
            with self.assertRaises(ValueError):audit([r])
        r=review_asof([],O,C,A,[D])
        self.assertFalse(r['prices_or_volumes_merged'])
        self.assertFalse(r['delayed_sip_live_substitution'])
        self.assertFalse(r['execution_admitted'])

if __name__=='__main__':unittest.main()
