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
