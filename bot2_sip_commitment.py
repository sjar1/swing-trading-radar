"""Prospective same-feed SIP prior-history commitment without retaining raw data.

A digest of a fixed roster and 14 completed regular-session volume histories
can be published after close. Later raw history may be compared to the digest
in runner memory. A verified digest supports retrospective reproducibility,
not live SIP entitlement nor proof of historical quote receipt. No networking.
"""
import hashlib
import json
import re
from decimal import Decimal
from datetime import timedelta
from bot2_data_confidence import timestamp
from bot2_data_cohort import positive,validate

M=timedelta(minutes=1)


def digest(names,opens,hist):
    if not names or len(set(names))!=len(names) or set(hist)!=set(names):
        raise ValueError('Exact fixed roster required')
    if len(opens)!=14 or opens!=sorted(opens) or len({timestamp(t).date() for t in opens})!=14:
        raise ValueError('Expected 14 ordered prior sessions')
    # Normalize numeric representation without rounding; invalid or absent
    # values share null because only positive usable volume is eligible.
    def norm(v):
        return str(Decimal(str(v)).normalize()) if positive(v) else None
    rows=[]
    for s in sorted(names):
        if len(hist[s])!=14 or any(len(d)!=78 for d in hist[s]):
            raise ValueError('Invalid history shape')
        rows.append([s,[[norm(v) for v in d] for d in hist[s]]])
    payload=dict(version=1,feed='sip',opens=list(opens),rows=rows)
    return hashlib.sha256(json.dumps(payload,separators=(',',':'),sort_keys=True).encode()).hexdigest()


def day_fingerprints(names,opens,hist):
    """Fixed-roster aggregate date fingerprints; no names or raw values returned."""
    # Validate full shape and dates using the same digest contract.
    digest(names,opens,hist)
    rows=[]
    for j,opened in enumerate(opens):
        values=[[s,[str(Decimal(str(v)).normalize()) if positive(v) else None
                    for v in hist[s][j]]] for s in sorted(names)]
        payload=dict(feed='sip',open=opened,rows=values)
        rows.append(dict(open=opened,positive=sum(positive(hist[s][j][b]) for s in names for b in range(78)),
                         expected=len(names)*78,
                         digest=hashlib.sha256(json.dumps(payload,separators=(',',':'),sort_keys=True).encode()).hexdigest()))
    return rows


def validate_day_fingerprints(rows,opens,n):
    if (not isinstance(rows,list) or len(rows)!=14 or
        [d.get('open') for d in rows]!=list(opens)):
        raise ValueError('Invalid commitment day dates')
    for d in rows:
        if (set(d)!={'open','positive','expected','digest'} or
            type(d['positive']) is not int or type(d['expected']) is not int or
            d['expected']!=n*78 or not 0<=d['positive']<=d['expected'] or
            not isinstance(d['digest'],str) or not re.fullmatch(r'[0-9a-f]{64}',d['digest'])):
            raise ValueError('Invalid commitment day fingerprint')


def day_comparison(old,new,opens,n,matched):
    validate_day_fingerprints(old,opens,n);validate_day_fingerprints(new,opens,n)
    changed=[]
    for a,b in zip(old,new):
        if a['digest']!=b['digest']:
            changed.append(dict(open=a['open'],committed_positive=a['positive'],reread_positive=b['positive']))
        elif a['positive']!=b['positive']:
            raise ValueError('Matched fingerprint has inconsistent coverage')
    if matched!=(not changed):
        raise ValueError('Full commitment and day fingerprints disagree')
    return dict(status='matched' if matched else 'mismatch',days=14,changed_days=changed)



