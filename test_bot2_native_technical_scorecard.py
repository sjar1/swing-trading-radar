import copy,unittest
from datetime import datetime
from bot2_native_technical_scorecard import report,ARMS,VERSION,REGULAR_DAYS,M
from bot2_ranked_data_challenger import digest

def session(day=REGULAR_DAYS[0],net=500):
    o=datetime.fromisoformat(day+'T09:30:00-05:00')
    anchors=[dict(decision=(o+j*M),status='observed',selection=[],selection_digest=digest([]),rows=[])
             for j in range(30,345,5)]
    a=anchors[0];d=a['decision']
    a.update(selection=['AAA'],selection_digest=digest(['AAA']),
        rows=[dict(symbol='AAA',arms={k:dict(status='closed',qty=10,net_cents=net+(50 if i else 0),
                     fill_at=d,exit_at=d+M,baseline_costs_included=True,all_guards_verified=True)
               for i,k in enumerate(ARMS)})])
    return dict(version=VERSION,session=day,status='closed',mode='READ_ONLY_PAIRED_REPLAY',orders_submitted=0,
        frozen_at=o-M,closed_through=o+390*M,published_at=o+391*M,frozen_digest='a'*64,policy_digest='b'*64,
        guardrail_digest='c'*64,replay_data_digest='d'*64,exact_same_selection=True,same_cost_and_risk_controls=True,
        independent_stateful_portfolio_replay=True,source_receipts_verified=True,outcome_receipts_verified=True,anchors=anchors)

class ScoreTests(unittest.TestCase):
    def test_no_artifact_unknown(self):
        r=report([])
        self.assertIsNone(r['incremental_grid_cents']);self.assertIsNone(r['arms'][ARMS[1]]['completed'])
        self.assertEqual(r['status'],'inconclusive')
    def test_cost_and_counts(self):
        r=report([session()])
        self.assertEqual(r['arms'][ARMS[1]]['descriptive']['grid']['2']['net_cents'],530)
        self.assertEqual(r['incremental_grid_cents'],{str(k):50 for k in (0,1,2,3,5)})
        self.assertEqual(r['incremental_concentration']['without_best_symbol'],0)
        self.assertEqual(r['missing_session_anchors'],252)
        self.assertEqual(r['status'],'inconclusive')
    def test_missing_outcome_not_profit(self):
        s=session();s['anchors'][0]['rows'][0]['arms'][ARMS[1]]={'status':'missing_outcome'}
        r=report([s]);self.assertEqual(r['arms'][ARMS[1]]['missing'],1)
        self.assertEqual(r['status'],'inconclusive')
    def test_missing_anchor_separate(self):
        s=session();d=s['anchors'][1]['decision'];s['anchors'][1]=dict(status='unavailable',decision=d)
        self.assertEqual(report([s])['unavailable_selection_anchors'],1)
    def test_duplicate_and_configuration_veto(self):
        s=session()
        with self.assertRaises(ValueError):report([s,s])
        t=session(REGULAR_DAYS[1]);t['policy_digest']='f'*64
        with self.assertRaises(ValueError):report([s,t])
    def test_no_fake_pnl_on_nonfill(self):
        s=session();s['anchors'][0]['rows'][0]['arms'][ARMS[1]]={'status':'no_fill','net_cents':99}
        with self.assertRaises(ValueError):report([s])
    def test_missing_roster_rejected(self):
        s=session();s['anchors'][0]['selection_digest']='a'*64
        with self.assertRaises(ValueError):report([s])
    def test_partial_not_scored(self):
        r=report([{'session':REGULAR_DAYS[0],'status':'partial'}])
        self.assertEqual(r['partial_only'],[REGULAR_DAYS[0]])
        self.assertIsNone(r['incremental_grid_cents'])

if __name__=='__main__':unittest.main()
