import unittest,json
from io import BytesIO
from zipfile import ZipFile
from hashlib import sha1,sha256
from unittest.mock import patch
import bot2_tiingo_dia_receipt_review as rr
from copy import deepcopy
from bot2_tiingo_dia_receipt_review import review,DECISIONS,COMBOS,S,MATURE_DELAY,DAY

def fixture(n=7,added=True):
    rows=[];events=[]
    for d in DECISIONS[:n]:
        for source,phase in COMBOS:
            t=d if phase=='live' else d+MATURE_DELAY
            events.append(dict(source=source,phase=phase,decision=d.isoformat(),requested_at=t.isoformat(),
              received_at=(t+S).isoformat(),http_status=200,result='receipt',decoded_bytes=100))
        labels={}
        for mode in ('open','close'):
            labels[mode]=dict(control_status='missing_endpoint' if added else 'pair',tiingo_status='pair',
              overlap_conflict=False,new_direction=added,control_reference='unknown' if added else 'agree',
              challenger_reference='agree',new_direction_reference='agree' if added else 'not_added',reference_status='pair',
              benchmark_vote_only={str(k):dict(control=None,challenger=None,reference=None,new_false_pass=False,new_pass_unknown_reference=False) for k in (3,4)},
              repeat=dict(first_status='pair',later_status='pair',first_endpoint_volume_states=['positive','explicit_zero'],
                          prices_stable=True,direction_stable=True))
        rows.append(dict(schema='bot2_dia_price_context_shadow_v1',decision=d.isoformat(),shadow_cutoff=(d+5*S).isoformat(),
            labels=labels,price_finality_verified=False,raw_values_retained=False,execution_admitted=False,orders_submitted=0))
    return dict(schema='bot2_tiingo_dia_live_v1',session_date=DAY,status='completed_diagnostic' if n==7 else 'unavailable',
       failure=None if n==7 else 'stop',expected_decisions=7,completed_decisions=n,rows=rows,request_events=events,
       request_count=len(events),raw_data_retained=False,orders_submitted=0,execution_admitted=False,full_sip_equivalent=False)

class ReviewTests(unittest.TestCase):
    def test_complete(self):
        r=review(fixture());self.assertEqual(r['labels']['open']['added_certified'],7)
        self.assertEqual(r['labels']['open']['timings']['0']['certified_added_upper'],0)
        self.assertEqual(r['labels']['open']['timings']['2']['certified_added_upper'],7)
        self.assertFalse(r['labels']['open']['promotion_eligible'])
    def test_missing_not_flat(self):
        r=review(fixture(2));self.assertEqual(r['labels']['open']['missing_decisions'],5)
        self.assertEqual(r['labels']['open']['added_certified'],2)
    def test_no_receipts(self):
        r=review(fixture(0));self.assertEqual(r['labels']['open']['independent_sessions'],0)
    def test_control_not_overridden(self):
        r=review(fixture(7,False));self.assertEqual(r['labels']['open']['added'],0)
    def test_late_trace_conservative(self):
        r=fixture();r['request_events'][0]['received_at']=(DECISIONS[0]+5*S).isoformat()
        self.assertEqual(review(r)['labels']['open']['added_certified'],6)
    def test_unstable_and_unknown_reference(self):
        r=fixture();x=r['rows'][0]['labels']['open'];x['repeat']['direction_stable']=False
        y=r['rows'][1]['labels']['open'];y.update(reference_status='missing_endpoint',challenger_reference='unknown',new_direction_reference='unknown')
        z=review(r)['labels']['open'];self.assertEqual((z['added_certified'],z['added_unknown'],z['added_unstable']),(5,1,1))
    def test_conflict_not_added(self):
        r=fixture();r['rows'][0]['labels']['open']['overlap_conflict']=True
        with self.assertRaisesRegex(ValueError,'false additional'):review(r)
    def test_no_vote_without_full_context(self):
        r=fixture();r['rows'][0]['labels']['open']['benchmark_vote_only']['3']['challenger']=True
        with self.assertRaisesRegex(ValueError,'unsupported benchmark'):review(r)
    def test_duplicate_request(self):
        r=fixture();r['request_events'][1]=deepcopy(r['request_events'][0])
        with self.assertRaisesRegex(ValueError,'repeated'):review(r)
    def test_wrong_request_time(self):
        r=fixture();r['request_events'][0]['requested_at']=(DECISIONS[0]+2*S).isoformat()
        with self.assertRaisesRegex(ValueError,'window'):review(r)
    def test_unobserved_wave(self):
        r=fixture(2);r['request_events'].pop();r['request_count']-=1
        with self.assertRaisesRegex(ValueError,'missing completed wave'):review(r)
    def test_label_mismatch(self):
        r=fixture();r['rows'][0]['labels']['open']['repeat']['first_status']='invalid'
        with self.assertRaisesRegex(ValueError,'revision'):review(r)
    def test_incorrect_completion(self):
        r=fixture(1);r.update(status='completed_diagnostic',failure=None)
        with self.assertRaisesRegex(ValueError,'false completion'):review(r)
    def test_wrong_day(self):
        r=fixture();r['session_date']='2026-12-29'
        with self.assertRaises(ValueError):review(r)
    def test_no_raw_fields(self):
        r=fixture();r['rows'][0]['labels']['open']['raw_prices']=[1,2]
        with self.assertRaisesRegex(ValueError,'unexpected fields'):review(r)

