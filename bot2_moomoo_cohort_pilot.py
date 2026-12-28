"""One approved Dec28 retrospective/live-window research capture, aggregate only.

Exact pre-open frozen universe artifact 18044576332, no re-ranking on current
data. 35 paced quote requests, no subscriptions, historical candle downloads,
orders, watchlists, trading-account endpoints or automated strategy use.
Two snapshot batches are sequential, not simultaneous peer directions.
"""
from collections import Counter
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_data_cohort import rank, validate
from bot2_moomoo_appkey import QuotePilot, _QuoteRequest, _REQUESTS, PilotError
from bot2_moomoo_readonly import BENCHMARKS, code, snapshot_requests, snapshot_receipt, minute_request, minute_receipt, permission_receipt
from bot2_moomoo_pilot_run import DAY, OPEN, CLOSE, REFERENCE, NY, utcnow, quota_receipt, _safe_error

FROZEN_HASH='72dee54acc104b84b2879e1fccb5106a2ff7f5489a8c59fdb2b369666980cf75'
ROSTER_HASH='e65657aa49c1ac6a17e7806308245cea8eeca06ee3ed8ae2cbc0efafdd6febb5'
COHORT_HASH='025ab523202c4ae1c8c36a0874ed702ed1fcf66c0d81f288c70a81d90ec8903a'


def digest_names(names):
    return hashlib.sha256(json.dumps(list(names),separators=(',',':')).encode()).hexdigest()


def frozen_rosters(raw):
    if hashlib.sha256(raw).hexdigest()!=FROZEN_HASH:
        raise ValueError('frozen bytes mismatch')
    s=json.loads(raw)
    validate(s)
    if s['window']['date']!=DAY.isoformat():
        raise ValueError('wrong frozen session')
    names=tuple(sorted(s['volumes']));cohort=tuple(rank(s))
    _verify_rosters(names,cohort)
    return names,cohort


def _verify_rosters(names,cohort):
    if (len(names)!=500 or len(set(names))!=500 or len(cohort)!=26 or len(set(cohort))!=26 or
        not set(cohort)<=set(names) or set(names)&set(BENCHMARKS) or
        digest_names(names)!=ROSTER_HASH or digest_names(cohort)!=COHORT_HASH):
        raise ValueError('roster mismatch')
    for s in names:code(s)


class CohortPilot(QuotePilot):
    _minimum_interval_seconds=1.25
    def __init__(self,appkey,private_key,names,cohort,*,provider_quote_only_verified=False):
        _verify_rosters(names,cohort)
        super().__init__(appkey,private_key,provider_quote_only_verified=provider_quote_only_verified)
        self.snapshot_batches=(tuple(names[:400]),tuple(names[400:])+BENCHMARKS)
        # First benchmark minute queries, then exact prior-only cohort (no rotation).
        self.minute_symbols=BENCHMARKS+tuple(cohort)
        self._requests={k:_REQUESTS[k] for k in ('permissions','history_quota','subscription_quota')}
        for i,batch in enumerate(self.snapshot_batches):
            p=snapshot_requests(batch)[0]
            self._requests['snapshot_'+str(i)]=_QuoteRequest('POST',p['path'],body=json.dumps(p['body'],separators=(',',':')).encode())
        for idx,s in enumerate(self.minute_symbols):
            self._requests['minute_'+str(idx)]=_QuoteRequest('GET',minute_request(s)['path'],'request_section=NORMAL')
        if len(self._requests)!=35:raise ValueError('request budget mismatch')


def _base(start):
    return {'schema':'bot2_moomoo_cohort_pilot_v1','session':DAY.isoformat(),'started_at':start.isoformat(),
            'mode':'READ_ONLY_DATA_DIAGNOSTIC','orders_submitted':0,'admitted_for_execution':False,
            'status':'not_started','max_requests':35,'attempted':0,'successful':0,'frozen_artifact':'18044576332',
            'roster_sha256':ROSTER_HASH,'cohort_sha256':COHORT_HASH,'snapshot_expected':{'universe':500,'cohort':26,'benchmarks':4},
            'snapshot_batches':[],'snapshots':{},'benchmarks':{},'cohort':{},'reference_cutoff_exclusive':REFERENCE.isoformat(),
            'retrospective_reference_not_asof':True}