def create(frozen,sip_hist,sip_native,through,created,roster,feed='sip'):
    validate(frozen)
    if feed!='sip':raise ValueError('Same-feed SIP required')
    w=frozen['window'];opened=timestamp(w['open']);close=timestamp(w['close'])
    if timestamp(through)!=close-M or timestamp(created)<close+20*M:
        raise ValueError('Need completed delayed session')
    if not roster or len(roster)!=len(set(roster)) or not set(roster)<=set(frozen['volumes']):
        raise ValueError('Invalid frozen roster')
    prior=list(frozen['prior'])
    # The existing IEX snapshot deliberately uses only regular full sessions
    # for its 14-day baseline. Keep that calendar convention for SIP.
    full=close-opened==390*M
    if full:prior=prior[1:]+[w['open']]
    histories={}
    for s in roster:
        old=sip_hist[s]
        if len(old)!=14 or any(len(d)!=78 for d in old):
            raise ValueError('Invalid SIP prior history')
        current=[sip_native[s].get(opened+i*5*M,{}).get('v') for i in range(78)]
        histories[s]=old[1:]+[current] if full else old
    return dict(version=1,feed='sip',created=timestamp(created).isoformat(),source_session=w['date'],
                opens=prior,symbols=len(roster),digest=digest(roster,prior,histories),
                roster_digest=hashlib.sha256(json.dumps(sorted(roster),separators=(',',':')).encode()).hexdigest(),
                regular_session_added=full,by_day=day_fingerprints(roster,prior,histories),
                interpretation='Volume history commitment only; no raw history, no quote or fill guarantee')


def verify(commitment,roster,frozen,sip_hist,evidence_created,feed='sip'):
    return _verify(commitment,roster,frozen,sip_hist,evidence_created,feed,set(frozen['volumes']))


def _verify(commitment,roster,frozen,sip_hist,evidence_created,feed,allowed_roster):
    validate(frozen)
    opened=timestamp(frozen['window']['open'])
    created=timestamp(commitment['created']);evidence=timestamp(evidence_created)
    if (feed!='sip' or commitment['feed']!='sip' or commitment['version']!=1 or
        created>evidence or evidence>=opened or commitment['source_session']>=frozen['window']['date']):
        raise ValueError('Commitment not proven prior to evaluation open')
    if commitment['opens']!=frozen['prior']:
        return dict(status='unavailable',reason='different prior sessions')
    if len(roster)!=commitment['symbols'] or hashlib.sha256(json.dumps(sorted(roster),separators=(',',':')).encode()).hexdigest()!=commitment['roster_digest']:
        return dict(status='unavailable',reason='different fixed roster')
    if not set(roster)<=allowed_roster or not set(roster)<=set(sip_hist):
        return dict(status='unavailable',reason='roster missing')
    history={s:sip_hist[s] for s in roster}
    matched=digest(roster,frozen['prior'],history)==commitment['digest']
    days=(day_comparison(commitment['by_day'],day_fingerprints(roster,frozen['prior'],history),
                         frozen['prior'],len(roster),matched) if 'by_day' in commitment else
          dict(status='unavailable',reason='legacy commitment has no per-day fingerprints'))
    return dict(day_comparison=days,status='matched' if matched else 'mismatch',
                symbols=len(roster),prior_sessions=14,source_session=commitment['source_session'],
                evidence_created=evidence.isoformat(),
                caveat='Digest match proves reproducibility of committed volumes, not live execution or intraday receipt')



def prior_receipt(frozen,hist,roster,feed='sip'):
    """Repeatable prior-only history receipt after open, not pre-open evidence.

    Cohort selection must be the same original IEX-prior rank. The per-day
    digests localize revision differences without publishing raw volumes.
    """
    from bot2_data_cohort import rank
    validate(frozen)
    if feed!='sip' or list(roster)!=rank(frozen) or set(hist)!=set(roster):
        raise ValueError('Exact prior-only cohort and SIP history required')
    opens=frozen['prior']
    full=digest(roster,opens,hist)
    by_day=day_fingerprints(roster,opens,hist)
    support={str(k):sum(sum(positive(hist[s][j][b]) for j in range(14))>=k
                         for s in roster for b in range(78)) for k in (10,12,13,14)}
    return dict(version=1,feed=feed,session=frozen['window']['date'],symbols=len(roster),
                roster_digest=hashlib.sha256(json.dumps(sorted(roster),separators=(',',':')).encode()).hexdigest(),
                history_digest=full,by_day=by_day,slot_support=support,
                slots=len(roster)*78,
                interpretation='Post-open retrieval of prior-only SIP history; not evidence of pre-open receipt or live eligibility')