class AdmissionTests(unittest.TestCase):
    def bundle(self):
        body='synthetic workflow'; b=body.encode(); blob=sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
        r0=dict(workflow_id=473452607,path=rr.PATH,head_branch=rr.BRANCH,head_repository=dict(full_name=rr.REPO),
                actor=dict(login='sjar1'),event='workflow_dispatch',run_attempt=1,status='completed',conclusion='success')
        prev=[dict(r0,id=k,head_sha=v) for k,v in rr.PREVIOUS.items()]
        rid=99; start=rr.LAUNCH.isoformat();end=(DECISIONS[-1]+MATURE_DELAY+10*S).isoformat()
        row=dict(r0,id=rid,head_sha='a'*40,created_at=start,run_started_at=start,updated_at=end)
        runs=dict(total_count=4,workflow_runs=prev+[row])
        w=dict(content=body,sha=blob,ref=row['head_sha'])
        name='bot2-tiingo-dia-live-99'; buf=BytesIO()
        with ZipFile(buf,'w') as z:z.writestr('summary.json',json.dumps(fixture()))
        raw=buf.getvalue()
        a=dict(name=name,expired=False,id=42,workflow_run=dict(id=rid,head_sha=row['head_sha'],head_branch=rr.BRANCH,
            repository_id=1461639140,head_repository_id=1461639140),created_at=end,size_in_bytes=len(raw),
            digest='sha256:'+sha256(raw).hexdigest())
        j=dict(run_id=rid,conclusion='success',name='pilot',steps=[dict(name=k,conclusion='success') for k in (
            'Verify fourth and only December 30 owner-authorized dispatch','Run actions/checkout@v4',
            'Verify immutable source and run isolated credential-free tests','Recheck four exact dispatches before credential use',
            'Compare seven fixed DIA decisions with mature SIP and Tiingo rereads','Retain operational counts only')])
        log='git checkout --progress --force '+rr.PIN+'\nArtifact '+name+'.zip successfully finalized. Artifact ID 42\n'
        return blob,[raw,a,runs,w,j,log]
    def test_admit_authenticates(self):
        blob,bundle=self.bundle()
        with patch.object(rr,'BLOB',blob):
            self.assertEqual(rr.admit(*bundle)['artifact_id'],42)
    def test_bad_digest(self):
        blob,bundle=self.bundle();bundle[1]['digest']='sha256:'+'0'*64
        with patch.object(rr,'BLOB',blob),self.assertRaisesRegex(ValueError,'artifact provenance'):rr.admit(*bundle)
    def test_wrong_checkout(self):
        blob,bundle=self.bundle();bundle[-1]=bundle[-1].replace(rr.PIN,'0'*40)
        with patch.object(rr,'BLOB',blob),self.assertRaisesRegex(ValueError,'actual source'):rr.admit(*bundle)
    def test_dispatch_duplicate(self):
        blob,bundle=self.bundle();bundle[2]['workflow_runs'][0]['id']=99
        with patch.object(rr,'BLOB',blob),self.assertRaisesRegex(ValueError,'prior dispatch'):rr.admit(*bundle)

if __name__=='__main__':unittest.main()
