import copy
from hashlib import sha1,sha256
from io import BytesIO
import json
import unittest
from zipfile import ZipFile
from bot2_holdout_intake import admit,batch,REPO,WORKFLOW_ID
import test_bot2_profit_robustness as p


def zipped(name,body):
    buff=BytesIO()
    with ZipFile(buff,'w') as z:z.writestr(name,body)
    return buff.getvalue()


def fixture():
    m=p.manifest();day=m['regular_evaluation_sessions'][0];r=p.closed(day);r['frozen_at']=day+'T08:00:00-05:00'
    raw=zipped(day+'-iex-closed.json',json.dumps(r));name='bot2-closed-'+day+'-'+m['artifact_name_suffix'];pin=m['checkout_revision'];head='3'*40
    run=dict(id=1,workflow_id=WORKFLOW_ID,path=m['workflow_path'],head_branch='main',head_sha=head,status='completed',conclusion='success',run_attempt=1,
             repository=dict(full_name=REPO,id=42),head_repository=dict(full_name=REPO,id=42),run_started_at=day+'T21:00:01Z',updated_at=day+'T21:10:00Z')
    a=dict(id=2,name=name,expired=False,workflow_run=dict(id=1,head_branch='main',head_sha=head,repository_id=42,head_repository_id=42),
           size_in_bytes=len(raw),digest='sha256:'+sha256(raw).hexdigest(),created_at=day+'T21:09:00Z')
    body='name: Bot 2 expanded research\n    - uses: actions/checkout@v4\n      with:\n        ref: '+pin+'\n';enc=body.encode();w=dict(content=body,ref=head,sha=sha1(('blob '+str(len(enc))+'\0').encode()+enc).hexdigest())
    j=dict(id=3,run_id=1,status='completed',name='collect',conclusion='success',steps=[dict(name=k,conclusion='success') for k in ('Run actions/checkout@v4','Replay completed IEX bars','Run actions/upload-artifact@v4')])
    log='[command]/usr/bin/git checkout --progress --force '+pin+'\nArtifact '+name+' has been successfully uploaded! Final size is '+str(len(raw))+' bytes. Artifact ID 2\n'
    return day,m,raw,a,run,w,j,log


class HoldoutIntake(unittest.TestCase):
    def test_valid_authenticated_archive_and_no_new_selection(self):
        day,m,*args=fixture();item=admit(day,m,*args);z=batch([item],m)
        self.assertEqual(z['closed_sessions'],[day]);self.assertEqual(len(z['variants']),24)
        self.assertEqual(z['variants']['spread']['completed'],1);self.assertFalse(z['family_inference_available'])
        self.assertEqual(len(z['missing_sessions']),19)
        self.assertIsNone(batch([],m)['variants']['spread']['net_cents'])

    def test_wrong_digest_revision_repository_rerun_and_log_rejected(self):
        for change in ('digest','pin','head','try','repo','log','early','job','shortened'):
            day,m,raw,a,r,w,j,l=fixture()
            if change=='digest':a['digest']='sha256:'+'0'*64
            elif change=='pin':w['content']=w['content'].replace(m['checkout_revision'],'5'*40)
            elif change=='head':w['ref']='5'*40
            elif change=='try':r['run_attempt']=2
            elif change=='repo':r['head_repository']['full_name']='other/repo'
            elif change=='log':l=l.replace('Artifact ID 2','Artifact ID 5')
            elif change=='early':a['created_at']=day+'T20:59:00Z'
            elif change=='job':j['run_id']=5
            else:m['shortened_sessions_report_separately']=[day]
            with self.subTest(change=change),self.assertRaises(ValueError):admit(day,m,raw,a,r,w,j,l)

    def test_duplicate_json_wrong_members_partial_or_late_frozen(self):
        for change in ('duplicate','wrong_name','partial','late'):
            day,m,raw,a,r,w,j,l=fixture();report=p.closed(day);report['frozen_at']=day+'T08:20:00-05:00'
            if change=='partial':report['status']='partial'
            elif change=='late':report['frozen_at']=day+'T10:00:00-05:00'
            body=json.dumps(report)
            if change=='duplicate':body=body[:-1]+',"session":"'+day+'"}'
            raw=zipped('wrong.json' if change=='wrong_name' else day+'-iex-closed.json',body)
            a.update(size_in_bytes=len(raw),digest='sha256:'+sha256(raw).hexdigest())
            with self.subTest(change=change),self.assertRaises(ValueError):admit(day,m,raw,a,r,w,j,l)