def compare_receipts(a,b):
    """Compare the same frozen session, roster and exact 14 opens."""
    identity=('version','feed','session','symbols','roster_digest','slots')
    if any(a[k]!=b[k] for k in identity) or [d['open'] for d in a['by_day']]!=[d['open'] for d in b['by_day']]:
        raise ValueError('Mismatched receipt populations')
    if a['feed']!='sip' or len(a['by_day'])!=14:raise ValueError('Invalid prior receipt')
    changed=[x['open'] for x,y in zip(a['by_day'],b['by_day']) if x['digest']!=y['digest']]
    if (a['history_digest']==b['history_digest'])!= (not changed):
        raise ValueError('Inconsistent full and day digest')
    return dict(status='matched' if not changed else 'mismatch',days=14,
                changed_days=changed,first_complete_slots=a['slot_support']['14'],
                second_complete_slots=b['slot_support']['14'],slots=a['slots'])


def audit_commitment(report,frozen,artifact_created,label):
    # Bind a published commitment to its pre-open roster and closed capture.
    # This validates metadata, not the history digest's numerical contents.
    from bot2_data_cohort import rank
    from bot2_data_confidence import snapshot_id
    validate(frozen)
    if label not in ('universe','quality_cohort'):raise ValueError('Unknown commitment population')
    w=frozen['window'];close=timestamp(w['close']);opened=timestamp(w['open'])
    captured=timestamp(report['captured_at']);published=timestamp(artifact_created)
    selected=rank(frozen)
    if (report['mode']!='PAPER_DRY_RUN' or type(report['orders_submitted']) is not int
        or report['orders_submitted']!=0 or report['status']!='closed'
        or report['raw_retention']!='temporary_runner_only' or report['session']!=w['date']
        or report['snapshot_id']!=snapshot_id(frozen) or report['quality_cohort']['symbols']!=selected
        or timestamp(report['through'])!=close-M or not close+20*M<=captured<=published):
        raise ValueError('Invalid closed commitment evidence')
    feed=report['feeds'].get('sip',{})
    if feed.get('status')!='ok':return dict(status='unavailable',reason='SIP feed unavailable')
    commitments=feed.get('quality',{}).get('sip_prior_commitments',{})
    record=commitments.get(label,{})
    if record.get('status')!='ok':return dict(status='unavailable',reason=record.get('reason','commitment not captured'))
    d=record['data'];roster=sorted(frozen['volumes']) if label=='universe' else sorted(selected)
    full=close-opened==390*M
    expected=frozen['prior'][1:]+[w['open']] if full else frozen['prior']
    roster_hash=hashlib.sha256(json.dumps(roster,separators=(',',':')).encode()).hexdigest()
    if (type(d['version']) is not int or d['version']!=1 or d['feed']!='sip'
        or d['source_session']!=w['date'] or timestamp(d['created'])!=captured
        or d['opens']!=expected or type(d['regular_session_added']) is not bool
        or d['regular_session_added']!=full or type(d['symbols']) is not int
        or d['symbols']!=len(roster) or d['roster_digest']!=roster_hash
        or not isinstance(d['digest'],str) or not re.fullmatch(r'[0-9a-f]{64}',d['digest'])):
        raise ValueError('Commitment chronology, roster or schema mismatch')
    if 'by_day' in d:validate_day_fingerprints(d['by_day'],expected,len(roster))
    return dict(status='published_metadata_valid',population=label,
                symbols=len(roster),prior_sessions=len(expected),source_session=w['date'],
                digest=d['digest'],regular_session_added=full,artifact_created=published.isoformat(),
                history_values_verified=False)


def verify_rolling(commitment,old_snapshot,new_snapshot,sip_hist,evidence_created,feed='sip',label='universe'):
    """Verify the original full roster despite bounded daily universe churn.

    Caller must bind old_snapshot to the older aggregate artifact's digest.
    Newly added symbols are not verified by the older commitment. A mismatch
    cannot be attributed to individual symbols from the aggregate digest.
    """
    validate(old_snapshot);validate(new_snapshot)
    old_universe=set(old_snapshot['volumes']);new_universe=set(new_snapshot['volumes'])
    from bot2_data_confidence import snapshot_id
    from bot2_data_cohort import rank
    if commitment['source_session']!=old_snapshot['window']['date'] or len(old_universe-new_universe)>26:
        raise ValueError('Unexpected prior session or roster churn exceeds budget')
    if label=='universe':old,new=old_universe,new_universe
    elif label=='quality_cohort':old,new=set(rank(old_snapshot)),set(rank(new_snapshot))
    else:raise ValueError('Unknown rolling population')
    # Verify with exactly the original roster and later prior dates. The
    # history comes from the new request; this is not a new frozen selection.
    if not old<=set(sip_hist):
        r=dict(status='unavailable',reason='prior roster history missing')
    else:r=_verify(commitment,sorted(old),new_snapshot,sip_hist,evidence_created,feed,old)
    return dict(r,population=label,old_roster_symbols=len(old),current_roster_symbols=len(new),
                matched_overlap_symbols=len(old&new) if r['status']=='matched' else 0,
                overlap_symbols=len(old&new),
                new_unverified_symbols=len(new-old),old_removed_symbols=len(old-new),
                old_snapshot_id=snapshot_id(old_snapshot))