def _aggregate_minute(rows,n):
    # Missing/unrequested symbols remain explicitly unsupported, never treated as observed.
    all_results={}
    for label in ('open_label','close_label'):
        counts=Counter();complete=0;valid=0
        for row in rows:
            a=row[label]
            if a['expected']!=n or sum(a['counts'].values())!=n:raise ValueError('bad minute counts')
            counts.update(a['counts']);valid+=a['valid'];complete+=a['complete_five_minute_blocks']
        all_results[label]={'expected_minutes':26*n,'valid_minutes':valid,'missing_unrequested_minutes':(26-len(rows))*n,
                            'counts':dict(counts),'expected_five_minute_blocks':26*(n//5),'complete_five_minute_blocks':complete}
    return {'symbols_attempted_or_returned':len(rows),'symbols_expected':26,'labels':all_results}


def collect(client,names,cohort,now=utcnow):
    _verify_rosters(names,cohort)
    start=now();out=_base(start)
    if start.tzinfo is None or start.utcoffset() is None or start.astimezone(NY).date()!=DAY or start<OPEN+timedelta(minutes=1):
        out['status']='outside_fixed_pilot_session';return out
    cutoff=min(start.replace(second=0,microsecond=0),CLOSE)
    out['matched_cutoff_exclusive']=cutoff.isoformat();out['window']='closed' if cutoff==CLOSE else 'partial'
    n=int((cutoff-OPEN).total_seconds()//60);out['expected_minutes_each']=n
    snap_status={};cohort_rows=[];cohort_ref=[]
    def read(label):
        if now().astimezone(NY).date()!=DAY:raise PilotError('session_changed')
        out['attempted']+=1
        p=client.read(label);a=now()
        if a.astimezone(NY).date()!=DAY or a<start:raise PilotError('session_changed')
        out['successful']+=1
        return p,a
    try:
        for label in ('permissions','history_quota','subscription_quota'):
            p,_=read(label);out[label]=permission_receipt(p) if label=='permissions' else quota_receipt(p,history=label=='history_quota')
            if label=='permissions' and (out[label]['status']!='granted' or out[label].get('us_stock_level') not in ('LV1','LV2','LV3','SF')):
                out['status']='us_stock_entitlement_unverified';return out
            if label!='permissions' and out[label]['status']!='verified':out['status']='quota_unverified';return out
        for i,batch in enumerate(client.snapshot_batches):
            p,a=read('snapshot_'+str(i));receipt=snapshot_receipt(p,batch,OPEN,CLOSE,a,internal_symbol_statuses=True)
            statuses=receipt.pop('_symbol_statuses',{})
            if not statuses:statuses={s:'unavailable' for s in batch}
            snap_status.update(statuses)
            out['snapshot_batches'].append({'expected':len(batch),'returned':receipt.get('returned',0),'observed_at':a.isoformat(),
                'unexpected_rows':receipt.get('unexpected_rows',0),'counts':dict(Counter(statuses.values()))})
        for group,roster in [('universe',names),('cohort',cohort),('benchmarks',BENCHMARKS)]:
            counts=Counter(snap_status.get(s,'unavailable') for s in roster)
            out['snapshots'][group]={'expected':len(roster),'recent_snapshot':counts.get('recent_snapshot_unverified_bbo_age',0),
                                     'independently_timed_bbo':0,'counts':dict(counts)}
        for i,s in enumerate(client.minute_symbols):
            p,a=read('minute_'+str(i));row=minute_receipt(p,s,OPEN,CLOSE,a,cutoff)
            ref=minute_receipt(p,s,OPEN,CLOSE,a,REFERENCE) if REFERENCE<=cutoff else None
            if s in BENCHMARKS:
                out['benchmarks'][s]={'pilot_window':row,**({'reference_window':ref} if ref is not None else {})}
            else:
                cohort_rows.append(row)
                if ref is not None:cohort_ref.append(ref)
        out['status']='completed_diagnostic_only'
    except Exception as exc:
        out['status']='stopped_on_error';out['reason']=_safe_error(exc)
    finally:
        out['cohort']['pilot_window']=_aggregate_minute(cohort_rows,n)
        if REFERENCE<=cutoff:out['cohort']['reference_window']=_aggregate_minute(cohort_ref,275)
        out['finished_at']=now().isoformat()
    return out


def main():
    out=_base(utcnow())
    if (os.getenv('BOT2_MOOMOO_PILOT_AUTHORIZED')!='1' or os.getenv('GITHUB_REF')!='refs/heads/bot2/read-only-launch-validation' or
        os.getenv('GITHUB_EVENT_NAME')!='workflow_dispatch' or os.getenv('GITHUB_RUN_ATTEMPT')!='1'):
        out['status']='runner_gate_blocked'
    else:
        try:
            raw=Path(sys.argv[1]).read_bytes();names,cohort=frozen_rosters(raw);del raw
            appkey=os.environ.pop('MOOMOO_APPKEY_ID');pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise PilotError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            client=CohortPilot(appkey,key,names,cohort,provider_quote_only_verified=True);del appkey,key
            out=collect(client,names,cohort)
        except Exception:
            out['status']='credential_frozen_roster_or_runner_initialization_failed'
    json.dump(out,sys.stdout,separators=(',',':'),allow_nan=False);sys.stdout.write('\n')

if __name__=='__main__':main()
