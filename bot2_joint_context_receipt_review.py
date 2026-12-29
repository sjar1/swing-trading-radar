"""Independent aggregate audit of the one authorized Dec30 quote pilot.

No transport, dispatch, credentials, or reconstructed prices. Caller supplies
trusted GitHub metadata/documents and exact ZIP bytes. Arithmetic checks are
necessary, not independent verification of the provider's raw quote values.
The registered runner and workflow remain immutable.
"""
from datetime import timedelta
from hashlib import sha1,sha256
from io import BytesIO
from zipfile import ZipFile
import json,re
from bot2_data_confidence import timestamp as ts
from bot2_holdout_intake import unique_object,invalid_constant
from bot2_joint_context_dec30 import DAY,DECISION,PRIOR,REPO,BRANCH,WORKFLOW,guard,checked_frozen
from bot2_peer_breadth import CELLS,THRESHOLDS
from bot2_joint_context_runner import ZERO

PIN='ecfc0df88e3ea1c4053bfc9c2d17c12cf663c97a'
BLOB='31d391f04ab320238ff3c8cbdc5863b224e43ff2'
VERSION='bot2_joint_context_pilot_v1'
S=timedelta(seconds=1);M=60*S
GROUPS={'universe':500,'prior250':250,'quality_cohort':26,'benchmarks':4}
MODES=('iex_quote_envelope','moomoo_regular_price','conflict_veto_union')
AGES=(2,5,15,30);LAGS=(0,2,5)
STATES=('both_missing','moomoo_only','iex_only','agree','conflict')
REF=('both_missing','context_missing','reference_missing','agree','disagree')
FRESH=('iex_first_fresh','iex_last_fresh','moomoo_first_fresh','moomoo_last_fresh')
QUOTE=('late_receipt','missing_quote','invalid_timestamp','invalid_quote','narrow_quote','wide_quote','unrequested')

def require(ok,why):
    if not ok:raise ValueError(why)
def count(x,n):return type(x) is int and 0<=x<=n
def keys(x,k):require(isinstance(x,dict) and set(x)==set(k),'unexpected field set')
def part(x,k,n,exact=False):
    require(isinstance(x,dict) and set(x)<=set(k) and (not exact or set(x)==set(k))
            and all(count(v,n) for v in x.values()) and sum(x.values())==n,'count partition')
    return dict((k,x.get(k,0)) for k in k)
def margins(x,side):
    return tuple(sum(x[k] for k in CELLS if (k.startswith('ref_'+s+'_') if side=='ref' else k.endswith('_proxy_'+s))) for s in ('pass','fail','unknown'))

def _group(g,n,universe,bench,ref_margins):
    require(g['expected']==n and all(count(g[k],n) for k in FRESH),'invalid scope or freshness')
    p=part(g['pair_partition'],STATES,n,True)
    i=p['iex_only']+p['agree']+p['conflict'];m=p['moomoo_only']+p['agree']+p['conflict'];u=p['agree']+p['iex_only']+p['moomoo_only']
    require(i<=min(g[k] for k in FRESH[:2]) and m<=min(g[k] for k in FRESH[2:]),'pair exceeds fresh endpoint')
    require(type(g['net_pairs']) is int and g['additions']==p['moomoo_only'] and g['conflict_losses']==p['conflict'] and g['net_pairs']==u-i,'union algebra')
    added=part(g['added_reference'],('agree','disagree','reference_unknown'),p['moomoo_only'])
    keys(g['modes'],MODES);references=[];observed={}
    for label,pairs in zip(MODES,(i,m,u)):
        row=g['modes'][label];require(row['paired']==pairs,'mode pair algebra')
        r=part(row['reference_partition'],REF,n)
        require(r['reference_missing']+r['agree']+r['disagree']==pairs,'reference pairing algebra')
        references.append(r['context_missing']+r['agree']+r['disagree'])
        if label==MODES[2]:
            require(all(added[k]<=r[k] for k in ('agree','disagree')) and added['reference_unknown']<=r['reference_missing'],'added reference outside union')
        if bench:
            require('target_coverage_pass' not in row and 'reference_risk' not in row,'benchmarks not breadth targets')
            continue
        total=universe['modes'][label]['paired'];gate=row['target_coverage_pass']
        lo=hi=0 if total<375 else n
        if total==375:lo=max(0,n-375);hi=min(n,125)
        require(count(gate,n) and lo<=gate<=hi,'leave-one-out gate bound')
        keys(row['reference_risk'],map(str,THRESHOLDS));prev=None
        for threshold in THRESHOLDS:
            t=str(threshold);q=part(row['reference_risk'][t],CELLS,n,True);rm=margins(q,'ref');pm=margins(q,'proxy')
            require(pm[0]+pm[1]<=gate,'proxy classification exceeds coverage')
            if prev:
                require(rm[0]<=prev[0][0] and rm[1]>=prev[0][1] and pm[0]<=prev[1][0] and pm[1]>=prev[1][1],'threshold monotonicity')
            prev=(rm,pm);require(t not in ref_margins or ref_margins[t]==rm,'mature reference margins changed')
            ref_margins[t]=rm
        observed[label]=row['paired']
    require(len(set(references))==1,'mature reference count changed')
    return references[0]