# Research-only endpoint comparison. These projections never supply strategy
# volume, repair a failed commitment or certify a previous unmatched history.
def _one_day_fingerprint(names,opened,values):
    rows=[[s,values[s]] for s in sorted(names)]
    payload=dict(feed='sip',open=opened,rows=rows)
    return dict(positive=sum(v is not None for s in names for v in values[s]),
                expected=len(names)*78,
                digest=hashlib.sha256(json.dumps(payload,separators=(',',':'),sort_keys=True).encode()).hexdigest())


def _volume_value(v):
    # Exactly the current commitment's normalization (not a new validity gate).
    return str(Decimal(str(v)).normalize()) if positive(v) else None


def _raw_projections(names,raw,start,end):
    """Apply the native OHLCV and historical volume-only rules to one payload."""
    from bot2_expansion import valid
    if set(raw)!=set(names):raise ValueError('Wrong endpoint roster')
    strict={};volume={}
    for s in names:
        strict[s]=[None]*78;volume[s]=[None]*78
        seen=set()
        for bar in raw[s]:
            t=timestamp(bar['t'])
            if t in seen or not start<=t<=end or (t-start)%(5*M):
                raise ValueError('Duplicate or off-grid endpoint row')
            seen.add(t)
            i=(t-start)//(5*M)
            # history() accesses v directly; missing v is a malformed response.
            v=_volume_value(bar['v'])
            volume[s][i]=v
            if valid(bar):strict[s][i]=v
    return strict,volume


