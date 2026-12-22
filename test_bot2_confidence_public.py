import copy
import unittest
from bot2_confidence_public import public,summarize,from_capture
from bot2_confidence_experiment import compare
from test_bot2_confidence_experiment import sample
from test_bot2_expansion import T,M,SYM


class Aggregate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f,m,n,q,feed,through=sample();n[SYM[0]].pop(T+20*M)
        cls.raw=compare(f,m,n,q,feed,through)
        cls.report=public(cls.raw);cls.day=cls.report['session']
    def test_no_raw_ledger_and_matched_24(self):
        self.assertNotIn('paired_ledgers',self.report)
        a=summarize([self.report],[self.day])
        self.assertEqual(len(a['variants']),24)
        r=a['variants']['reference']
        self.assertEqual(r['baseline']['completed'],1)
        self.assertEqual(r['trial']['completed'],0)
        self.assertEqual(r['incremental']['2'],-r['baseline']['grid']['2'])
        self.assertEqual(r['incremental_symbol']['best'],SYM[0])
        self.assertEqual(r['incremental_symbol']['without_best'],0)
    def test_missing_not_zero_and_deduplicate(self):
        r=summarize([self.report,self.report],[self.day,'2026-12-22'])
        self.assertEqual(r['missing_sessions'],['2026-12-22'])
        self.assertEqual(r['variants']['reference']['baseline']['completed'],1)
        self.assertIsNone(summarize([],['2026-12-22'])['variants'])
    def test_two_days_concentration(self):
        other=copy.deepcopy(self.report);other['session']='2026-12-22'
        r=summarize([self.report,other],[self.day,other['session']])['variants']['reference']
        per_day=self.report['variants']['reference']['reference']['grid']['2']
        self.assertEqual(r['baseline']['grid']['2'],2*per_day)
        self.assertEqual(r['baseline']['best_day']['without_best'],per_day)
        self.assertEqual(r['baseline']['best_symbol']['without_best'],0)
        self.assertEqual(r['incremental_day']['without_best'],-per_day)

    def test_reconciliation(self):
        r=copy.deepcopy(self.report)
        r['symbol_totals']['baseline']['reference'][SYM[0]]['net_cents']+=1
        with self.assertRaises(ValueError):summarize([r],[self.day])
    def test_nonclosed_excluded(self):
        r={'session':self.day,'feed':'iex','status':'partial'}
        self.assertIsNone(summarize([r],[self.day])['variants'])
    def test_capture_identity_and_partial(self):
        a={'session':self.day,'mode':'PAPER_DRY_RUN','orders_submitted':0,'raw_retention':'temporary_runner_only','status':'partial'}
        self.assertEqual(from_capture(a)['status'],'unavailable')
        a['orders_submitted']=1
        with self.assertRaises(ValueError):from_capture(a)

    def test_old_no_symbols_unavailable(self):
        r=copy.deepcopy(self.report);r.pop('symbol_totals')
        self.assertIsNone(summarize([r],[self.day])['variants'])
