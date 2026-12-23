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

class ExactScheduleAudit(unittest.TestCase):
    def report(self,slot='morning',due='2026-12-22T10:27:00-05:00',delay=241,
               captured='2026-12-22T14:32:00-05:00',through='2026-12-22T14:09:00-05:00',status='partial'):
        return dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',
            session='2026-12-22',collection_trigger='schedule',captured_at=captured,through=through,
            status=status,feeds={'iex':{'status':'ok'},'sip':{'status':'ok'}},
            schedule_gate=dict(ready=True,reason='same_day_due',slot=slot,
                               due=due,delay_minutes=delay,session='2026-12-22'))

    def evaluate(self,summary=None,runrow=None,artifactrow=None,now='2026-12-22T20:00:00Z',**kwargs):
        from bot2_schedule_audit import exact_audit
        r=runrow or run(1,created='2026-12-22T19:28:00Z')
        a=artifactrow or dict(artifact(9,1),created_at='2026-12-22T19:36:00Z')
        return exact_audit(window(),[r],[a],{} if summary is None else {'1':summary},stamp(now),True,**kwargs)

    def test_late_morning_not_mislabeled_midday(self):
        r=self.evaluate(self.report())
        self.assertEqual(r['slots'][0]['status'],'verified_scheduled_artifact')
        self.assertEqual(r['slots'][0]['captures'][0]['delay_minutes'],241)
        self.assertTrue(r['slots'][0]['captures'][0]['both_feeds_ok'])
        self.assertEqual(r['slots'][1]['status'],'awaiting_verified_artifact')
        self.assertEqual(r['slots'][2]['status'],'future')

    def test_metadata_alone_does_not_assign_slot(self):
        r=self.evaluate()
        self.assertEqual(r['slots'][0]['status'],'awaiting_verified_artifact')
        self.assertEqual(r['slots'][1]['status'],'awaiting_verified_artifact')
        self.assertEqual(r['unidentified_scheduled_runs'][0]['run_id'],1)
        self.assertFalse(r['unidentified_scheduled_runs'][0]['report_available'])

    def test_manual_never_proves_scheduled_execution(self):
        r=self.evaluate(self.report(),runrow=run(1,'workflow_dispatch',created='2026-12-22T19:28:00Z'))
        self.assertEqual(r['manual_runs'],[1])
        self.assertEqual(r['slots'][0]['status'],'awaiting_verified_artifact')

    def test_inconsistent_delay_and_bad_cutoff_rejected(self):
        with self.assertRaisesRegex(ValueError,'chronology'):
            self.evaluate(self.report(delay=0))
        with self.assertRaisesRegex(ValueError,'cutoff'):
            self.evaluate(self.report(through='2026-12-22T14:14:00-05:00'))

    def test_missing_exact_gate_and_nonzero_orders_rejected(self):
        r=self.report();r.pop('schedule_gate')
        with self.assertRaisesRegex(ValueError,'Missing exact'):
            self.evaluate(r)
        r=self.report();r['orders_submitted']=1
        with self.assertRaisesRegex(ValueError,'identity'):
            self.evaluate(r)

    def test_closed_late_morning_remains_morning(self):
        r=self.report(delay=370,captured='2026-12-22T16:40:00-05:00',
                      through='2026-12-22T15:59:00-05:00',status='closed')
        rows=self.evaluate(r,runrow=run(1,created='2026-12-22T21:00:00Z'),
                           artifactrow=dict(artifact(9,1),created_at='2026-12-22T21:42:00Z'),
                           now='2026-12-22T22:00:00Z')['slots']
        self.assertEqual(rows[0]['captures'][0]['capture_status'],'closed')
        self.assertEqual(rows[2]['status'],'awaiting_verified_artifact')

    def test_unavailable_feed_not_successful_matched_capture(self):
        r=self.report();r['feeds']['iex']={'status':'unavailable'}
        result=self.evaluate(r)['slots'][0]['captures'][0]
        self.assertFalse(result['both_feeds_ok'])
        self.assertEqual(result['feeds']['iex'],'unavailable')

    def test_after_budget_no_metadata_guess(self):
        r=self.evaluate(now='2026-12-23T02:00:00Z')
        self.assertTrue(all(x['status']=='not_observed_verified_artifact' for x in r['slots']))


    def test_fallback_kept_separate_from_primary(self):
        r=self.report()
        r['collection_trigger']='workflow_run'
        r['fallback_gate']=dict(r.pop('schedule_gate'),reason='overdue_primary_fallback',upstream_run_id=42)
        for feed in r['feeds'].values():
            feed['quality']={'valid_minutes':50,'expected_minutes':100}
        a=self.evaluate(r,runrow=run(1,'workflow_run',created='2026-12-22T19:28:00Z'))
        self.assertEqual(a['slots'][0]['status'],'awaiting_verified_artifact')
        self.assertEqual(a['slots'][0]['captures'],[])
        self.assertTrue(a['slots'][0]['fallback_captures'][0]['usable_capture'])
        self.assertEqual(a['slots'][0]['fallback_captures'][0]['upstream_run_id'],42)

    def test_fallback_without_artifact_not_delivery(self):
        a=self.evaluate(runrow=run(1,'workflow_run',created='2026-12-22T19:28:00Z'))
        self.assertEqual(a['slots'][0]['fallback_captures'],[])
        self.assertEqual(a['unidentified_fallback_runs'][0]['run_id'],1)
