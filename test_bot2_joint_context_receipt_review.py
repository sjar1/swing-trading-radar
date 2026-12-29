import copy,unittest
import test_bot2_joint_context_runner as fixtures
D=fixtures.D
from bot2_joint_context_receipt_review import summary_review,context_review,MODES
from bot2_joint_context_runner import ZERO

class IndependentReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.Coordinator.setUpClass();cls.r=fixtures.Coordinator().run_collect()[0]
        cls.meta={'snapshot_id':cls.r['snapshot_id']}
    def review(self,r):return summary_review(r,self.meta,D,self.r['session'])
    def change(self,fn):
        r=copy.deepcopy(self.r);fn(r)
        with self.assertRaises(ValueError):self.review(r)
    def test_valid_synthetic_receipt(self):
        a=self.review(self.r);self.assertEqual(a['classification'],'no_incremental_coverage')
        self.assertFalse(a['admitted_for_execution'])
    def test_wrong_snapshot(self):self.change(lambda r:r.update(snapshot_id='wrong'))
    def test_quota(self):self.change(lambda r:r['quota_after'].update(used=1))
    def test_duplicate_request(self):self.change(lambda r:r['requests'].append(r['requests'][0]))
    def test_immature_sip(self):
        def corrupt(r):
            next(x for x in r['requests'] if x['name']=='sip_0_0')['requested_at']=D.isoformat()
        self.change(corrupt)
    def test_wrong_pair_counts(self):
        self.change(lambda r:r['context']['observations']['0']['ages']['5']['universe'].update(net_pairs=1))
    def test_bad_gate(self):
        self.change(lambda r:r['context']['observations']['0']['ages']['5']['universe']['modes'][MODES[2]].update(target_coverage_pass=499))
    def test_concealed_reference_gap(self):
        self.change(lambda r:r['context'].update(reference_pairs=503))
    def test_subset(self):
        self.change(lambda r:r['context']['observations']['0']['ages']['2']['quality_cohort'].update(iex_first_fresh=27))
    def test_stale_pair(self):
        self.change(lambda r:r['context']['observations']['0']['ages']['5']['universe'].update(iex_first_fresh=498))
    def test_dia_lookahead(self):
        def corrupt(r):
            v=r['dia']['modes']['close_label']['at_cutoff']['0'];v['received_target']=not v['received_target']
        self.change(corrupt)
    def test_truncation_explicit(self):
        r=fixtures.Coordinator().run_collect(truncate=True)[0]
        self.assertEqual(self.review(r)['status'],'aggregate_consistent_diagnostic_only')
        self.assertTrue(all(v['status']=='unavailable' for v in r['dia']['attribution']['endpoints'].values()))
    def test_negative_result_not_reclassified(self):
        r=copy.deepcopy(self.r);r['status']='stopped_or_unavailable'
        self.assertEqual(self.review(r)['status'],'unavailable')
    def test_unresolved_pass_not_erased(self):
        # Corrupt risk partition while preserving total, changing reference
        # marginals. Independent sibling/horizon checks must reject it.
        def corrupt(r):
            q=r['context']['observations']['0']['ages']['5']['universe']['modes'][MODES[2]]['reference_risk']['50']
            k=next(k for k,v in q.items() if v);q[k]-=1;q['ref_unknown_proxy_pass']+=1
        self.change(corrupt)

class ArchiveProvenance(unittest.TestCase):
    def test_independent_archive_and_job_receipt(self):
        # Synthetic Dec30 data; mock the exact workflow hash only to avoid
        # retaining a duplicate workflow in the test. Live BLOB is immutable.
        import tempfile,hashlib,json,zipfile,io
        from unittest.mock import patch
        import bot2_joint_context_receipt_review as review
        import test_bot2_joint_context_dec30 as prereq
        from bot2_ranked_data_challenger import freeze
        from bot2_joint_context_runner import collect
        with tempfile.TemporaryDirectory() as tmp:
            f=prereq.Preflight();bundle=f.archive(tmp,f.setup_snapshot())
            snap,pub,meta=review.checked_frozen(*bundle);d=review.DECISION
            with patch.object(fixtures,'D',d),patch.object(fixtures,'O',review.ts(snap['window']['open'])):
                clock=fixtures.Clock(d-17*review.M);plan=freeze(snap,pub,review.PRIOR)
                r=collect(snap,pub,review.PRIOR,d,fixtures.Fake(clock,plan,'moomoo'),fixtures.Fake(clock,plan,'alp'),
                          clock=clock,sleep=clock.sleep,run_wave=fixtures.serial_wave)
            r.update(meta);self.assertEqual(r['status'],'completed_diagnostic_only')
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:z.writestr('summary.json',json.dumps(r))
            raw=b.getvalue();rid=123;aid=321;head='b'*40;repo={'full_name':review.REPO,'id':42}
            run=dict(id=rid,run_attempt=1,event='workflow_dispatch',head_branch=review.BRANCH,
                actor={'login':'sjar1'},workflow_id=472083618,path=review.WORKFLOW,head_repository=repo,repository=repo,
                created_at=(d-20*review.M).isoformat(),run_started_at=(d-20*review.M).isoformat(),head_sha=head,
                status='completed',conclusion='success',updated_at=(d+23*review.M).isoformat())
            runs={'total_count':1,'workflow_runs':[run]};name=f'bot2-moomoo-joint-context-dec30-{rid}'
            artifact=dict(id=aid,name=name,expired=False,size_in_bytes=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest(),
                created_at=(d+22*review.M).isoformat(),workflow_run=dict(id=rid,head_branch=review.BRANCH,head_sha=head,repository_id=42,head_repository_id=42))
            body='ref: '+review.PIN+'\n';blob=hashlib.sha1(('blob '+str(len(body))+'\0'+body).encode()).hexdigest()
            workflow=dict(ref=head,sha=blob,content=body)
            steps=('Verify immutable data-only source','Run credential-free isolated pilot tests and preflight','Recheck single dispatch before data access','One bounded no-subscription data-quality pilot','Preserve aggregate diagnostics only')
            job=dict(run_id=rid,name='pilot',status='completed',conclusion='success',started_at=run['run_started_at'],
                completed_at=(d+23*review.M).isoformat(),steps=[dict(name=s,conclusion='success') for s in steps])
            log=f'git checkout --progress --force {review.PIN}\nArtifact {name} successfully finalized. Artifact ID {aid}\n'
            with patch.object(review,'BLOB',blob):
                x=review.admit(raw,artifact,runs,workflow,job,log,bundle)
                self.assertEqual(x['artifact_id'],aid)
                for mode in ('digest','repeat','log','wrong_job','wrong_blob'):
                    a,rs,w,j=map(copy.deepcopy,(artifact,runs,workflow,job));l=log
                    if mode=='digest':a['digest']='sha256:'+'0'*64
                    if mode=='repeat':rs['total_count']=2
                    if mode=='log':l=''
                    if mode=='wrong_job':j['steps'][0]['conclusion']='skipped'
                    if mode=='wrong_blob':w['sha']='0'*40
                    with self.assertRaises(ValueError):review.admit(raw,a,rs,w,j,l,bundle)