def _closed_projection(names,native,start,end):
    from bot2_expansion import valid
    if not set(names)<=set(native):raise ValueError('Original native roster missing')
    out={}
    for s in names:
        out[s]=[None]*78
        for t,bar in native[s].items():
            if (not start<=timestamp(t)<=end or (t-start)%(5*M)
                    or not valid(bar)):
                raise ValueError('Original native observation invalid')
            out[s][(t-start)//(5*M)]=_volume_value(bar['v'])
    return out


def _endpoint_context(frozen,through,created,feed):
    from bot2_data_cohort import rank
    validate(frozen)
    w=frozen['window'];start=timestamp(w['open']);close=timestamp(w['close'])
    if (feed!='sip' or close-start!=390*M or timestamp(through)!=close-M
            or timestamp(created)<close+20*M):
        raise ValueError('Regular full delayed-SIP close required')
    names=rank(frozen)
    if not 1<=len(names)<=26:raise ValueError('No bounded prior-only cohort')
    return names,start,close


def compare_volume_paths(frozen,native,repeat_raw,history_raw,through,created,feed='sip'):
    """Compare original strict, repeated strict, same-response volume-only,
    and historical-window volume-only on exactly the prior-only cohort.

    Difference in same-response projections isolates OHLC validity filtering.
    Original vs repeat strict isolates same-window retrieval instability, not
    necessarily revisions (original universe batch is larger). Different end
    bounds and request times are confounded, never assert endpoint causality.
    """
    from collections import Counter
    names,start,close=_endpoint_context(frozen,through,created,feed)
    original=_closed_projection(names,native,start,close-M)
    repeat_strict,repeat_volume=_raw_projections(names,repeat_raw,start,close-M)
    _,history_volume=_raw_projections(names,history_raw,start,close-5*M)
    projections=dict(original_native=original,repeated_native=repeat_strict,
                     same_response_volume=repeat_volume,historical_volume=history_volume)
    edges=(('same_window','original_native','repeated_native'),
           ('validity_filter','repeated_native','same_response_volume'),
           ('different_window_and_time','same_response_volume','historical_volume'),
           ('overall','original_native','historical_volume'))
    categories=('same_positive','both_unusable','lost_positive','gained_positive','changed_positive')
    result={}
    for group,bins in (('all',range(78)),('before_final',range(77)),('final',range(77,78))):
        counts={label:Counter({k:0 for k in categories}) for label,_,_ in edges}
        patterns=Counter()
        for s in names:
            for i in bins:
                differences=[]
                for label,a,b in edges:
                    v,u=projections[a][s][i],projections[b][s][i]
                    kind=('both_unusable' if v is None else 'same_positive') if v==u else (
                        'gained_positive' if v is None else 'lost_positive' if u is None else 'changed_positive')
                    counts[label][kind]+=1
                    if v!=u:differences.append(label)
                patterns['+'.join(differences) or 'unchanged']+=1
        result[group]=dict(slots=len(names)*len(bins),comparisons={k:dict(v) for k,v in counts.items()},
                           joint_difference_patterns=dict(sorted(patterns.items())))
    from bot2_data_confidence import snapshot_id
    return dict(version=1,feed='sip',session=frozen['window']['date'],
                snapshot_id=snapshot_id(frozen),symbols=len(names),
                roster_digest=hashlib.sha256(json.dumps(sorted(names),separators=(',',':')).encode()).hexdigest(),
                through=timestamp(through).isoformat(),native_end=(close-M).isoformat(),
                historical_end=(close-5*M).isoformat(),groups=result,
                fingerprints={k:_one_day_fingerprint(names,frozen['window']['open'],v) for k,v in projections.items()},
                interpretation='Aggregate diagnostic only. Filter differences use the same response; reread differences may be batching or time effects; different end bounds and times are confounded. Unusable on both sides is not coverage. No repair or trading eligibility.')


def endpoint_probe(frozen,native,through,created,read_bars,feed='sip'):
    """Two bounded existing GET-only reader invocations, regular close only."""
    names,start,close=_endpoint_context(frozen,through,created,feed)
    _closed_projection(names,native,start,close-M)  # fail closed before requesting
    repeated=read_bars(names,'5Min',start,close-M,'sip')
    historical=read_bars(names,'5Min',start,close-5*M,'sip')
    return compare_volume_paths(frozen,native,repeated,historical,through,created,feed)


def audit_volume_probe(report,frozen):
    """Verify aggregate identities and partitions, never infer raw completeness."""
    from bot2_data_confidence import snapshot_id
    q=report.get('feeds',{}).get('sip',{}).get('quality',{})
    item=q.get('sip_volume_path_probe',{})
    if item.get('status')!='ok':return dict(status='unavailable',reason=item.get('reason','not captured'))
    names,start,close=_endpoint_context(frozen,report['through'],report['captured_at'],'sip')
    n=len(names);d=item['data']
    roster_hash=hashlib.sha256(json.dumps(sorted(names),separators=(',',':')).encode()).hexdigest()
    if (report['status']!='closed' or report['session']!=frozen['window']['date']
            or report['snapshot_id']!=snapshot_id(frozen) or report['quality_cohort']['symbols']!=names
            or report['mode']!='PAPER_DRY_RUN' or type(report['orders_submitted']) is not int
            or report['orders_submitted']!=0 or report['raw_retention']!='temporary_runner_only'
            or type(d['version']) is not int or d['version']!=1 or d['feed']!='sip'
            or d['session']!=report['session'] or d['snapshot_id']!=report['snapshot_id']
            or type(d['symbols']) is not int or d['symbols']!=n or d['roster_digest']!=roster_hash
            or timestamp(d['through'])!=timestamp(report['through'])
            or timestamp(d['native_end'])!=close-M or timestamp(d['historical_end'])!=close-5*M):
        raise ValueError('Volume-probe identity mismatch')
    edges=dict(same_window=('original_native','repeated_native'),
               validity_filter=('repeated_native','same_response_volume'),
               different_window_and_time=('same_response_volume','historical_volume'),
               overall=('original_native','historical_volume'))
    keys=('same_positive','both_unusable','lost_positive','gained_positive','changed_positive')
    projection_names={p for edge in edges.values() for p in edge}
    fp=d['fingerprints'];groups=d['groups']
    def partition(values,expected):
        if any(type(v) is not int or v<0 for v in values) or sum(values)!=expected:
            raise ValueError('Invalid volume-probe partition')
    if set(fp)!=projection_names or set(groups)!={'all','before_final','final'}:
        raise ValueError('Volume-probe schema mismatch')
    for p in fp.values():
        if (set(p)!={'expected','positive','digest'} or type(p['expected']) is not int
                or p['expected']!=n*78 or type(p['positive']) is not int
                or not 0<=p['positive']<=n*78 or not isinstance(p['digest'],str)
                or not re.fullmatch(r'[0-9a-f]{64}',p['digest'])):
            raise ValueError('Invalid volume-probe fingerprint')
    names_of_edges=list(edges)
    for group,blocks in (('all',78),('before_final',77),('final',1)):
        row=groups[group];slots=n*blocks
        if type(row['slots']) is not int or row['slots']!=slots or set(row['comparisons'])!=set(edges):
            raise ValueError('Volume-probe denominator mismatch')
        patterns=row['joint_difference_patterns'];partition(patterns.values(),slots)
        for mask in patterns:
            if mask=='unchanged':continue
            flags=mask.split('+')
            if flags!=[k for k in names_of_edges if k in flags]:
                raise ValueError('Invalid volume-probe difference mask')
            changes=sum(k in flags for k in names_of_edges[:-1])
            if (changes==0 and 'overall' in flags) or (changes==1 and 'overall' not in flags):
                raise ValueError('Impossible volume-probe joint mask')
        positives={}
        for name,(a,b) in edges.items():
            cts=row['comparisons'][name]
            if set(cts)!=set(keys):raise ValueError('Volume-probe comparison schema mismatch')
            partition(cts.values(),slots)
            changed=sum(cts[k] for k in ('lost_positive','gained_positive','changed_positive'))
            if changed!=sum(v for k,v in patterns.items() if name in k.split('+')):
                raise ValueError('Volume-probe difference partition mismatch')
            if name=='validity_filter' and (cts['lost_positive'] or cts['changed_positive']):
                raise ValueError('Same-response volume-only projection cannot lose valid volume')
            for proj,direction in ((a,'lost_positive'),(b,'gained_positive')):
                value=cts['same_positive']+cts['changed_positive']+cts[direction]
                if proj in positives and value!=positives[proj]:
                    raise ValueError('Volume-probe positive margins mismatch')
                positives[proj]=value
            if group=='all' and (fp[a]['digest']==fp[b]['digest'])!=(changed==0):
                raise ValueError('Volume-probe fingerprint and differences disagree')
        if group=='all' and any(fp[p]['positive']!=v for p,v in positives.items()):
            raise ValueError('Volume-probe fingerprint coverage mismatch')
    for name in edges:
        for key in keys:
            if groups['all']['comparisons'][name][key]!=sum(groups[g]['comparisons'][name][key] for g in ('before_final','final')):
                raise ValueError('Volume-probe final partition mismatch')
    masks=set().union(*(g['joint_difference_patterns'] for g in groups.values()))
    for mask in masks:
        if groups['all']['joint_difference_patterns'].get(mask,0)!=sum(groups[g]['joint_difference_patterns'].get(mask,0) for g in ('before_final','final')):
            raise ValueError('Volume-probe final mask mismatch')
    # The original native projection must agree with the current day's
    # committed fingerprint when it was published for this exact cohort.
    binding='unavailable'
    record=q.get('sip_prior_commitments',{}).get('quality_cohort',{})
    if record.get('status')=='ok' and 'by_day' in record['data']:
        committed=record['data']
        opens=frozen['prior'][1:]+[frozen['window']['open']]
        validate_day_fingerprints(committed['by_day'],opens,n)
        if (committed['roster_digest']!=roster_hash or committed['opens']!=opens
                or committed['symbols']!=n or committed['source_session']!=report['session']
                or committed['feed']!='sip' or committed['regular_session_added'] is not True
                or timestamp(committed['created'])!=timestamp(report['captured_at'])
                or fp['original_native']!={k:v for k,v in committed['by_day'][-1].items() if k!='open'}):
            raise ValueError('Volume-probe original projection differs from committed current day')
        binding='matched_current_day_fingerprint'
    return dict(status='aggregate_valid',commitment_binding=binding,data=d,
                caveat='Internal receipt consistency only; publication chronology and next-day digest verification remain separate.')