def context_review(c,session,snapshot_id,decision):
    require(c['version']==VERSION and c['session']==session and c['snapshot_id']==snapshot_id and ts(c['decision'])==decision
            and c['fixed_primary_lag']==0 and c['fixed_primary_age']==5 and c['reference_expected']==504 and count(c['reference_pairs'],504),'wrong context scope')
    for k in ('historical_raw_retained','source_volume_combined','national_bbo_verified','minute_bar_recovery_claimed','admitted_for_execution'):
        require(c[k] is False,'unsupported source/permission claim')
    require(c['network_calls']==0 and c['orders_submitted']==0,'offline reducer side effect')
    obs=c['observations'];keys(obs,map(str,LAGS));rm={g:{} for g in GROUPS};references={}
    for lag in LAGS:
        o=obs[str(lag)];keys(o['ages'],map(str,AGES))
        for k in ('iex_first_status','iex_last_status'):part(o[k],QUOTE,504)
        previous={}
        for age in AGES:
            a=o['ages'][str(age)];keys(a,GROUPS)
            for name,n in GROUPS.items():
                g=a[name];reference=_group(g,n,a['universe'],name=='benchmarks',rm[name])
                require(name not in references or references[name]==reference,'mature reference changed across age/lag')
                references[name]=reference
                if name in previous:
                    require(all(g[k]>=previous[name][k] for k in FRESH),'freshness decreases with age')
                    require(all(g['modes'][k]['paired']>=previous[name]['modes'][k]['paired'] for k in MODES[:2]),'source pairs decrease with age')
                if name in ('prior250','quality_cohort'):
                    require(all(g[k]<=a['universe'][k] for k in FRESH) and all(g['pair_partition'][k]<=a['universe']['pair_partition'][k] for k in STATES),'subset exceeds universe')
                    for k in MODES:
                        sub=g['modes'][k];full=a['universe']['modes'][k]
                        require(sub['target_coverage_pass']<=full['target_coverage_pass'] and all(v<=full['reference_partition'].get(x,0) for x,v in sub['reference_partition'].items()),'subset classification exceeds universe')
                        for t in map(str,THRESHOLDS):
                            require(all(v<=full['reference_risk'][t][x] for x,v in sub['reference_risk'][t].items()),'subset risk exceeds universe')
                previous[name]=g
            require(references['universe']+references['benchmarks']==c['reference_pairs'],'reference total mismatch')
    primary=obs['0']['ages']['5']
    return {name:dict(expected=g['expected'],fresh={k:g[k] for k in FRESH},
                       pair_partition=g['pair_partition'],paired={k:g['modes'][k]['paired'] for k in MODES},
                       additions=g['additions'],conflicts=g['conflict_losses'],net_pairs=g['net_pairs'],
                       added_reference=g['added_reference'],
                       coverage_pass=g['modes'][MODES[2]].get('target_coverage_pass'),
                       risk=g['modes'][MODES[2]].get('reference_risk'),
                       reference_partitions={k:g['modes'][k]['reference_partition'] for k in MODES}) for name,g in primary.items()}

