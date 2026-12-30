import unittest
from datetime import datetime,timedelta
from bot2_delivery_latency_review import candidate_gate,matched_window,project
from bot2_data_fallback import fallback,attempt_policy
from test_bot2_data_fallback import event,report,REPO,DAY,t


class DeliveryLatency(unittest.TestCase):
    def test_3_and_5_earlier_but_not_10_or_15(self):
        e=event(DAY+'T15:28:00Z',DAY+'T15:31:00Z')
        now=t(DAY+'T15:33:38Z')
        for grace in (3,5,10,15):
            self.assertEqual(candidate_gate(e,REPO,now,grace)['ready'],grace<=5)
        self.assertFalse(fallback(e,REPO,now)['ready'])

    def test_exact_grace_boundary(self):
        e=event(DAY+'T15:25:00Z',DAY+'T15:29:00Z')
        self.assertFalse(candidate_gate(e,REPO,t(DAY+'T15:29:59Z'))['ready'])
        self.assertTrue(candidate_gate(e,REPO,t(DAY+'T15:30:00Z'))['ready'])

    def test_early_upstream_still_rejected(self):
        e=event(DAY+'T15:20:00Z',DAY+'T15:26:59Z')
        self.assertFalse(candidate_gate(e,REPO,t(DAY+'T15:33:38Z'))['ready'])

    def test_untrusted_inputs_same_as_original(self):
        for key,value in [('workflow_id',0),('head_branch','other'),
                          ('conclusion','failure'),('head_repository',{'full_name':'wrong'}),
                          ('path','wrong')]:
            e=event(DAY+'T15:28:00Z',DAY+'T15:30:00Z')
            e['workflow_run'][key]=value
            now=t(DAY+'T15:33:38Z')
            self.assertEqual(candidate_gate(e,REPO,now),fallback(e,REPO,now))
        e=event(DAY+'T15:28:00Z',DAY+'T15:30:00Z')
        for now in (t(DAY+'T16:16:00Z'),t(DAY+'T15:29:00Z')):
            self.assertEqual(candidate_gate(e,REPO,now),fallback(e,REPO,now))

    def test_latest_slot_and_old_upstream(self):
        e=event(DAY+'T18:24:00Z',DAY+'T18:26:59Z')
        now=t(DAY+'T18:33:00Z')
        self.assertFalse(candidate_gate(e,REPO,now)['ready'])

    def test_invalid_grace(self):
        for grace in (False,0,2,4,16):
            with self.assertRaises(ValueError):
                candidate_gate(event(),REPO,t(DAY+'T15:48:00Z'),grace)

    def test_duplicate_cooldown_cap_unchanged(self):
        now=t(DAY+'T16:00:00Z')
        row={'run_id':10,'created_at':DAY+'T15:45:00Z','report':report()}
        self.assertFalse(attempt_policy([row],DAY,'morning',now)['ready'])
        row['report']=None
        self.assertFalse(attempt_policy([row],DAY,'morning',now)['ready'])
        later=t(DAY+'T16:06:00Z')
        self.assertTrue(attempt_policy([row],DAY,'morning',later)['ready'])
        self.assertFalse(attempt_policy([row,dict(row,run_id=11)],DAY,'morning',later)['ready'])

    def test_mature_cutoff_actual_and_counterfactual(self):
        opened=t('2026-12-30T14:30:00Z');closed=t('2026-12-30T21:00:00Z')
        due=t('2026-12-30T15:27:00Z')
        actual=matched_window(opened,closed,t('2026-12-30T15:44:06Z'))
        self.assertEqual(actual['mature_minutes'],50)
        self.assertEqual(actual['through'],'2026-12-30T10:19:00-05:00')
        result=project(opened,closed,due,t('2026-12-30T15:33:38Z'),
                       timedelta(seconds=63),timedelta(seconds=221))
        self.assertEqual(result['mature_minutes'],40)
        self.assertEqual(result['nominal_slot_mature_minutes'],35)
        self.assertTrue(result['meets_nominal_maturity'])

    def test_early_and_closed(self):
        opened=t(DAY+'T14:30:00Z');closed=t(DAY+'T21:00:00Z')
        self.assertIsNone(matched_window(opened,closed,t(DAY+'T15:14:59Z'))['through'])
        self.assertEqual(matched_window(opened,closed,t(DAY+'T21:35:00Z'))['mature_minutes'],390)
        early=t(DAY+'T18:00:00Z')
        self.assertEqual(matched_window(opened,early,t(DAY+'T21:35:00Z'))['mature_minutes'],210)
        with self.assertRaises(ValueError):matched_window(opened,closed,datetime(2026,12,23))

if __name__=='__main__':
    unittest.main()
