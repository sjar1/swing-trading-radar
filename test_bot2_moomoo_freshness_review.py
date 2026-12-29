import unittest,copy
from bot2_moomoo_freshness_review import assess,verify_archive,PATH,BRANCH,REPO
from io import BytesIO
from zipfile import ZipFile
from hashlib import sha1,sha256
import json
import test_bot2_moomoo_freshness_pilot as fixture
class FreshnessAuditTests(unittest.TestCase):
    def test_complete(self):
        r,_=fixture.FreshnessTests().simulate();self.assertEqual(assess(r),r)
    def test_partial(self):
        for kw in ({'used':1},{'fail':'quote_1'},{'revise':True,'late':True},{'after':1}):
            r,_=fixture.FreshnessTests().simulate(**kw);self.assertEqual(assess(r),r)
    def test_archive_binding(self):
        r,_=fixture.FreshnessTests().simulate()
        z=BytesIO()
        with ZipFile(z,'w') as f:f.writestr('summary.json',json.dumps(r))
        raw=z.getvalue();head='a'*40;pin='b'*40;body='pin: '+pin+'\n'
        blob=sha1(f'blob {len(body)}'.encode()+bytes([0])+body.encode()).hexdigest()
        id=12345;repo=dict(full_name=REPO,id=1)
        run=dict(id=id,run_attempt=1,head_sha=head,head_branch=BRANCH,path=PATH,event='workflow_dispatch',actor={'login':'sjar1'},repository=repo,head_repository=repo,conclusion='success',created_at=r['started_at'],run_started_at=r['started_at'],updated_at=r['finished_at'])
        art=dict(name=f'bot2-moomoo-matched-freshness-{id}',expired=False,size_in_bytes=len(raw),digest='sha256:'+sha256(raw).hexdigest(),created_at=r['finished_at'],workflow_run=dict(id=id,head_sha=head,head_branch=BRANCH,repository_id=1,head_repository_id=1))
        steps=['Gate exactly one authorized Dec29 matched freshness diagnostic','Verify immutable freshness source','Run credential-free freshness regression tests','One no-subscription matched-time diagnostic','Preserve aggregate diagnostics only']
        job=dict(run_id=id,conclusion='success',steps=[dict(name=n,conclusion='success') for n in steps])
        args=dict(expected_run=id,expected_head=head,expected_pin=pin,expected_blob=blob)
        self.assertEqual(verify_archive(raw,art,run,job,dict(sha=blob,content=body),**args),r)
        art['digest']='wrong'
        with self.assertRaises(ValueError):verify_archive(raw,art,run,job,dict(sha=blob,content=body),**args)
    def test_tamper(self):
        r,_=fixture.FreshnessTests().simulate()
        for k,v in [('moomoo_attempted',63),('admitted_for_execution',True),('roster_sha256','wrong')]:
            x=copy.deepcopy(r);x[k]=v
            with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['results']['close_label']['symbols']['DIA']['delays']['0']['candidate_available']=True
        with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['results']['close_label']['groups']['cohort']['delays']['5']['candidate_available']+=1
        with self.assertRaises(ValueError):assess(x)
if __name__=='__main__':unittest.main()