def _trace(r,d):
    start,end=map(ts,(r['started_at'],r['finished_at']))
    require(d-17*M<=start<=d-15*M-25*S and start<=end<=start+2400*S,'runner window')
    seen={};counts={'moomoo':0,'alpaca':0};observed={'moomoo':[0,0],'iex':[0,0],'mature_sip':[0,0]}
    for x in r['requests']:
        name=x['name'];p=x['provider'];require(name not in seen and p in counts and x['status']=='received','unverified or duplicate request')
        a,b=map(ts,(x['requested_at'],x['received_at']));require(start<=a<=b<=end,'request chronology')
        seen[name]=(a,b);counts[p]+=1
        match=re.fullmatch(r'(mm|iex|sip)_([01])_([0-5])',name)
        if match:
            k,anchor,index=match.groups();anchor,index=int(anchor),int(index);base=d-(15*M if anchor==0 else 0*M)
            require(p==('moomoo' if k=='mm' else 'alpaca') and (k!='mm' or index<2),'wrong request provider/index')
            if k=='sip':require(a>=d+20*M,'immature SIP request');observed['mature_sip'][anchor]+=1
            else:
                require(base-4*S<=a<base+5*S,'outside quote request window')
                if b<=base+5*S:observed['moomoo' if k=='mm' else 'iex'][anchor]+=1
        elif name in ('quota_before','quota_after','dia_first','dia_later'):
            require(p=='moomoo','wrong Moomoo request')
        else:require(p=='alpaca' and re.fullmatch(r'dia_trade_[01]_[01]',name) and a>=d+20*M,'unexpected or immature request')
    require(counts==r['request_counts'] and counts['moomoo']<=8 and counts['alpaca']<=28 and observed==r['observed_batch_counts'],'request counts disagree')
    required={'quota_before','quota_after','dia_first','dia_later'}|{f'sip_{k}_{i}' for k in (0,1) for i in range(6)}|{'dia_trade_0_0','dia_trade_1_0'}
    require(required<=set(seen) and r['quota_before']==ZERO and r['quota_after']==ZERO,'missing mandatory receipts or quota')
    anchor_requests=[a for name,(a,b) in seen.items() if name.startswith(('mm_','iex_'))]
    require(all(seen['quota_before'][1]<=a for a in anchor_requests) and d<=seen['dia_first'][0]<=seen['dia_first'][1]<d+M
            and seen['dia_later'][0]>=seen['dia_first'][1]+M and seen['quota_after'][0]>=seen['dia_later'][1]
            and seen['quota_after'][1]<=seen['sip_0_0'][0],'DIA/quota sequence')
    for k in (0,1):
        mm=[seen[x] for x in (f'mm_{k}_0',f'mm_{k}_1') if x in seen]
        if f'mm_{k}_1' in seen:require(len(mm)==2 and mm[1][0]>=mm[0][1],'Moomoo sequence')
        for j in (1,):
            if f'dia_trade_{k}_{j}' in seen:require(seen[f'dia_trade_{k}_{j}'][0]>=seen[f'dia_trade_{k}_0'][1],'trade page sequence')
        iex={i:seen[f'iex_{k}_{i}'] for i in range(6) if f'iex_{k}_{i}' in seen}
        events=sorted((t,delta) for a,b in iex.values() if a<b for t,delta in ((a,1),(b,-1)))
        active=0
        for _,delta in events:active+=delta;require(active<=3,'IEX concurrency exceeded')
        if any(i in iex for i in (3,4,5)):
            require(all(i in iex for i in range(3)) and min(iex[i][0] for i in (3,4,5) if i in iex)>=max(iex[i][1] for i in range(3)),'IEX wave chronology')
        if 5 in iex:require(all(i in iex for i in range(5)) and iex[5][0]>=max(iex[i][1] for i in range(5)),'priority wave chronology')
    return seen

