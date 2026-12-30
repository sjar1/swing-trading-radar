"""Prior-only representative breadth challenger; never the original gate.

Five equal strata from prior native volume support and observed share volume.
No verified sector/cap metadata: do not claim sector or capitalization balance.
Fixed research seed chosen before Dec31 outcomes; retrospective analyses only
show design/sensitivity. Nominal exact SRS-without-replacement intervals use
hypergeometric inversion and Bonferroni across strata. Design assumptions and
proxy validity are unproved; hard missing-data bounds remain separate.
No live transport, trade rules, credential, order, or execution admission.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from math import comb,ceil
from statistics import median
from bot2_ranked_data_challenger import freeze,digest
from bot2_data_cohort import positive,indices
from bot2_peer_breadth import counts,totals,classify,THRESHOLDS,separated
from bot2_joint_context_pilot import _scope,_mm,_iex,_sip,QAGE,M
from bot2_moomoo_readonly import BENCHMARKS
from bot2_data_confidence import timestamp

VERSION='prior_stratified_breadth_v1'
SEED='7270eaffbe0d88b09ece7c6d1738bf885562d652340aa286f5b93b8e90d81eb3'
SIZES=(50,100,150,250,500)
PRIMARY=150
PRIMARY_ERROR_STRESS=20
ERROR_STRESS=(0,5,10,20,100)
# 5 strata, 2 tails each: nominal 95% simultaneous interval per target/window.
TAIL_DENOM=200


def plan(snapshot,published,prior_dates):
    p=freeze(snapshot,published,prior_dates);bins=indices(snapshot);profile={}
    for s,h in snapshot['volumes'].items():
        counts_by_day=[sum(positive(day[j]) for j in bins) for day in h]
        # Observed shares, not dollar volume: missing volumes never imputed.
        sums=[sum(day[j] for j in bins if positive(day[j])) for day in h]
        profile[s]=(min(counts_by_day),sum(counts_by_day),median(sums))
    ordered=sorted(profile,key=lambda s:(*profile[s],s));strata=[]
    for i in range(5):
        names=ordered[i*100:(i+1)*100]
        ranked=tuple(sorted(names,key=lambda s:(sha256(f'{SEED}|{p["session"]}|{i}|{s}'.encode()).digest(),s)))
        strata.append(ranked)
    return dict(version=VERSION,session=p['session'],frozen_digest=p['snapshot_id'],
        seed=SEED,primary=PRIMARY,strata=tuple(strata),cohort=tuple(p['original_cohort']),
        sample_digests={str(n):digest(tuple(s for h in strata for s in h[:n//5])) for n in SIZES},
        prior_only=True,sector_cap_metadata_verified=False,execution_admitted=False)


@lru_cache(maxsize=16384)
def _interval(N,n,x):
    """Integer-valued tail inversion for equal-tail hypergeometric CI.

    Coverage is nominal under genuine SRS within each stratum; retaining ties
    is conservative. 0 samples gives complete uncertainty. No probability
    guarantee for deterministic/conditioned market data or wrong proxy signs.
    """
    if any(type(v) is not int for v in (N,n,x)) or not 0<=x<=n<=N<=100:
        raise ValueError('invalid finite-population counts')
    if n==0:return 0,N
    if n==N:return x,x
    den=comb(N,n);ok=[]
    for K in range(x,N-n+x+1):
        lo=max(0,n-(N-K));hi=min(n,K)
        weights=[comb(K,j)*comb(N-K,n-j) for j in range(lo,hi+1)]
        a=sum(weights[:x-lo+1]);b=sum(weights[x-lo:])
        if TAIL_DENOM*a>=den and TAIL_DENOM*b>=den:ok.append(K)
    if not ok:raise AssertionError('empty exact interval')
    return min(ok),max(ok)


def _state(N,lo,hi,k):
    if 100*lo>=k*N:return 'pass'
    if 100*hi<k*N:return 'fail'
    return 'unknown'


def _bounds(strata,size,signs,target,stress):
    total=hard_lo=hard_hi=ci_lo=ci_hi=observed_count=up_count=sampled=0
    support=[]
    for h in strata:
        population=[s for s in h if s!=target];sample=[s for s in h[:size//5] if s!=target]
        N,n=len(population),len(sample);known=sum(signs[s] is not None for s in sample);up=sum(signs[s]==1 for s in sample)
        support.append(dict(expected=n,known=known,pass_80pct=n>0 and 5*known>=4*n))
        # Worst case missing and assumed bounded proxy misclassification within each stratum.
        e=ceil(stress*known/100);xlo=max(0,up-e);xhi=min(n,up+n-known+e)
        a,b=_interval(N,n,xlo)[0],_interval(N,n,xhi)[1]
        total+=N;sampled+=n;observed_count+=known;up_count+=up
        hard_lo+=xlo;hard_hi+=xhi+(N-n);ci_lo+=a;ci_hi+=b
    return dict(population=total,sampled=sampled,observed=observed_count,advancing=up_count,
        unknown_sample=sampled-observed_count,strata_support=support,
        strata_support_pass=all(q['pass_80pct'] for q in support),hard_bounds=[hard_lo,hard_hi],nominal95_bounds=[ci_lo,ci_hi])


def _signs(values,names):
    if not isinstance(values,dict) or set(values)!=set(names) or any(v is not None and (type(v) is not int or v not in (-1,0,1)) for v in values.values()):
        raise ValueError('foreign/malformed directions; missing must be explicit')


def review_signs(snapshot,published,prior_dates,decision,signs,*,reference=None,benchmark_signs=None,benchmark_reference=None):
    """In-memory directions from independently authenticated receipt adapter.

    No raw values/identities in results; later reference does not enter either
    estimate. A known reference disagreement or unresolved pass blocks a
    candidate. CI state is not the original 375-other-peer coverage gate.
    """
    p=plan(snapshot,published,prior_dates);scope,d=_scope(snapshot,published,prior_dates,decision)
    names=tuple(s for h in p['strata'] for s in h);_signs(signs,names)
    if reference is not None:_signs(reference,names)
    if benchmark_signs is not None:_signs(benchmark_signs,BENCHMARKS)
    if benchmark_reference is not None:_signs(benchmark_reference,BENCHMARKS)
    rt=None if reference is None else totals(names,reference);ot=totals(names,signs)
    out={}
    for n in SIZES:
        stress_groups={}
        for rate in ERROR_STRESS:
            market=_bounds(p['strata'],n,signs,None,rate)
            targets={str(k):{kind:Counter(dict(pass_count=0,fail_count=0,unknown_count=0,
                reference_confirmed_pass=0,reference_false_pass=0,reference_unknown_pass=0,
                qualified_pass_count=0,qualified_reference_confirmed=0,qualified_reference_false=0,qualified_reference_unknown=0)) for kind in ('hard','nominal95')} for k in THRESHOLDS}
            for s in p['cohort']:
                b=_bounds(p['strata'],n,signs,s,rate)
                for k in THRESHOLDS:
                    ref='unknown' if reference is None else classify(*counts(names,reference,s,rt),k)
                    for kind,field in (('hard','hard_bounds'),('nominal95','nominal95_bounds')):
                        state=_state(b['population'],*b[field],k);v=targets[str(k)][kind];v[state+'_count']+=1
                        if state=='pass':
                            v['reference_confirmed_pass' if ref=='pass' else 'reference_false_pass' if ref=='fail' else 'reference_unknown_pass']+=1
                            if b['strata_support_pass']:
                                v['qualified_pass_count']+=1
                                v['qualified_reference_confirmed' if ref=='pass' else 'qualified_reference_false' if ref=='fail' else 'qualified_reference_unknown']+=1
            stress_groups[str(rate)]=dict(market=market,quality_targets={k:{a:dict(v) for a,v in q.items()} for k,q in targets.items()})
        sample=tuple(s for h in p['strata'] for s in h[:n//5]);known=sum(signs[s] is not None for s in sample)
        refcounts=Counter('unknown' if reference is None or reference[s] is None else 'agree' if reference[s]==signs[s] else 'disagree' for s in sample if signs[s] is not None)
        out[str(n)]=dict(primary=n==PRIMARY,known=known,unknown=n-known,sample_sha256=p['sample_digests'][str(n)],
                         reference_partition=dict(refcounts),stress=stress_groups)
    gate=sum(counts(names,signs,s,ot)[1]>=375 for s in p['cohort'])
    # ETF-only alternative is a separate descriptive lane. It does NOT
    # estimate the 500-symbol breadth or replace the original peer gate.
    etf=None
    if benchmark_signs is not None:
        bn,bo,bu=totals(BENCHMARKS,benchmark_signs)
        etf=dict(expected=bn,known=bo,advancing=bu,vote_states={str(k):classify(bn,bo,bu,k) for k in THRESHOLDS},
                 reference_known=None if benchmark_reference is None else sum(benchmark_reference[s] is not None for s in BENCHMARKS),
                 reference_agreements=None if benchmark_reference is None else sum(benchmark_signs[s] is not None and benchmark_reference[s] is not None and benchmark_signs[s]==benchmark_reference[s] for s in BENCHMARKS),
                 estimates_market_breadth=False)
    return dict(version=VERSION,session=p['session'],decision=d.isoformat(),frozen_digest=p['frozen_digest'],
        primary_sample=PRIMARY,primary_error_stress_pct=PRIMARY_ERROR_STRESS,minimum_each_stratum_support_pct=80,
        proxy_error_bound_assumed_not_measured=True,strata_basis='prior_native_availability_and_observed_share_volume_only',
        caller_authentication_required=True,reference_provided=reference is not None,
        reference_known_full_population=None if rt is None else rt[1],original_peer_gate_pass_targets=gate,
        original_peer_gate_unchanged=True,nominal_interval_not_guarantee=True,sector_cap_metadata_verified=False,
        variants=out,benchmark_vote_only=etf,raw_values_retained=False,network_calls=0,execution_admitted=False,orders_submitted=0)


def review_context(snapshot,published,prior_dates,decision,audit_at,moomoo,iex,*,sip=None):
    """Existing exact joint-context receipt format, fixed primary 0s/5s age.

    Existing authorized live pilot only retains aggregates, so these raw
    in-memory functions are not attached to it or used to reconstruct data.
    """
    p,d=_scope(snapshot,published,prior_dates,decision);audit=timestamp(audit_at)
    if not d<=audit<=timestamp(p['closing'])+M or any(not isinstance(x,(list,tuple)) or len(x)!=2 for x in (moomoo,iex)):
        raise ValueError('unmatched context anchors')
    l=_mm(moomoo[0],p,d-15*M,d-15*M);r=_mm(moomoo[1],p,d,d)
    il,_=_iex(iex[0],p,d-15*M,d-15*M);ir,_=_iex(iex[1],p,d,d)
    signs={}
    for s in tuple(p['ranked'])+BENCHMARKS:
        x,y=l.get(s),r.get(s);u,v=il.get(s),ir.get(s)
        mm=(y[1]>x[1])-(y[1]<x[1]) if x and y and max(x[0],y[0])<=QAGE else None
        ix=separated(u[1],v[1]) if u and v and max(u[0],v[0])<=QAGE else None
        signs[s]=mm if ix is None else ix if mm is None or mm==ix else None
    ref=None
    if sip is not None:
        if not isinstance(sip,(list,tuple)) or len(sip)!=2 or audit<d+20*M:raise ValueError('immature reference')
        ref=_sip(sip,p,d,audit)
    return review_signs(snapshot,published,prior_dates,d,{s:signs[s] for s in p['ranked']},
        reference=None if ref is None else {s:ref[s] for s in p['ranked']},benchmark_signs={s:signs[s] for s in BENCHMARKS},
        benchmark_reference=None if ref is None else {s:ref[s] for s in BENCHMARKS})
