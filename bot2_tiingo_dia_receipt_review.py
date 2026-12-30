"""Offline independent Dec30 DIA shadow receipt audit, never a trading gate.

Two label hypotheses remain separate. The request trace bounds availability,
not finality; later SIP and rereads only score earlier observations. The seven
decision boundaries are correlated within one day, not independent sessions.
"""
from collections import Counter
from hashlib import sha256,sha1
from io import BytesIO
import json,re
from zipfile import ZipFile
from bot2_data_confidence import timestamp as ts
from bot2_tiingo_dia_live_pilot import DAY,DECISIONS,MATURE_DELAY,LAUNCH,S,MAX_BYTES
from bot2_tiingo_benchmark_pilot import unique,bad_constant

REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
PATH='.github/workflows/bot2-tiingo-benchmark-pilot.yml'
BLOB='92915960e72b360e3507ac58e271e537359e2a55'
PIN='125d08f1e1be404ea261b0c0bf5bdaa89086f038'
PREVIOUS={52600867903:'c576d28256318db8f7bf1e7c36027318e3740c8a',
          52601624792:'bc57485c370d14a5bd58d47c8fb8c15e95cdd497',
          52602851152:'44cc15e522c48dddb0c49f520d8d28fec8d80298'}
COMBOS=(('tiingo','live'),('iex','live'),('tiingo','mature'),('sip','mature'))
STATUS=('pair','missing','missing_endpoint','invalid','not_asof')
MODES=('open','close')
MATCH=('agree','disagree','unknown')

def require(v,why):
    if not v:raise ValueError(why)

def count(v,n):
    return type(v) is int and 0<=v<=n

def exact(x,keys):
    require(isinstance(x,dict) and set(x)==set(keys),'unexpected fields')

def trace(r):
    events=r['request_events']; require(isinstance(events,list) and count(r['request_count'],28)
           and len(events)==r['request_count'],'request count')
    seen={}
    for e in events:
        exact(e,('source','phase','decision','requested_at','received_at','http_status','result','decoded_bytes'))
        d=ts(e['decision']);pair=e['source'],e['phase'];k=(d,*pair)
        require(d in DECISIONS and pair in COMBOS and k not in seen,'scope or repeated request')
        start=ts(e['requested_at']);end=ts(e['received_at'])
        anchor=d if pair[1]=='live' else d+MATURE_DELAY
        require(anchor<=start<anchor+(2 if pair[1]=='live' else 10)*S and start<=end,
                'request outside fixed window')
        require(count(e['decoded_bytes'],MAX_BYTES+1) and e['result'] in ('receipt','unavailable'),
                'request result')
        ok=e['result']=='receipt'
        require(not ok or (e['http_status']==200 and 0<e['decoded_bytes']<=MAX_BYTES),'invalid successful receipt')
        seen[k]=(start,end,ok)
    return seen

