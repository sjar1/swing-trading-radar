"""Peer breadth identification and proxy agreement: aggregate research only.

The population is the frozen research universe, not the entire stock market.
Each target is excluded from its own peer denominator. Missing observations
are not presumed flat, random, or advancing. Native bars have different
endpoint semantics; delayed SIP is not a live feed. No trading or networking.
"""
from collections import Counter
from math import ceil
import bot2_data_confidence as c
import bot2_data_cohort as cohort

THRESHOLDS=(50,60,65)


def directions(snapshot,minute,native,through):
    cohort.validate(snapshot)
    w=snapshot['window']
    start,end,close,entry=map(c.timestamp,(w['open'],w['entry_end'],w['close'],w['entry_start']))
    through=c.timestamp(through)
    names=sorted(snapshot['volumes']); expected=set(names)|set(c.PROXIES)
    if set(minute)!=expected or set(native)!=expected or not start<=through<close or (through-start)%c.M:
        raise ValueError('Mismatched population or cutoff')
    for rows,step in ((minute,c.M),(native,5*c.M)):
        if any(t<start or t+step-c.M>through or (t-start)%step for v in rows.values() for t in v):
            raise ValueError('Outside matched completed window')
    result={}
    decision=start+25*c.M
    while decision<end and decision-c.M<=through:
        if decision>=entry:
            pairs={}
            for label,rows,first,last in (
                ('minute',minute,decision-16*c.M,decision-c.M),
                ('native',native,decision-20*c.M,decision-5*c.M)):
                pairs[label]={s:c._direction(rows[s].get(first),rows[s].get(last)) for s in names}
            result[decision.isoformat()]=pairs
        decision+=5*c.M
    return result


def classify(n,observed,advancing,threshold):
    """Sharp full-population threshold bounds, with exact integer arithmetic."""
    if not 0<=advancing<=observed<=n or n<=0 or threshold not in THRESHOLDS:
        raise ValueError('Invalid breadth counts')
    if 100*advancing>=threshold*n:return 'pass'
    if 100*(advancing+n-observed)<threshold*n:return 'fail'
    return 'unknown'


def totals(roster,signs):
    return len(roster),sum(signs[s] is not None for s in roster),sum(signs[s]==1 for s in roster)


def counts(roster,signs,target,total):
    n,observed,advancing=total
    n-=int(target in roster)
    if target in roster:
        observed-=int(signs[target] is not None)
        advancing-=int(signs[target]==1)
    return n,observed,advancing


def aggregate(snapshot,rows):
    names=set(snapshot['volumes']); selected=set(cohort.rank(snapshot))
    groups={'universe':names,'quality_cohort':selected}
    out={}
    for label,targets in groups.items():
        stats=Counter(); threshold={str(k):Counter() for k in THRESHOLDS}
        for pairs in rows.values():
            if any(set(v)!=names for v in pairs.values()):raise ValueError('Foreign direction map')
            mt=totals(names,pairs['minute']);nt=totals(names,pairs['native']);qt=totals(selected,pairs['minute'])
            for s in targets:
                n,o,a=counts(names,pairs['minute'],s,mt)
                nn,no,na=counts(names,pairs['native'],s,nt)
                qn,qo,qa=counts(selected,pairs['minute'],s,qt)
                gate=o>=max(5,ceil(.75*n))
                stats.update(slots=1,strict_peer_gate_pass=int(gate),minute_peer_pairs=o,
                             native_peer_pairs=no,expected_peer_pairs=n,
                             native_peer_gate_pass=int(no>=max(5,ceil(.75*nn))),
                             native_gate_only=int(not gate and no>=max(5,ceil(.75*nn))))
                for k in THRESHOLDS:
                    t=threshold[str(k)]
                    m=classify(n,o,a,k); v=classify(nn,no,na,k)
                    q=classify(qn,qo,qa,k) if qn else 'unknown'
                    t['minute_'+m]+=1
                    t['native_'+v]+=1
                    t['cohort_'+q]+=1
                    t['identified_despite_failed_peer_gate']+=int(m!='unknown' and not gate)
                    if m!='unknown' and v!='unknown':
                        t['native_vs_minute_'+('agree' if m==v else 'disagree')]+=1
                    if m!='unknown' and q!='unknown':
                        t['cohort_vs_universe_'+('agree' if m==q else 'disagree')]+=1
        out[label]={'symbols':len(targets),**dict(stats),'thresholds':{k:dict(v) for k,v in threshold.items()}}
    return {'entry_boundaries':len(rows),'groups':out,
            'interpretation':'Diagnostic only; exact missing-peer bounds, native proxy not minute prices; cohort not representative by assumption'}


def matched(snapshot,iex,sip):
    if set(iex)!=set(sip):raise ValueError('Decision windows differ')
    names=set(snapshot['volumes']); selected=set(cohort.rank(snapshot))
    result={}
    for label,targets in (('universe',names),('quality_cohort',selected)):
        signs=Counter(); native_signs=Counter(); limits={str(k):Counter() for k in THRESHOLDS}
        for stamp,left in iex.items():
            right=sip[stamp]
            if any(set(v)!=names for v in (left['minute'],left['native'],right['minute'])):raise ValueError('Foreign direction map')
            mt=totals(names,left['minute']);st=totals(names,right['minute']);qt=totals(selected,left['minute'])
            nt=totals(names,left['native']);nqt=totals(selected,left['native'])
            for s in targets:
                a,b=left['minute'][s],right['minute'][s]
                signs['both_missing' if a is None and b is None else 'iex_missing' if a is None else
                      'sip_missing' if b is None else 'agree' if a==b else 'disagree']+=1
                native=left['native'][s]
                native_signs['both_missing' if native is None and b is None else 'iex_missing' if native is None else
                             'sip_missing' if b is None else 'agree' if native==b else 'disagree']+=1
                n,o,v=counts(names,left['minute'],s,mt)
                _,so,sv=counts(names,right['minute'],s,st)
                qn,qo,qv=counts(selected,left['minute'],s,qt)
                nn,no,nv=counts(names,left['native'],s,nt)
                nq,nqo,nqv=counts(selected,left['native'],s,nqt)
                gate=o>=max(5,ceil(.75*n))
                for k in THRESHOLDS:
                    t=limits[str(k)]; ref=classify(n,so,sv,k)
                    t['sip_'+ref]+=1
                    if ref=='unknown':continue
                    for proxy,pop,obs,adv in (('iex_minute',n,o,v),('iex_cohort',qn,qo,qv),('iex_native',nn,no,nv),('iex_native_cohort',nq,nqo,nqv)):
                        full=classify(pop,obs,adv,k) if pop else 'unknown'
                        t[proxy+'_bounds_'+('unknown' if full=='unknown' else 'agree' if full==ref else 'disagree')]+=1
                        if obs:
                            observed='pass' if 100*adv>=k*obs else 'fail'
                            t[proxy+'_observed_'+('agree' if observed==ref else 'disagree')]+=1
                            if not gate:t[proxy+'_observed_failed_gate_'+('agree' if observed==ref else 'disagree')]+=1
                        else:t[proxy+'_no_observed_peers']+=1
        result[label]={'direction_pairs':dict(signs),'native_direction_pairs':dict(native_signs),'thresholds':{k:dict(v) for k,v in limits.items()}}
    return {'entry_boundaries':len(iex),'groups':result,
            'interpretation':'SIP comparison only where its own full-universe threshold is identified; IEX native endpoint timing differs and is diagnostic, not a replacement. No imputation, trade or live feed substitution'}
