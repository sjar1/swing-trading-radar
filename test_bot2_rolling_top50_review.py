"""Synthetic replay fixtures: no provider calls or real P&L."""
import unittest,json
from test_bot2_rolling_top50 import engine,receipts,D,M,S,O,N,PUB,PRIOR,rows,snapshot
from bot2_rolling_top50_review import review

def frozen():
    s=snapshot();s['window']['entry_start']=(O+15*M).isoformat();return s

def anchor(e,t,base=10,**kw):
    m,i=receipts(e.p,t,base,**kw);return dict(moomoo=m,iex=i)

class SessionReview(unittest.TestCase):
    def setUp(self):self.s=frozen();self.e=engine()
    def test_partial_missing_inputs_not_dropped(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2,overrides={N[-1]:10.8})}
        r=review(self.s,PUB,PRIOR,D+5*M,a,{D:rows(N[-1],range(24))})
        self.assertEqual(r['due_decisions'],2);self.assertEqual(r['not_yet_due_decisions'],62)
        self.assertEqual(r['summary']['selected'],50);self.assertEqual(r['summary']['shortfall'],50)
        self.assertEqual(r['summary']['full50_slots'],1);self.assertEqual(r['summary']['missing_target_receipt_slots'],1)
        self.assertEqual(r['summary']['removed'],50)
        q=r['joint']['iex/open']['rolling50'];self.assertEqual(q['expected'],100);self.assertEqual(q['unavailable_inputs'],50)
        self.assertEqual(q['joint_context_only'],1)
        self.assertFalse(r['actual_outcomes_available']);self.assertEqual(r['window_status'],'partial_window')
        self.assertNotIn(N[-1],json.dumps(r))
    def test_closed_missing_session_not_profit(self):
        r=review(self.s,PUB,PRIOR,self.e.c,{})
        self.assertEqual(r['window_status'],'closed_window');self.assertEqual(r['due_decisions'],64)
        self.assertEqual(r['summary']['shortfall'],3200);self.assertEqual(r['summary']['selected'],0)
        self.assertEqual(r['joint']['iex/open']['rolling50']['unavailable_inputs'],3200)
        self.assertFalse(r['strategy_profitability_verified']);self.assertTrue(r['independent_capture_provenance_required'])
    def test_rotation_history_and_exact_joint_denominator(self):
        a={D-15*M:anchor(self.e,D-15*M),D-10*M:anchor(self.e,D-10*M),
           D:anchor(self.e,D,10.2,overrides={N[-1]:10.8}),
           D+5*M:anchor(self.e,D+5*M,10.2,overrides={N[-2]:10.9,N[-1]:10.03})}
        h={D:rows(N[-1],range(24)),D+5*M:rows(N[-2],range(29))}
        r=review(self.s,PUB,PRIOR,D+5*M,a,h)
        self.assertEqual(r['summary']['full50_slots'],2);self.assertEqual(r['summary']['added'],1)
        self.assertEqual(r['summary']['removed'],1)
        self.assertEqual(r['joint']['iex/open']['rolling50']['joint_context_only'],2)
        self.assertEqual(r['joint']['iex/open']['fixed50']['joint_context_only'],0)
        self.assertEqual(r['joint']['iex/open']['promoted']['joint_context_only'],2)
        self.assertEqual(r['joint']['iex/open']['original26']['expected'],52)
    def test_peer_coverage_not_subset(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2,miss_ix=N[50:],miss_mm=N[50:])}
        r=review(self.s,PUB,PRIOR,D,a,{D:rows(N[0],range(24))})
        g=r['slots'][0]['target_joint']['iex/open']['rolling50']
        self.assertEqual(g['stages']['shape'],1);self.assertEqual(g['stages']['peer_coverage'],0)
        self.assertEqual(g['first_block']['missing_peers'],1);self.assertEqual(g['required_other_peers'],375)
    def test_cohort_shape_not_same_as_fresh_quote(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2,miss_ix=(N[0],))}
        r=review(self.s,PUB,PRIOR,D,a,{D:rows(N[0],range(24))})
        g=r['slots'][0]['target_joint']['iex/open']['fixed50']
        self.assertEqual(g['stages']['shape'],1);self.assertEqual(g['stages']['shape_fresh_context_quote'],0)
        self.assertEqual(g['first_block']['missing_context_quote'],1)
    def test_future_duplicate_foreign_rejected(self):
        for anchors,h in (({D+5*M:{}},None),({D:{},D.isoformat():{}},None),({D+S:{}},None),({},{D+5*M:[]})):
            with self.assertRaises(ValueError):review(self.s,PUB,PRIOR,D,anchors,h)
    def test_late_target_receipt_no_backdate(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2)}
        rr=rows(N[0],range(24));rr[15]['received_at']=D+S
        r=review(self.s,PUB,PRIOR,D,a,{D:rr})
        g=r['slots'][0]['target_joint']['iex/open']['fixed50']
        self.assertEqual(g['stages']['shape'],0)
    def test_pre_entry_no_due(self):
        r=review(self.s,PUB,PRIOR,O,{})
        self.assertEqual(r['due_decisions'],0);self.assertEqual(r['not_yet_due_decisions'],64)
        self.assertEqual(r['slots'],[])
if __name__=='__main__':unittest.main()
