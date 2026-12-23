import unittest
from datetime import datetime
from copy import deepcopy
from bot2_data_fallback import fallback,attempt_policy,valid_result

def t(s): return datetime.fromisoformat(s)
REPO='owner/repo'
DAY='2026-12-23'

def event(created='2026-12-23T15:45:00Z',updated='2026-12-23T15:47:00Z'):
    return {'action':'completed','repository':{'full_name':REPO},'workflow_run':{
        'id':42,'workflow_id':462557323,'path':'.github/workflows/bot2-expanded.yml',
        'head_branch':'main','head_repository':{'full_name':REPO},'conclusion':'success',
        'created_at':created,'updated_at':updated}}

def report(trigger='workflow_run',slot='morning'):
    name='schedule_gate' if trigger=='schedule' else 'fallback_gate'
    return dict(session=DAY,mode='PAPER_DRY_RUN',orders_submitted=0,
       raw_retention='temporary_runner_only',status='partial',through=DAY+'T10:14:00-05:00',
       captured_at=DAY+'T10:50:00-05:00',collection_trigger=trigger,
       feeds={f:{'status':'ok','quality':{'valid_minutes':50,'expected_minutes':100}} for f in ('iex','sip')},**{name:{
       'ready':True,'session':DAY,'slot':slot,'due':DAY+'T10:27:00-05:00',
       'reason':'same_day_due' if trigger=='schedule' else 'overdue_primary_fallback'}})

class Fallback(unittest.TestCase):
    def test_overdue(self):
        r=fallback(event(),REPO,t(DAY+'T15:48:00Z'))
        self.assertTrue(r['ready']);self.assertEqual(r['slot'],'morning')
        self.assertEqual(r['delay_minutes'],21)
    def test_grace(self):
        self.assertFalse(fallback(event(DAY+'T15:28:00Z',DAY+'T15:30:00Z'),REPO,t(DAY+'T15:41:59Z'))['ready'])
    def test_latest_slot_not_old_morning(self):
        self.assertFalse(fallback(event(DAY+'T18:29:00Z',DAY+'T18:30:00Z'),REPO,t(DAY+'T18:35:00Z'))['ready'])
        self.assertEqual(fallback(event(DAY+'T18:43:00Z',DAY+'T18:44:00Z'),REPO,t(DAY+'T18:45:00Z'))['slot'],'midday')
    def test_early_upstream(self):
        self.assertFalse(fallback(event(DAY+'T15:01:00Z',DAY+'T15:25:00Z'),REPO,t(DAY+'T15:45:00Z'))['ready'])
    def test_wrong_identity(self):
        for key,value in [('workflow_id',1),('head_branch','other'),('conclusion','failure'),
                          ('head_repository',{'full_name':'bad/repo'}),('path','bad')]:
            e=event();e['workflow_run'][key]=value
            self.assertFalse(fallback(e,REPO,t(DAY+'T15:48:00Z'))['ready'])
    def test_stale_and_overnight(self):
        for now in (DAY+'T17:00:00Z','2026-12-24T01:10:00Z','2026-12-24T15:50:00Z'):
            self.assertFalse(fallback(event(),REPO,t(now))['ready'])
    def test_success_prevents_duplicate(self):
        row={'run_id':10,'created_at':DAY+'T15:45:00Z','report':report()}
        self.assertEqual(attempt_policy([row],DAY,'morning',t(DAY+'T16:00:00Z'))['reason'],'verified_slot_already_captured')
        row['report']=report('schedule')
        self.assertFalse(attempt_policy([row],DAY,'morning',t(DAY+'T16:30:00Z'))['ready'])
    def test_failed_and_missing_result_retry(self):
        row={'run_id':10,'created_at':DAY+'T15:45:00Z','report':None}
        self.assertFalse(attempt_policy([row],DAY,'morning',t(DAY+'T16:00:00Z'))['ready'])
        self.assertTrue(attempt_policy([row],DAY,'morning',t(DAY+'T16:05:00Z'))['ready'])
        self.assertFalse(attempt_policy([row,dict(row,run_id=11)],DAY,'morning',t(DAY+'T17:00:00Z'))['ready'])
    def test_manual_or_bad_feed_not_success(self):
        r=report('workflow_dispatch');self.assertFalse(valid_result(r,DAY,'morning'))
        r=report();r['feeds']['sip']['status']='unavailable'
        self.assertFalse(valid_result(r,DAY,'morning'))
        r=report();r['orders_submitted']=1;self.assertFalse(valid_result(r,DAY,'morning'))
        r=report();r['feeds']['iex']['quality']['valid_minutes']=0;self.assertFalse(valid_result(r,DAY,'morning'))
    def test_duplicate_attempt_metadata(self):
        a={'run_id':10,'created_at':DAY+'T15:45:00Z'}
        with self.assertRaises(ValueError):attempt_policy([a,a],DAY,'morning',t(DAY+'T16:30:00Z'))
    def test_close_requires_closed(self):
        r=report(slot='close');r['fallback_gate']['due']=DAY+'T16:35:00-05:00'
        r['captured_at']=DAY+'T16:55:00-05:00';r['through']=DAY+'T15:59:00-05:00'
        self.assertFalse(valid_result(r,DAY,'close'))
        r['status']='closed';self.assertTrue(valid_result(r,DAY,'close'))
