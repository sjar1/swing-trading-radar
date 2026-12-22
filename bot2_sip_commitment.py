"""Prospective same-feed SIP prior-history commitment without retaining raw data.

A digest of a fixed roster and 14 completed regular-session volume histories
can be published after close. Later raw history may be compared to the digest
in runner memory. A verified digest supports retrospective reproducibility,
not live SIP entitlement nor proof of historical quote receipt. No networking.
"""
import hashlib
import json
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
                regular_session_added=full,
                interpretation='Volume history commitment only; no raw history, no quote or fill guarantee')


def verify(commitment,roster,frozen,sip_hist,evidence_created,feed='sip'):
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
    if not set(roster)<=set(frozen['volumes']) or not set(roster)<=set(sip_hist):
        return dict(status='unavailable',reason='roster missing')
    matched=digest(roster,frozen['prior'],{s:sip_hist[s] for s in roster})==commitment['digest']
    return dict(status='matched' if matched else 'mismatch',
                symbols=len(roster),prior_sessions=14,source_session=commitment['source_session'],
                evidence_created=evidence.isoformat(),
                caveat='Digest match proves reproducibility of committed volumes, not live execution or intraday receipt')
