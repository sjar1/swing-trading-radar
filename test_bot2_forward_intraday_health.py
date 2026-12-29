import copy,hashlib,io,json,unittest,zipfile
from datetime import datetime,timedelta
from unittest.mock import patch
import bot2_forward_intraday_health as h

DAY='2026-12-29';O=datetime.fromisoformat(DAY+'T09:30:00-05:00')
N=O+120*h.M;PUB=N+h.M
def iso(t):return t.isoformat()

def fixture(now=N):
    # Deliberately different matched / own cutoffs; no equality assumption for IEX.
    scan=now-timedelta(seconds=1);end=now-h.M;shared=now-21*h.M
    d=dict(mode='PAPER_DRY_RUN',orders_submitted=0)
    live=dict(d,generated_at=iso(scan),session=dict(date=DAY,open=iso(O),close=iso(O+390*h.M)),
        universe_size=6,status='scanned',signals=[],
        diagnostics=[dict(symbol=s,reason='no_usable_bar_feed',bar_feed_checks={'iex':'stale_completed_bars','sip':'feed_http_403'},
                          feed_observations={'iex':{'latest_bar_time':iso(end)}}) for s in h.LIVE],
        historical_sip_replay=dict(mode='historical_sip_replay',orders_submitted=0,cutoff=iso(now-16*h.M),
                            symbols={'BOX':{'signals':[dict(bar_time=iso(O+30*h.M),strategy='vwap_reclaim')]}}))
    def feed(f):
        a=dict(current=24,continuous=5,usable=4 if f=='IEX' else 6)
        # Usable session-bar rule and continuous-23 measure are distinct.
        return dict(status='partial',through=iso(end if f=='IEX' else shared),shared_cutoff=iso(shared),
            shared_usable=list(h.ROSTER[2:5] if f=='IEX' else h.ROSTER[:6]),available=54,current=24,
            coverage_check=dict(before=dict(a),after=dict(a),recovered={},absent=['DV','RAMP'],missing_proxy=['DIA'] if f=='IEX' else []),
            rows=[],trials=[])
    f=dict(d,as_of=iso(now),days={DAY+' '+x:feed(x) for x in ('IEX','SIP')})
    art=dict(id=1,name='bot2-read-only-scan',expired=False,created_at=iso(now+h.M))
    return live,f,art

def archive(live,forward,art):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('intraday_engine.json',json.dumps(live));z.writestr('bot2_forward.json',json.dumps(forward))
    raw=b.getvalue();a=dict(art,size_in_bytes=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest())
    return raw,a

class HealthTests(unittest.TestCase):
    def test_matched_partitions_and_no_trade_claim(self):
        x=h.review(*fixture(),DAY)
        self.assertEqual(x['partition'],dict(both=3,iex_only=0,sip_only=3,neither=50))
        r=h.compare([x]);self.assertEqual(r['requested'],56)
        self.assertEqual(r['per_feed']['iex']['always_absent'],['DV','RAMP'])
        self.assertFalse(r['admitted_for_execution'])
    def test_same_day_not_independent_dedup_historical(self):
        a=h.review(*fixture(),DAY)
        b=list(fixture(N+10*h.M));b[2]['id']=2
        r=h.compare([a,h.review(*b,DAY)])
        self.assertEqual(r['distinct_regular_sessions'],1)
        self.assertEqual(r['distinct_historical_signal_count'],1)
        self.assertEqual(r['live_symbol_scans'],12)
    def test_reject_duplicate_receipt(self):
        a=h.review(*fixture(),DAY)
        with self.assertRaises(ValueError):h.compare([a,a])
    def test_reject_unmatched_cutoff(self):
        l,f,a=fixture();f['days'][DAY+' SIP']['shared_cutoff']=iso(N-22*h.M)
        with self.assertRaises(ValueError):h.review(l,f,a,DAY)
    def test_reject_hidden_absence(self):
        l,f,a=fixture();f['days'][DAY+' SIP']['shared_usable'][0]='RAMP'
        with self.assertRaises(ValueError):h.review(l,f,a,DAY)
    def test_retry_missing_witness(self):
        l,f,a=fixture();f['days'][DAY+' SIP']['coverage_check']['before']['usable']-=1
        with self.assertRaises(ValueError):h.review(l,f,a,DAY)
    def test_live_signal_not_folded_into_failures(self):
        l,f,a=fixture();l['signals']=[{'symbol':'BOX'}]
        with self.assertRaises(ValueError):h.review(l,f,a,DAY)
    def test_reject_historical_lookahead(self):
        l,f,a=fixture();l['historical_sip_replay']['cutoff']=iso(N)
        with self.assertRaises(ValueError):h.review(l,f,a,DAY)
    def test_digest(self):
        raw,a=archive(*fixture())
        h.load(raw,a)
        a['digest']='sha256:'+'0'*64
        with self.assertRaises(ValueError):h.load(raw,a)
    def test_admit_and_wrong_attempt(self):
        raw,art=archive(*fixture());repo={'full_name':'sjar1/swing-trading-radar','id':44}
        rid=12;head='a'*40
        run=dict(id=rid,workflow_id=455381634,path='.github/workflows/bot2-strategy-validation.yml',
            head_branch='main',run_attempt=1,event='workflow_run',status='completed',conclusion='success',
            repository=repo,head_repository=repo,head_sha=head,run_started_at=iso(N-2*h.M),updated_at=iso(N+2*h.M))
        art.update(workflow_run=dict(id=rid,head_branch='main',head_sha=head,repository_id=44,head_repository_id=44))
        body='ref: '+h.PIN+'\n';blob=hashlib.sha1(('blob '+str(len(body))+'\0'+body).encode()).hexdigest()
        workflow=dict(ref=head,content=body,sha=blob)
        job=dict(run_id=rid,name='scan',status='completed',conclusion='success',started_at=iso(N-2*h.M),completed_at=iso(N+2*h.M),
                 steps=[dict(name=x,conclusion='success') for x in ('Run actions/checkout@v4','Scan strategy without submitting orders','Record fixed strategy observations without execution','Run actions/upload-artifact@v4')])
        log=f'git checkout --progress --force {h.PIN}\nArtifact bot2-read-only-scan.zip successfully finalized. Artifact ID 1\n'
        with patch.object(h,'WORKFLOW_BLOB',blob):
            self.assertEqual(h.admit(DAY,raw,art,run,workflow,job,log)['artifact_id'],1)
            for k in ('attempt','step','log','blob'):
                r,j,w=map(copy.deepcopy,(run,job,workflow));l=log
                if k=='attempt':r['run_attempt']=2
                if k=='step':j['steps'][2]['conclusion']='skipped'
                if k=='log':l=''
                if k=='blob':w['sha']='b'*40
                with self.assertRaises(ValueError):h.admit(DAY,raw,art,r,w,j,l)
