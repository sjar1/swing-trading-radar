import unittest
from bot2_schedule_audit import audit,stamp,WORKFLOW


def window(day='2026-12-22',offset='-05:00'):
    return {'date':day,'open':f'{day}T09:30:00{offset}','close':f'{day}T16:00:00{offset}'}


def run(id,event='schedule',created='2026-12-22T15:28:00Z',status='completed',conclusion='success'):
    return dict(id=id,workflow_id=WORKFLOW,head_branch='main',created_at=created,event=event,status=status,conclusion=conclusion)


def artifact(id,runid):
    return dict(id=id,name=f'bot2-data-quality-2026-12-22-{runid}',expired=False,workflow_run={'id':runid})


class ScheduleAudit(unittest.TestCase):
    def test_manual_not_automated(self):
        a=audit(window(),[run(1,'workflow_dispatch')],[artifact(9,1)],stamp('2026-12-22T18:11:00Z'),True)
        self.assertEqual(a['manual_runs'],[1])
        self.assertEqual([s['status'] for s in a['slots']],['not_observed_within_gate','future','future'])
    def test_scheduled_success_with_artifact(self):
        a=audit(window(),[run(1)],[artifact(9,1)],stamp('2026-12-22T16:11:00Z'),True)
        self.assertEqual(a['slots'][0]['status'],'scheduled_artifact_present')
    def test_success_without_artifact_not_data(self):
        a=audit(window(),[run(1)],[],stamp('2026-12-22T16:11:00Z'),True)
        self.assertEqual(a['slots'][0]['status'],'scheduled_success_no_artifact')
    def test_waiting_and_incomplete(self):
        a=audit(window(),[],[],stamp('2026-12-22T15:30:00Z'),True)
        self.assertEqual(a['slots'][0]['status'],'awaiting_within_gate')
        a=audit(window(),[],[],stamp('2026-12-22T16:30:00Z'),False)
        self.assertEqual(a['slots'][0]['status'],'not_observed_listing_incomplete')
    def test_alternate_dst_run_unmatched(self):
        a=audit(window(),[run(1,created='2026-12-22T14:27:00Z')],[],stamp('2026-12-22T16:30:00Z'),True)
        self.assertEqual(a['unmatched_scheduled_runs'],[1])
    def test_summer_utc(self):
        a=audit(window('2026-07-07','-04:00'),[],[],stamp('2026-07-07T14:20:00Z'))
        self.assertEqual(a['slots'][0]['utc'],'2026-07-07T14:27:00+00:00')
    def test_wrong_workflow_and_branch(self):
        a=run(1);a['workflow_id']=99
        b=run(2);b['head_branch']='other'
        self.assertEqual(audit(window(),[a,b],[],stamp('2026-12-22T16:30:00Z'),True)['slots'][0]['runs'],[])
    def test_holiday_not_inferred(self):
        with self.assertRaises(ValueError):
            audit(window('2026-12-20'),[],[],stamp('2026-12-20T16:00:00Z'))
