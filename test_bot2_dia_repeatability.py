import copy
import unittest
from unittest.mock import patch
import test_bot2_dia_review
from bot2_dia_repeatability import describe,compare_same_session,regular_review,joint_headroom
from test_bot2_expansion import T,M


class DiaRepeatability(unittest.TestCase):
    def test_partial_description_and_nonreceipt(self):
        f,r,p=test_bot2_dia_review.DiaReview().fixture();d=describe(r,f,p)
        self.assertEqual(d['sampled_original_missing'],1);self.assertEqual(d['confirmed_agreement'],1)
        self.assertIsNone(d['confirmed_full_window_bounds'])
        z=regular_review([(r,f,p)],[r['session']]);self.assertEqual(z['summary']['independent_measured_days'],0)
        self.assertEqual(z['partial_only'],[r['session']]);self.assertEqual(z['missing_closed_sessions'],[r['session']])
        del r['dia_recovery_paths'];self.assertEqual(describe(r,f,p)['status'],'unavailable')

    def test_full_window_missing_bound(self):
        f,r,p=test_bot2_dia_review.DiaReview().fixture();q=r['feeds']['iex']['quality'];q['entry_window_audit']={'status':'ok','data':{'entry_decisions':1,'proxies':{'DIA':{'valid_minute_direction':0}},'benchmark_windows':{'only_dia_missing':1}}}
        z=describe(r,f,p);self.assertEqual(z['full_window_missing_pairs'],1);self.assertEqual(z['confirmed_full_window_bounds'],[1,1])

    def test_same_cutoff_requires_separate_receipt(self):
        f,r,p=test_bot2_dia_review.DiaReview().fixture();s=copy.deepcopy(r);s['captured_at']=(T+47*M).isoformat()
        z=compare_same_session(r,f,p,s,f,T+48*M)
        self.assertEqual(z['status'],'same_window_aggregate_match');self.assertEqual(z['independent_regular_sessions'],0)
        self.assertEqual(z['shared_decision_bound']['shared_delta'],[0,0])
        with self.assertRaises(ValueError):compare_same_session(r,f,p,r,f,p)
        # A closed shortened session is never one regular validation day.
        early=dict(session='2026-12-24',snapshot_id='f',capture_status='closed',regular_session=False,
                   status='unavailable',published='2026-12-24T18:40:00Z',captured_at='2026-12-24T18:30:00Z')
        later=dict(early,published='2026-12-24T19:40:00Z',captured_at='2026-12-24T19:30:00Z')
        with patch('bot2_dia_repeatability.describe',side_effect=[early,later]):
            z=compare_same_session(None,None,None,None,None,None)
            self.assertEqual(z['independent_regular_sessions'],0)

    def test_first_closed_unavailable_and_conflict_never_best_selection(self):
        # Exercising selection with already-validated synthetic receipt summaries.
        day='2026-12-28';later='2026-12-29';base=dict(session=day,capture_status='closed',regular_session=True,
             published='2026-12-28T22:00:00Z',captured_at='2026-12-28T21:50:00Z',snapshot_id='f',status='unavailable')
        full=dict(base,status='measured',published='2026-12-28T22:20:00Z',captured_at='2026-12-28T22:10:00Z',
                  sampled_original_missing=8,confirmed_agreement=7,confirmed_fraction_of_sampled_missing=7/8,reference_disagreement=0)
        a={'summary':base};b={'summary':full,'dia_recovery_paths':{'data':{'a':1}}}
        with patch('bot2_dia_repeatability.describe',side_effect=lambda r,*_:r['summary']):
            r=regular_review([(b,None,None),(a,None,None)],[day,later]);self.assertEqual(r['unavailable_first_closed'],[day]);self.assertEqual(r['summary']['days_with_test'],0)
            first={'summary':dict(full,published=base['published'],captured_at=base['captured_at']),'dia_recovery_paths':{'data':{'a':2}}}
            r=regular_review([(b,None,None),(first,None,None)],[day,later]);self.assertEqual(r['conflicting_closed'],[day]);self.assertEqual(r['summary']['days_with_test'],0)
            r=regular_review([(first,None,None)],[day,later]);self.assertEqual(r['summary']['days_with_test'],1);self.assertEqual(r['summary']['unconfirmed_pairs'],1)

    def test_joint_headroom_separates_confirmed_quote_from_other_repairs(self):
        # Two confirmed quotes and two context-ready pairs among three fresh
        # pairs imply one to two joint confirmations, not necessarily two.
        d=dict(status='measured',session='2026-12-28',through='cutoff',quote_pair_fresh=3,
               confirmed_agreement=2,dia_only_context_headroom=2)
        row=dict(entry_decisions=4,benchmark_windows=dict(only_dia_missing=3,other_proxy_missing=1,
                 strict_four_complete=0,only_dia_missing_native_pair_available=2),
                 groups=dict(universe=dict(symbols=10,slots=40,missing_input_slots={'benchmark_gap':40},
                    missing_input_patterns={'benchmark_gap|peer_coverage':10,
                                            'benchmark_gap|minute_gap|peer_coverage':30})))
        report={'feeds':{'iex':{'quality':{'entry_window_audit':{'data':row}}}}}
        with patch('bot2_dia_repeatability.describe',return_value=d),patch('bot2_entry_window_review.validate',return_value=row):
            z=joint_headroom(report,None,None)
            self.assertEqual(z['confirmed_quote_context_boundaries'],[1,2])
            self.assertEqual(z['quote_native_context_overlap_bounds'],[0,2])
            g=z['groups']['universe']
            self.assertEqual(g['none']['quote_and_hypothetical_repairs_additional'],[0,0])
            self.assertEqual(g['peer_coverage']['quote_and_hypothetical_repairs_additional'],[0,10])
            self.assertEqual(g['peer_coverage|minute_gap']['quote_and_hypothetical_repairs_additional'],[10,20])
            row['groups']['universe']['missing_input_slots']['benchmark_gap']=39
            with self.assertRaises(ValueError):joint_headroom(report,None,None)
