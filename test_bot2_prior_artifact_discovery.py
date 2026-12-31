"""Pure offline fixtures: no real artifacts, network, credentials or orders."""
from copy import deepcopy
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
import unittest
from zipfile import ZIP_DEFLATED, ZipFile
from bot2_data_cohort import rank
from bot2_data_confidence import snapshot_id
from bot2_prior_artifact_discovery import (
    COLLECTOR, COLLECTOR_ID, EXPANDED, EXPANDED_ID, FROZEN_SUFFIX,
    REPO, REPO_ID, Unavailable, discover, next_roster, discover_for_snapshot,
    discover_capture_handoff)

DAY = '2026-12-29'
CUTOFF = '2026-12-30T10:00:00Z'
MARK = 'bot2-data-quality-attempt-'+DAY+'-close'
CLOSED = 'bot2-data-quality-'+DAY+'-101'
FROZEN = 'bot2-frozen-'+DAY+'-'+FROZEN_SUFFIX
PRIOR = [f'2026-12-{d:02d}T09:30:00-05:00'
         for d in (7,8,9,10,11,14,15,16,17,18,21,22,23,28)]


def pack(name, payload):
    b = BytesIO()
    with ZipFile(b, 'w', ZIP_DEFLATED) as z:
        z.writestr(name, json.dumps(payload, separators=(',', ':')))
    return b.getvalue()


def fixture_run(rid, workflow, path, event, start, end, conclusion='success'):
    return dict(id=rid, workflow_id=workflow, path=path, event=event,
                head_branch='main', status='completed', conclusion=conclusion,
                run_attempt=1, head_sha='a'*40, run_started_at=start, updated_at=end,
                repository=dict(id=REPO_ID, full_name=REPO),
                head_repository=dict(id=REPO_ID, full_name=REPO))


class DiscoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = DAY+'T'
        cls.frozen = dict(feed='iex', frozen_at=d+'06:03:00-05:00',
                          prior=PRIOR, window=dict(date=DAY, open=d+'09:30:00-05:00',
                          close=d+'16:00:00-05:00', entry_end=d+'15:15:00-05:00'),
                          volumes={f'X{i:03d}': [[1]*78]*14 for i in range(500)})
        g = dict(ready=True, reason='overdue_primary_fallback', session=DAY, slot='close',
                 due=d+'16:35:00-05:00', delay_minutes=17, upstream_run_id=102)
        cls.marker = dict(gate=g, trigger='workflow_run', run_id='101')
        defs = {}
        for group, names in [('universe', sorted(cls.frozen['volumes'])),
                             ('quality_cohort', sorted(rank(cls.frozen)))]:
            defs[group] = dict(status='ok', data=dict(version=1, feed='sip', source_session=DAY,
                            created=d+'16:53:00-05:00', opens=PRIOR[1:]+[d+'09:30:00-05:00'],
                            regular_session_added=True, symbols=len(names),
                            roster_digest=sha256(json.dumps(names,separators=(',',':')).encode()).hexdigest(),
                            digest='b'*64))
        cls.report = dict(session=DAY, status='closed', mode='PAPER_DRY_RUN', orders_submitted=0,
                          raw_retention='temporary_runner_only', through=d+'15:59:00-05:00',
                          captured_at=d+'16:53:00-05:00', snapshot_id=snapshot_id(cls.frozen),
                          quality_cohort=dict(symbols=rank(cls.frozen)), collection_trigger='workflow_run',
                          fallback_gate=g, feeds={'iex':dict(status='ok',quality=dict(valid_minutes=1,expected_minutes=195000)),
                          'sip':dict(status='ok',quality=dict(valid_minutes=1,expected_minutes=195000,
                                                             sip_prior_commitments=defs))})
        cls.bytes = {1:pack('bot2-attempt.json',cls.marker), 2:pack('summary.json',cls.report),
                     3:pack('session.json',cls.frozen)}

    def setUp(self):
        self.raw = self.bytes.copy()
        self.runs = {
            101: fixture_run(101,COLLECTOR_ID,COLLECTOR,'workflow_run',
                             DAY+'T21:52:00Z',DAY+'T22:04:10Z'),
            102: fixture_run(102,EXPANDED_ID,EXPANDED,'workflow_run',
                             DAY+'T21:51:00Z',DAY+'T21:51:55Z'),
            103: fixture_run(103,EXPANDED_ID,EXPANDED,'workflow_run',
                             DAY+'T11:00:00Z',DAY+'T11:04:10Z')}
        self.lists = {}
        for name, aid, rid, made in [(MARK,1,101,DAY+'T21:52:50Z'),
                                     (CLOSED,2,101,DAY+'T22:04:00Z'),
                                     (FROZEN,3,103,DAY+'T11:04:00Z')]:
            self.lists[name] = dict(total_count=1, artifacts=[self.artifact(name,aid,rid,made)])
        self.calls = []

    def artifact(self, name, aid, rid, made):
        raw = self.raw[aid]
        return dict(name=name, id=aid, expired=False, created_at=made,
                    size_in_bytes=len(raw), digest='sha256:'+sha256(raw).hexdigest(),
                    workflow_run=dict(id=rid,head_branch='main',head_sha='a'*40,
                                      repository_id=REPO_ID,head_repository_id=REPO_ID))

    def replace(self, name, member, payload):
        row = self.lists[name]['artifacts'][0]
        self.raw[row['id']] = pack(member,payload)
        row.update(size_in_bytes=len(self.raw[row['id']]),digest='sha256:'+sha256(self.raw[row['id']]).hexdigest())

    def fetch(self,name):
        self.calls.append(name)
        return self.lists[name]

    def go(self):
        return discover(DAY,CUTOFF,self.fetch,self.runs.__getitem__,self.raw.__getitem__)

    def test_exact_names_ignore_hundreds_of_skips(self):
        for i in range(200,240):
            self.runs[i] = fixture_run(i,COLLECTOR_ID,COLLECTOR,'workflow_run',DAY+'T23:00:00Z',DAY+'T23:01:00Z')
        a = self.go()
        self.assertEqual((a.closed_id,a.frozen_id,a.attempts),(2,3,1))
        self.assertEqual(self.calls,[MARK,CLOSED,FROZEN])
        self.assertFalse(a.summary()['history_values_verified'])

    def test_missing_marker_no_older_search(self):
        self.lists[MARK] = dict(total_count=0,artifacts=[])
        with self.assertRaisesRegex(Unavailable,'no exact close'):
            self.go()
        self.assertEqual(self.calls,[MARK])

    def test_paginated_or_over_budget_marker_listing_rejected(self):
        self.lists[MARK]['total_count']=3
        with self.assertRaisesRegex(Unavailable,'incomplete or ambiguous'): self.go()

    def test_wrong_name_and_expired(self):
        row=self.lists[MARK]['artifacts'][0]
        for edits in (dict(name=MARK+'-other'),dict(expired=True)):
            original=row.copy()
            row.update(edits)
            with self.assertRaises(Unavailable): self.go()
            row.update(original)

    def test_wrong_producer_or_rerun(self):
        r=self.runs[101]
        for edits in (dict(path=EXPANDED),dict(event='workflow_dispatch'),
                      dict(run_attempt=2),dict(head_branch='research')):
            old=r.copy();r.update(edits)
            with self.assertRaisesRegex(Unavailable,'untrusted run'): self.go()
            self.runs[101]=r=old

    def test_wrong_repository(self):
        self.lists[CLOSED]['artifacts'][0]['workflow_run']['repository_id']=99
        with self.assertRaisesRegex(Unavailable,'provenance'):self.go()

    def test_changed_archive_or_wrong_member(self):
        original=self.raw[2]
        self.raw[2]=original+b'bad'
        with self.assertRaisesRegex(Unavailable,'digest or size'):self.go()
        self.replace(CLOSED,'../summary.json',self.report)
        with self.assertRaisesRegex(Unavailable,'unsafe ZIP'):self.go()

    def test_invalid_marker_run_id(self):
        marker=deepcopy(self.marker);marker['run_id']='999'
        self.replace(MARK,'bot2-attempt.json',marker)
        with self.assertRaisesRegex(Unavailable,'marker gate'):self.go()

    def test_untrusted_fallback(self):
        self.runs[102]['conclusion']='failure'
        with self.assertRaisesRegex(Unavailable,'not successful'):self.go()

    def test_partial_or_out_of_order_publication(self):
        report=deepcopy(self.report);report['status']='partial'
        self.replace(CLOSED,'summary.json',report)
        with self.assertRaisesRegex(Unavailable,'completed close'):self.go()
        report=deepcopy(self.report);report['captured_at']=DAY+'T16:52:00-05:00'
        self.lists[MARK]['artifacts'][0]['created_at']=DAY+'T21:52:55Z'
        self.replace(CLOSED,'summary.json',report)
        with self.assertRaises(Unavailable):self.go()

    def test_frozen_after_open_rejected(self):
        self.runs[103]['updated_at']=DAY+'T15:00:00Z'
        self.lists[FROZEN]['artifacts'][0]['created_at']=DAY+'T14:31:00Z'
        with self.assertRaisesRegex(Unavailable,'pre-open'):self.go()

    def test_wrong_frozen_identity_or_missing_commitment(self):
        r=deepcopy(self.report);r['snapshot_id']='0'*64
        self.replace(CLOSED,'summary.json',r)
        with self.assertRaisesRegex(ValueError,'Invalid closed commitment'):self.go()
        r=deepcopy(self.report);r['feeds']['sip']['quality']['sip_prior_commitments'].pop('quality_cohort')
        self.replace(CLOSED,'summary.json',r)
        with self.assertRaisesRegex(Unavailable,'missing valid'):self.go()

    def test_failed_attempt_and_unique_success(self):
        self.runs[104]=fixture_run(104,COLLECTOR_ID,COLLECTOR,'workflow_run',
                                   DAY+'T21:50:00Z',DAY+'T21:51:00Z','failure')
        self.runs[105]=fixture_run(105,EXPANDED_ID,EXPANDED,'workflow_run',
                                   DAY+'T21:48:00Z',DAY+'T21:49:00Z')
        marker=deepcopy(self.marker);marker['run_id']='104';marker['gate']['upstream_run_id']=105
        self.raw[4]=pack('bot2-attempt.json',marker)
        self.lists[MARK]['artifacts'].append(self.artifact(MARK,4,104,DAY+'T21:50:50Z'))
        self.lists[MARK]['total_count']=2
        self.lists['bot2-data-quality-'+DAY+'-104']=dict(total_count=0,artifacts=[])
        self.assertEqual(self.go().attempts,2)

    def test_two_successes_are_ambiguous(self):
        self.runs[104]=fixture_run(104,COLLECTOR_ID,COLLECTOR,'workflow_run',
                                   DAY+'T21:52:00Z',DAY+'T22:04:10Z')
        marker=deepcopy(self.marker);marker['run_id']='104'
        self.raw[4]=pack('bot2-attempt.json',marker)
        self.raw[5]=self.raw[2]
        self.lists[MARK]['artifacts'].append(self.artifact(MARK,4,104,DAY+'T21:52:50Z'))
        self.lists[MARK]['total_count']=2
        n='bot2-data-quality-'+DAY+'-104'
        self.lists[n]=dict(total_count=1,artifacts=[self.artifact(n,5,104,DAY+'T22:04:00Z')])
        with self.assertRaisesRegex(Unavailable,'no unique successful'):self.go()

    def test_rollover_preserves_new_and_removed_and_zero_certification(self):
        a=self.go()
        new=dict(self.frozen)
        new['window']={k:v.replace(DAY,'2026-12-30') for k,v in self.frozen['window'].items()}
        new['frozen_at']='2026-12-30T06:03:00-05:00';new['prior']=PRIOR[1:]+[DAY+'T09:30:00-05:00']
        new['volumes']=dict(self.frozen['volumes'])
        new['volumes'].pop('X000');new['volumes']['NEW']=[[1]*78]*14
        result=next_roster(a,new)
        self.assertEqual(result['groups']['universe'],dict(overlap=499,removed=['X000'],new_unverified=['NEW'],certified_matches=0))
        self.assertFalse(result['history_values_verified'])
        # One wrong historical date cannot be papered over by a matching roster.
        new['prior'][0]='2026-12-06T09:30:00-05:00'
        with self.assertRaisesRegex(Unavailable,'incompatible'):next_roster(a,new)

    def test_integration_requires_current_snapshot_before_requests(self):
        for current in (None, self.frozen):
            with self.assertRaises(Unavailable):
                discover_for_snapshot(current,CUTOFF,self.fetch,self.runs.__getitem__,self.raw.__getitem__)
        self.assertFalse(self.calls)

    def test_integration_uses_only_actual_next_frozen_prior_dates(self):
        new=dict(self.frozen)
        new['window']={k:v.replace(DAY,'2026-12-30') for k,v in self.frozen['window'].items()}
        new['frozen_at']='2026-12-30T03:03:00-05:00'
        new['prior']=PRIOR[1:]+[DAY+'T09:30:00-05:00']
        evidence, lineage=discover_for_snapshot(new,CUTOFF,self.fetch,self.runs.__getitem__,self.raw.__getitem__)
        self.assertEqual(evidence.session,DAY)
        self.assertEqual(lineage['groups']['universe']['overlap'],500)
        self.assertFalse(lineage['history_values_verified'])

    def test_prior_day_must_precede_cutoff(self):
        with self.assertRaisesRegex(Unavailable,'prior completed'):discover(DAY,DAY+'T23:00:00Z',self.fetch,self.runs.__getitem__,self.raw.__getitem__)
        self.assertFalse(self.calls)


    def current_archive(self, *, date='2026-12-30', churn=True):
        current=deepcopy(self.frozen)
        current['window']={k:v.replace(DAY,date) for k,v in current['window'].items()}
        current['frozen_at']=date+'T03:03:00-05:00'
        current['prior']=PRIOR[1:]+[DAY+'T09:30:00-05:00']
        if churn:
            current['volumes'].pop('X000')
            current['volumes']['NEW']=[[1]*78]*14
        name=f'bot2-frozen-{date}-{FROZEN_SUFFIX}'
        self.runs[110]=fixture_run(110,EXPANDED_ID,EXPANDED,'workflow_run',
                                   date+'T08:00:00Z',date+'T08:04:10Z')
        self.raw[10]=pack('session.json',current)
        self.lists[name]=dict(total_count=1,artifacts=[self.artifact(name,10,110,date+'T08:04:00Z')])
        return name,current

    def handoff(self, cutoff=CUTOFF, day='2026-12-30'):
        return discover_capture_handoff(day,cutoff,self.fetch,self.runs.__getitem__,self.raw.__getitem__)

    def test_handoff_authenticates_both_rosters_and_keeps_unverified(self):
        name,current=self.current_archive()
        a=self.handoff()
        self.assertEqual(self.calls,[name,MARK,CLOSED,FROZEN])
        self.assertEqual(a.current_id,10)
        self.assertEqual(a.current,current)
        self.assertEqual(a.prior.closed_id,2)
        self.assertEqual(a.lineage['groups']['universe']['overlap'],499)
        self.assertEqual(a.lineage['groups']['universe']['new_unverified'],['NEW'])
        summary=a.summary()
        self.assertFalse(summary['history_values_verified'])
        self.assertFalse(summary['execution_admitted'])
        self.assertNotIn('volumes',json.dumps(summary))

    def test_handoff_missing_current_never_looks_up_prior(self):
        name,_=self.current_archive()
        self.lists[name]=dict(total_count=0,artifacts=[])
        with self.assertRaisesRegex(Unavailable,'current frozen archive unavailable'):self.handoff()
        self.assertEqual(self.calls,[name])

    def test_handoff_wrong_current_provenance_never_looks_up_prior(self):
        name,_=self.current_archive()
        self.runs[110]['run_attempt']=2
        with self.assertRaisesRegex(Unavailable,'untrusted run'):self.handoff()
        self.assertEqual(self.calls,[name])

    def test_handoff_current_digest_failure_never_looks_up_prior(self):
        name,_=self.current_archive()
        self.raw[10]+=b'bad'
        with self.assertRaisesRegex(Unavailable,'digest or size'):self.handoff()
        self.assertEqual(self.calls,[name])

    def test_handoff_late_current_rejected_even_after_close(self):
        name,_=self.current_archive()
        self.runs[110]['updated_at']='2026-12-30T15:00:00Z'
        self.lists[name]['artifacts'][0]['created_at']='2026-12-30T14:31:00Z'
        with self.assertRaisesRegex(Unavailable,'pre-open'):self.handoff('2026-12-30T23:00:00Z')
        self.assertEqual(self.calls,[name])

    def test_handoff_preexisting_snapshot_not_future_or_wrong_day(self):
        name,_=self.current_archive()
        with self.assertRaisesRegex(Unavailable,'run timing'):self.handoff('2026-12-30T08:02:00Z')
        self.calls.clear()
        with self.assertRaisesRegex(Unavailable,'current session date'):self.handoff(day=DAY)
        self.assertFalse(self.calls)

    def test_handoff_regular_window_and_exact_history(self):
        name,current=self.current_archive()
        current['window']['close']='2026-12-30T13:00:00-05:00'
        self.replace(name,'session.json',current)
        with self.assertRaisesRegex(Unavailable,'regular pre-open'):self.handoff()
        self.assertEqual(self.calls,[name])
        self.calls.clear()
        name,current=self.current_archive()
        current['prior'][0]='2026-12-06T09:30:00-05:00'
        self.replace(name,'session.json',current)
        with self.assertRaisesRegex(Unavailable,'incompatible'):self.handoff()

    def test_handoff_ambiguous_current_listing(self):
        name,_=self.current_archive()
        self.lists[name]['total_count']=2
        with self.assertRaisesRegex(Unavailable,'incomplete or ambiguous'):self.handoff()
        self.assertEqual(self.calls,[name])


if __name__=='__main__':
    unittest.main()