def summary_review(r,meta,decision=DECISION,session=DAY):
    """Validate the aggregate independently; meta comes from checked_frozen."""
    for k,v in meta.items():require(r.get(k)==v,'independent frozen receipt mismatch')
    require(r['session']==session and ts(r['decision'])==decision and r['version']==VERSION,'wrong pilot date/version')
    for k in ('admitted_for_execution','historical_raw_retained'):require(r[k] is False,'unsafe claim')
    for k in ('orders_submitted','subscriptions_created'):require(type(r[k]) is int and r[k]==0,'unexpected side effect')
    require(r['moomoo_request_max']==8 and r['alpaca_request_max']==28,'wrong request budget')
    if r['status']!='completed_diagnostic_only':return dict(status='unavailable',reason='pilot did not complete',admitted_for_execution=False)
    seen=_trace(r,decision);primary=context_review(r['context'],session,meta['snapshot_id'],decision)
    sizes=(100,100,100,100,74,30)
    for l in LAGS:
        for k,label in enumerate(('iex_first_status','iex_last_status')):
            base=decision-(15*M if k==0 else 0*M);cut=base+l*S
            recorded={i:seen[f'iex_{k}_{i}'][1] for i in range(6)
                      if f'iex_{k}_{i}' in seen and seen[f'iex_{k}_{i}'][1]<=base+5*S}
            q=r['context']['observations'][str(l)][label]
            require(q.get('unrequested',0)==sum(sizes[i] for i in range(6) if i not in recorded)
                    and q.get('late_receipt',0)==sum(sizes[i] for i,t in recorded.items() if t>=cut),'quote receipt/status mismatch')
            field='iex_first_fresh' if k==0 else 'iex_last_fresh'
            for age in AGES:
                z=r['context']['observations'][str(l)]['ages'][str(age)]
                require(z['universe'][field]+z['benchmarks'][field]<=q.get('narrow_quote',0)+q.get('wide_quote',0),'fresh quotes exceed valid receipts')

    dia=r['dia'];keys(dia['modes'],('open_label','close_label'))
    require(dia['final_bar_semantics_verified'] is False and dia['actual_provider_method_verified'] is False,'DIA evidence overclaim')
    lag=(seen['dia_first'][1]-decision).total_seconds()
    for v in dia['modes'].values():
        require(v['target_receipt_lag']==lag and type(v['target_first_available']) is bool and type(v['later_stable']) is bool,'DIA first receipt mismatch')
        keys(v['at_cutoff'],map(str,LAGS))
        for l in LAGS:
            cell=v['at_cutoff'][str(l)]
            require(cell['received_target'] is bool(v['target_first_available'] and lag<=l) and type(cell['independently_fresh_iex_quote']) is bool,'DIA lookahead')
    attr=dia['attribution'];require(ts(attr['decision'])==decision and attr['actual_moomoo_method_verified'] is False and attr['delayed_sip_live_substitution'] is False and attr['admitted_for_execution'] is False,'DIA attribution scope')
    keys(attr['endpoints'],((decision-16*M).isoformat(),(decision-M).isoformat()))
    for k,t in enumerate((decision-16*M,decision-M)):
        e=attr['endpoints'][t.isoformat()];c=e['trade_census'];pages=sum(f'dia_trade_{k}_{j}' in seen for j in (0,1))
        require(c['pages']==pages and c['status'] in ('complete','truncated') and e['status']==('diagnostic_only' if c['status']=='complete' else 'unavailable'),'DIA page census')
        if c['status']=='complete':
            part(c['conditions'],('unknown','price_and_volume','volume_only','no_update'),c['observed_rows'])
            require(e['exact_reference_reconstruction'] is (e['documented_vs_published_sip']=='ohlcv_agree'),'DIA reconstruction claim')
    primary_u=primary['universe'];risk=primary_u['risk']
    bad=sum(v['ref_fail_proxy_pass']+v['ref_unknown_proxy_pass'] for v in risk.values())
    added=primary_u['added_reference']
    # Fixed research review, not promotion and not a claim of profitability.
    classification=('coverage_shortfall' if primary_u['coverage_pass']!=500 else
        'unsafe_or_unresolved_pass' if bad else
        'no_incremental_coverage' if primary_u['net_pairs']<=0 else
        'added_direction_unverified' if added.get('disagree',0) or added.get('reference_unknown',0) else
        'one_window_promising_not_repeatable')
    sensitivities={l:{age:{name:dict(fresh={k:g[k] for k in FRESH},paired={k:v['paired'] for k,v in g['modes'].items()},
                                        conflicts=g['conflict_losses'],net_pairs=g['net_pairs'],
                                        coverage_pass=g['modes'][MODES[2]].get('target_coverage_pass'))
                           for name,g in a.items()} for age,a in o['ages'].items()} for l,o in r['context']['observations'].items()}
    return dict(status='aggregate_consistent_diagnostic_only',session=session,primary=primary,sensitivities=sensitivities,
        mature_reference_pairs=r['context']['reference_pairs'],classification=classification,unsafe_or_unresolved_pass_slots_across_thresholds=bad,
        dia=dia['modes'],dia_attribution=attr['endpoints'],request_counts=r['request_counts'],admitted_for_execution=False,
        caveat='No raw payload retained; aggregate consistency is not independent provider price validation, a trade signal, repeatability, or profit.')

