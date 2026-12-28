"""Offline distinct-observation peer recovery budget, never live substitution.

A direction for one stock at one aligned decision is repeated across N-1
full-universe target counts. Invert these aggregates exactly. Bound the
number of distinct genuine observations still needed for the unchanged
75% target-excluded coverage gate. Native directions are a separate proxy;
condition their possible overlap with IEX minute directions on the exact SIP
presence partitions, and never infer time alignment or price equivalence.
"""
import argparse
import json
from math import ceil
from pathlib import Path
from bot2_feed_overlap import audit,bounds,combine
from bot2_peer_history_review import capture_audit

PAIR_KEYS={'agree','disagree','iex_missing','sip_missing','both_missing'}


def gate_budget(n,b,observed,passes,gate=None):
    """Sharp bounds given total distinct observations and target-gate passes.

    At a boundary with O observed directions and per-target requirement g:
    O<g => no target passes; O=g => N-g pass; O>g => all N pass.
    Full target coverage needs O>=g+1. Enumerate feasible counts of the
    three kinds of boundary; all integer totals within each range attainable.
    """
    if gate is None:gate=max(5,ceil(.75*(n-1)))
    if (any(type(v) is not int for v in (n,b,observed,passes,gate)) or n<2 or b<0 or
            not 1<=gate<n or not 0<=observed<=n*b or not 0<=passes<=n*b):
        raise ValueError('Invalid peer budget inputs')
    g=gate;possibilities=[]
    for full in range(b+1):
        rem=passes-n*full
        if rem<0 or rem%(n-g):continue
        marginal=rem//(n-g);failed=b-full-marginal
        if failed<0:continue
        # Sum of O in boundaries below the gate after allocating observations
        # to fixed marginal and variable fully passed boundaries.
        low=max(0,observed-g*marginal-n*full)
        high=min(failed*(g-1),observed-g*marginal-(g+1)*full)
        if low>high:continue
        base=(g+1)*failed+marginal
        possibilities.append((full,marginal,failed,base-high,base-low))
    if not possibilities:raise ValueError('Infeasible peer gate aggregates')
    return dict(boundaries=b,population=n,required_other_peers=g,required_distinct_for_all_targets=g+1,
                observed_distinct=observed,expected_distinct=n*b,target_gate_passes=passes,
                fully_covered_boundaries=[min(x[0] for x in possibilities),max(x[0] for x in possibilities)],
                marginal_boundaries=[min(x[1] for x in possibilities),max(x[1] for x in possibilities)],
                failed_boundaries=[min(x[2] for x in possibilities),max(x[2] for x in possibilities)],
                additional_distinct_for_every_target=[min(x[3] for x in possibilities),max(x[4] for x in possibilities)])


def distinct(n,c,b,full_pairs,cohort_pairs):
    # Sum target-excluded pair counts: (N-1)*T across full universe;
    # C*T-K across the C target subset, where K is cohort's own support.
    if (any(type(v) is not int for v in (n,c,b,full_pairs,cohort_pairs)) or
            not 0<c<=n or n<2 or b<0 or not 0<=full_pairs<=b*n*(n-1) or
            not 0<=cohort_pairs<=b*c*(n-1) or full_pairs%(n-1)):
        raise ValueError('Nonintegral or invalid target peer counts')
    u=full_pairs//(n-1);co=c*u-cohort_pairs
    if not 0<=co<=b*c or not 0<=u-co<=b*(n-c):raise ValueError('Inconsistent cohort support')
    return dict(universe=u,cohort=co,remainder=u-co)


def pair_partition(row,n,iex,sip):
    if set(row)-PAIR_KEYS or any(type(v) is not int or not 0<=v<=n for v in row.values()) or sum(row.values())!=n:
        raise ValueError('Invalid matched direction partition')
    both=row.get('agree',0)+row.get('disagree',0)
    if both+row.get('sip_missing',0)!=iex or both+row.get('iex_missing',0)!=sip:
        raise ValueError('Matched direction margins do not reconcile')
    return {'sip_present':(sip,both),'sip_absent':(n-sip,row.get('sip_missing',0))}


def overlap_conditioned(n,minute,native,sip,minute_pair,native_pair):
    a=pair_partition(minute_pair,n,minute,sip);b=pair_partition(native_pair,n,native,sip)
    partitions=[bounds(size,obs,b[k][1]) for k,(size,obs) in a.items()]
    return combine(partitions)


def review(report,frozen,published):
    base=audit(report,frozen,published)
    if base['comparison_status']!='bounded':return {'status':'unavailable','reason':'Matched receipts required'}
    verified=capture_audit(report,frozen);n=len(frozen['volumes']);c=len(report['quality_cohort']['symbols'])
    if any(verified[f]['status']!='ok' for f in ('iex','sip')):
        return {'status':'unavailable','reason':'Exact peer counts not captured'}
    b=verified['iex']['entry_boundaries']
    if b!=verified['sip']['entry_boundaries']:raise ValueError('Incompatible peer boundaries')
    support={};budgets={}
    for f in ('iex','sip'):
        g=verified[f]['groups'];u=g['universe'];q=g['quality_cohort'];support[f]={};budgets[f]={}
        for metric,key,gkey in (('minute','minute_peer_pairs','strict_peer_gate_pass'),('native','native_peer_pairs','native_peer_gate_pass')):
            d=distinct(n,c,b,u[key],q[key]);support[f][metric]=d
            budgets[f][metric]=gate_budget(n,b,d['universe'],u[gkey])
    result={};match=verified['matched'];totals={'universe':b*n,'cohort':b*c,'remainder':b*(n-c)}
    if match['status']=='ok' and all('native_direction_pairs' in match['groups'][g] for g in ('universe','quality_cohort')):
        for label,group in [('universe','universe'),('cohort','quality_cohort'),('remainder',None)]:
            def partition(k):
                if group:return match['groups'][group][k]
                a=match['groups']['universe'][k];q=match['groups']['quality_cohort'][k]
                return {s:a.get(s,0)-q.get(s,0) for s in PAIR_KEYS}
            v=support['iex']['minute'][label];w=support['iex']['native'][label];z=support['sip']['minute'][label]
            result[label]=overlap_conditioned(totals[label],v,w,z,partition('direction_pairs'),partition('native_direction_pairs'))
        result['universe_stratified']=combine([result['cohort'],result['remainder']])
    else:
        for label,total in totals.items():result[label]=bounds(total,support['iex']['minute'][label],support['iex']['native'][label])
        result['universe_stratified']=combine([result['cohort'],result['remainder']])
    # Existing bounds library names the second source SIP, but here the
    # second source is IEX native. Rename it to prevent any mistaken live use.
    keys={'both_present':'both_present','sip_only':'native_only','iex_only':'minute_only','both_unusable':'neither_present'}
    native_overlap={label:dict(expected=v['expected'],minute=v['iex'],native=v['sip'],
                    cells={keys[k]:x for k,x in v['cells'].items()}) for label,v in result.items()}
    return dict(status='measured',session=base['session'],capture_status=base['status'],through=base['through'],boundaries=b,
                distinct_support=support,gate_budgets=budgets,native_minute_overlap=native_overlap,
                conditioning='SIP presence and disjoint cohort' if match['status']=='ok' and all('native_direction_pairs' in match['groups'][g] for g in ('universe','quality_cohort')) else 'marginal only',
                caveat='Distinct stock-boundary observations, not trades. The original peer gate is unchanged. Native time semantics differ; even sufficient aggregate capacity does not prove aligned per-boundary or price/direction equivalence. SIP is delayed.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(review(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