def review(r):
    exact(r,('schema','session_date','status','failure','expected_decisions','completed_decisions','rows',
             'request_events','request_count','raw_data_retained','orders_submitted','execution_admitted','full_sip_equivalent'))
    require(r['schema']=='bot2_tiingo_dia_live_v1' and r['session_date']==DAY
            and r['expected_decisions']==7 and count(r['completed_decisions'],7)
            and isinstance(r['rows'],list) and len(r['rows'])==r['completed_decisions']
            and r['status'] in ('completed_diagnostic','unavailable')
            and all(r[k] is False for k in ('raw_data_retained','execution_admitted','full_sip_equivalent'))
            and type(r['orders_submitted']) is int and r['orders_submitted']==0,'unsafe receipt')
    seen=trace(r)
    if r['status']=='completed_diagnostic':
        require(r['failure'] is None and len(r['rows'])==7 and len(seen)==28
                and all(v[2] for v in seen.values()),'false completion')
    else:
        require(isinstance(r['failure'],str) and bool(r['failure']),'missing failure')
    results={m:Counter() for m in MODES}
    timing={m:{str(l):Counter() for l in (0,2,5)} for m in MODES}
    for d,row in zip(DECISIONS,r['rows']):
        exact(row,('schema','decision','shadow_cutoff','labels','price_finality_verified','raw_values_retained','execution_admitted','orders_submitted'))
        require(row['schema']=='bot2_dia_price_context_shadow_v1' and ts(row['decision'])==d
                and ts(row['shadow_cutoff'])==d+5*S and all(row[k] is False for k in ('price_finality_verified','raw_values_retained','execution_admitted'))
                and type(row['orders_submitted']) is int and row['orders_submitted']==0,'invalid decision row')
        require(all((d,*p) in seen and seen[d,*p][2] for p in COMBOS),'missing completed wave')
        exact(row['labels'],MODES)
        for mode,x in row['labels'].items():
            exact(x,('control_status','tiingo_status','overlap_conflict','new_direction','control_reference',
                     'challenger_reference','new_direction_reference','reference_status','benchmark_vote_only','repeat'))
            bs,cs,rs=(x[k] for k in ('control_status','tiingo_status','reference_status'))
            require(bs in STATUS and cs in STATUS and rs in STATUS and type(x['new_direction']) is bool
                    and type(x['overlap_conflict']) is bool,'invalid statuses')
            added=bs in ('missing','missing_endpoint','not_asof') and cs=='pair' and not x['overlap_conflict']
            require(x['new_direction']==added,'false additional direction')
            for k,known in [('control_reference',bs=='pair' and rs=='pair'),
                           ('challenger_reference',(bs=='pair' or added) and rs=='pair')]:
                require(x[k] in (('agree','disagree') if known else ('unknown',)),'inconsistent reference outcome')
            require(x['new_direction_reference']==(x['challenger_reference'] if added else 'not_added'),
                    'inconsistent incremental reference')
            if bs=='pair':require(x['control_reference']==x['challenger_reference'],'control overridden')
            exact(x['benchmark_vote_only'],('3','4'))
            for v in x['benchmark_vote_only'].values():
                require(v==dict(control=None,challenger=None,reference=None,new_false_pass=False,new_pass_unknown_reference=False),
                        'unsupported benchmark vote')
            repeat=x['repeat'];exact(repeat,('first_status','later_status','first_endpoint_volume_states','prices_stable','direction_stable'))
            states=repeat['first_endpoint_volume_states']
            require(repeat['first_status']==cs and repeat['later_status'] in STATUS and isinstance(states,list)
                    and len(states)==2 and all(s in ('positive','explicit_zero','unavailable_or_invalid') for s in states),
                    'invalid revision states')
            stable_known=cs=='pair' and repeat['later_status']=='pair'
            require(all(type(repeat[k]) is bool if stable_known else repeat[k] is None for k in ('prices_stable','direction_stable')),
                    'unsupported stability claim')
            # Trace end is a conservative bound on internal receive time; if it
            # crosses the cutoff, withhold certification rather than rewrite it.
            t=seen[d,'tiingo','live'][1];i=seen[d,'iex','live'][1]
            timely=t<d+5*S and i<d+5*S
            q=results[mode];q['control_pairs']+=bs=='pair';q['candidate_pairs']+=cs=='pair';q['added']+=added
            if added:
                q['added_'+x['new_direction_reference']]+=1
                q['added_trace_timely']+=timely
                q['added_revision_stable']+=repeat['prices_stable'] is True and repeat['direction_stable'] is True
                q['added_certified']+=timely and x['new_direction_reference']=='agree' and repeat['prices_stable'] is True and repeat['direction_stable'] is True
                q['added_unstable']+=repeat['prices_stable'] is False or repeat['direction_stable'] is False
            q['overlap_conflicts']+=x['overlap_conflict']
            for lag in (0,2,5):
                z=timing[mode][str(lag)]
                z['trace_timely_pairs']+=t<d+lag*S and i<d+lag*S
                # Earlier cutoffs cannot certify a signal if either receipt was later.
                # No claim that the candidate at 5s is a different earlier bar.
                z['certified_added_upper']+=added and x['new_direction_reference']=='agree' and repeat['prices_stable'] is True and repeat['direction_stable'] is True and t<d+lag*S and i<d+lag*S
    out={}
    for m,q in results.items():
        row={k:q[k] for k in ('control_pairs','candidate_pairs','added','added_agree','added_disagree','added_unknown',
            'added_trace_timely','added_revision_stable','added_certified','added_unstable','overlap_conflicts')}
        row.update(expected=7,observed=len(r['rows']),missing_decisions=7-len(r['rows']),
                   timings={l:{k:z[k] for k in ('trace_timely_pairs','certified_added_upper')} for l,z in timing[m].items()},
                   promotion_eligible=False,independent_sessions=int(bool(r['rows'])))
        out[m]=row
    return dict(status=r['status'],session=DAY,labels=out,request_count=len(seen),
                benchmark_vote_validation='unavailable',execution_admitted=False,orders_submitted=0,
                caveat='Single-day feasibility. End-time bounds are conservative; no exact earlier signal replay, finality, full-market, or profitability proof.')