def admit(raw,artifact,runs,workflow,job,log,frozen_bundle):
    """Caller fetches exact independent GitHub evidence, never from pilot JSON."""
    rid=job.get('run_id');guard(runs,rid);run=runs['workflow_runs'][0]
    require(run['status']=='completed' and run['conclusion']=='success' and run['repository']['full_name']==REPO
            and DECISION-22*M<=ts(run['created_at'])<=DECISION-17*M,'untrusted or late dispatch')
    body=workflow['content'].encode();blob=sha1(('blob '+str(len(body))+'\0').encode()+body).hexdigest()
    require(workflow['ref']==run['head_sha'] and workflow['sha']==blob==BLOB and re.findall(r'^\s*ref:\s*([0-9a-f]{40})\s*$',workflow['content'],re.M)==[PIN],'wrong immutable workflow')
    aid=artifact['id'];name=f'bot2-moomoo-joint-context-dec30-{rid}';am=artifact['workflow_run']
    require(artifact['name']==name and artifact['expired'] is False and type(aid) is int and aid>0
            and am['id']==rid and am['head_branch']==BRANCH and am['head_sha']==run['head_sha']
            and am['repository_id']==run['repository']['id'] and am['head_repository_id']==run['head_repository']['id']
            and 0<len(raw)<=4*1024*1024 and artifact['size_in_bytes']==len(raw) and artifact['digest']=='sha256:'+sha256(raw).hexdigest(),'pilot artifact identity/digest')
    require(job['name']=='pilot' and job['status']=='completed' and job['conclusion']=='success','wrong pilot job')
    for step in ('Verify immutable data-only source','Run credential-free isolated pilot tests and preflight','Recheck single dispatch before data access','One bounded no-subscription data-quality pilot','Preserve aggregate diagnostics only'):
        require(sum(s['name']==step and s['conclusion']=='success' for s in job['steps'])==1,'missing successful pilot step')
    require(re.search(r'git checkout --progress --force '+PIN+r'(?:\s|$)',log) and
        re.search(r'Artifact '+re.escape(name)+r'(?:\.zip)? (?:has been successfully uploaded!.*|successfully finalized\. )Artifact ID '+str(aid)+r'(?:\s|$)',log),'missing actual checkout/upload logs')
    stamp=ts(artifact['created_at']);require(ts(run['run_started_at'])<=ts(job['started_at'])<=stamp<=ts(job['completed_at'])<=ts(run['updated_at']),'artifact publication chronology')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=4*1024*1024,'wrong bounded archive')
        r=json.loads(z.read('summary.json'),object_pairs_hook=unique_object,parse_constant=invalid_constant)
    _,_,meta=checked_frozen(*frozen_bundle)
    result=summary_review(r,meta)
    if result['status']!='unavailable':require(ts(job['started_at'])<=ts(r['started_at'])<=ts(r['finished_at'])<=stamp,'summary outside job')
    return dict(result,artifact_id=aid,run_id=rid,artifact_sha256=artifact['digest'][7:])