def admit(raw,artifact,runs,workflow,job,log):
    """Caller fetches immutable workflow, exact dispatch listing and job log."""
    require(runs.get('total_count')==4 and len(runs.get('workflow_runs',[]))==4,'dispatch count')
    by={r['id']:r for r in runs['workflow_runs']};require(len(by)==4 and set(PREVIOUS)<=set(by),'prior dispatch IDs')
    rid=next(iter(set(by)-set(PREVIOUS)));r=by[rid]
    for k,v in by.items():
        require(v['workflow_id']==473452607 and v['path']==PATH and v['head_branch']==BRANCH
                and v['head_repository']['full_name']==REPO and v['actor']['login']=='sjar1'
                and v['event']=='workflow_dispatch' and v['run_attempt']==1 and v['status']=='completed'
                and v['conclusion']=='success','untrusted dispatch')
        if k in PREVIOUS:require(v['head_sha']==PREVIOUS[k],'prior head changed')
    require(LAUNCH<=ts(r['created_at'])<LAUNCH+13*60*S,'launch outside approval')
    b=workflow['content'].encode();blob=sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
    require(workflow['ref']==r['head_sha'] and workflow['sha']==blob==BLOB,'wrong immutable workflow')
    name='bot2-tiingo-dia-live-'+str(rid);m=artifact['workflow_run']
    require(artifact['name']==name and artifact['expired'] is False and m['id']==rid and m['head_sha']==r['head_sha']
            and m['head_branch']==BRANCH and m['repository_id']==m['head_repository_id']==1461639140
            and isinstance(raw,bytes) and 0<len(raw)<=1_000_000 and len(raw)==artifact['size_in_bytes']
            and artifact['digest']=='sha256:'+sha256(raw).hexdigest()
            and ts(r['run_started_at'])<=ts(artifact['created_at'])<=ts(r['updated_at']),'artifact provenance')
    require(job['run_id']==rid and job['conclusion']=='success' and job['name']=='pilot','wrong job')
    steps=('Verify fourth and only December 30 owner-authorized dispatch','Run actions/checkout@v4',
           'Verify immutable source and run isolated credential-free tests','Recheck four exact dispatches before credential use',
           'Compare seven fixed DIA decisions with mature SIP and Tiingo rereads','Retain operational counts only')
    require(all(any(s['name']==k and s['conclusion']=='success' for s in job['steps']) for k in steps),'incomplete job')
    require(re.search(r'git checkout --progress --force '+PIN+r'(?:\s|$)',log) and re.search(r'Artifact '+re.escape(name)+r'(?:\.zip)? (?:has been successfully uploaded!.*|successfully finalized\. )Artifact ID '+str(artifact['id'])+r'(?:\s|$)',log),'missing actual source or upload')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=1_000_000
                and not z.getinfo('summary.json').flag_bits&1,'unsafe ZIP')
        receipt=json.loads(z.read('summary.json'),object_pairs_hook=unique,parse_constant=bad_constant)
    result=review(receipt)
    require(all(ts(e['received_at'])<=ts(artifact['created_at']) for e in receipt['request_events']),'receipt after publication')
    return dict(result,artifact_id=artifact['id'],run_id=rid)
