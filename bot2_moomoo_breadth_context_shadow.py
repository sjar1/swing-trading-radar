"""Offline two-anchor regular-price context for the original frozen market.

Stock Quote is a batched read-only *regular quote*, not minute trades or BBO.
A 250-name detailed screen never shrinks the 500-name peer denominator.
Both anchors must be causally fresh; later SIP signs are reference only.
No API access, volume mixing, raw retention, trading admission or gate change.
"""
from collections import Counter
from datetime import timedelta
from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import BENCHMARKS,code
from bot2_moomoo_regular_quote_pool import read_context,request_spec
from bot2_ranked_data_challenger import freeze
from bot2_peer_breadth import totals,counts,classify,THRESHOLDS,CELLS,risk_cell

PRIMARY=5
AGES=(2,5,15,30)
M=timedelta(minutes=1)
GROUPS=('universe','quality_cohort','prior250','benchmarks')

def _batches(plan):
    # 35 prior-ineligible names still count toward original peer denominator;
    # query as context only, never as candidate eligibility.
    names=tuple(plan['ranked'])
    return names[:396]+BENCHMARKS,names[396:]

def proposal(snapshot,published,prior_dates):
    p=freeze(snapshot,published,prior_dates)
    return dict(version='bot2_broad_regular_context_v1',session=p['session'],snapshot_id=p['snapshot_id'],
        requests=[request_spec(x) for x in _batches(p)],anchors=2,maximum_quote_posts=4,
        detailed_prior250=len(p['eligible'][:250]),peer_denominator=500,
        network_calls=0,admitted_for_execution=False)

def _anchor(inputs,p,cut):
    if not isinstance(inputs,(tuple,list)) or len(inputs)>2:raise ValueError('bounded anchor receipts')
    o,c=map(timestamp,(p['opening'],p['closing']))
    batches=_batches(p);observed={};why={s:'unrequested' for s in tuple(p['ranked'])+BENCHMARKS};previous=None
    for receipt,names in zip(inputs,batches):
        if tuple(receipt['names'])!=names:raise ValueError('wrong fixed roster/order')
        req,rec=map(timestamp,(receipt['requested_at'],receipt['received_at']))
        # No response at/after cutoff, no overlapping requests or reuse of
        # historical snapshot as a new anchor. Bounded age window.
        if not cut-timedelta(seconds=30)<=req<=rec<cut or previous is not None and req<previous:
            raise ValueError('noncausal or stale request timing')
        previous=rec
        res=read_context(receipt['payload'],names,o,c,req,rec,cut)
        why.update(res['statuses'])
        # read_context already validates all rows/foreign symbols/duplicates,
        # date, normal status and valid regular prices. Only those rows.
        rows={r['code']:r for r in receipt['payload']['data']['quote_list']}
        for s,age in res['ages'].items():
            if age<=0:continue
            observed[s]=(age,rows[code(s)]['last_price'])
    return observed,why

def _reference(ref,names,d,a):
    if ref is None:return {s:None for s in names}
    req,rec=map(timestamp,(ref['requested_at'],ref['received_at']))
    if (ref.get('feed')!='sip' or timestamp(ref['first_label'])!=d-16*M or
        timestamp(ref['last_label'])!=d-M or not d+20*M<=req<=rec<=a or set(ref['directions'])!=set(names) or
        any(v is not None and (type(v) is not int or v not in (-1,0,1)) for v in ref['directions'].values())):
        raise ValueError('unmatched or immature SIP reference')
    return ref['directions']

def review(snapshot,published,prior_dates,decision,lag,first,last,audit_at,reference=None):
    """Same prior roster, two snapshots 15m apart, common actual cutoffs.

    first/last each contain at most two exact planned batches. An unavailable
    batch remains unrequested. Supplied SIP directions must be independently
    verified exact endpoints from genuinely later authenticated receipt.
    """
    p=freeze(snapshot,published,prior_dates)
    d,a=map(timestamp,(decision,audit_at));o,c=map(timestamp,(p['opening'],p['closing']))
    if type(lag) is not int or lag not in (0,2,5) or not o+25*M<=d<c or (d-o)%(5*M):
        raise ValueError('unmatched original decision')
    end=d+timedelta(seconds=lag);start=end-15*M
    if not end<=a<c+timedelta(days=1) or end>=c:raise ValueError('cutoff unobserved')
    left,lwhy=_anchor(first,p,start);right,rwhy=_anchor(last,p,end)
    names=tuple(p['ranked']);allnames=names+BENCHMARKS
    ref=_reference(reference,allnames,d,a)
    groups={'universe':names,'quality_cohort':tuple(p['original_cohort']),
        'prior250':tuple(p['eligible'][:250]),'benchmarks':BENCHMARKS}
    if len(groups['prior250'])!=250 or len(groups['quality_cohort'])!=26:raise ValueError('insufficient fixed comparison cohort')
    out={}
    for age in AGES:
        signs={}
        for s in allnames:
            x,y=left.get(s),right.get(s)
            signs[s]=None if x is None or y is None or x[0]>age or y[0]>age else (y[1]>x[1])-(y[1]<x[1])
        mt,st=totals(names,signs),totals(names,ref)
        book={}
        for g,targets in groups.items():
            counts_pair=Counter()
            for s in targets:
                x,y=signs[s],ref[s]
                counts_pair['both_missing' if x is None and y is None else 'context_missing' if x is None else
                    'reference_missing' if y is None else 'agree' if x==y else 'disagree']+=1
            row=dict(expected=len(targets),first_fresh=sum(s in left and left[s][0]<=age for s in targets),
                last_fresh=sum(s in right and right[s][0]<=age for s in targets),
                paired=sum(signs[s] is not None for s in targets),direction_partition={k:counts_pair[k] for k in
                    ('both_missing','context_missing','reference_missing','agree','disagree')})
            if g!='benchmarks':
                # Every target has the unchanged full-market 499 other peers,
                # not 25/249; separate cohort is only a target stratum.
                gates=0;risk={str(k):Counter({c:0 for c in CELLS}) for k in THRESHOLDS}
                for s in targets:
                    n,nobs,nup=counts(names,signs,s,mt)
                    _,robs,rup=counts(names,ref,s,st)
                    passed=nobs>=375;gates+=passed
                    for k in THRESHOLDS:
                        pstate=classify(n,nobs,nup,k) if passed else 'unknown'
                        risk[str(k)][risk_cell(classify(n,robs,rup,k),pstate)]+=1
                row.update(expected_peers=499,required_other_peers=375,target_coverage_pass=gates,
                    bounds_reference_matrix={k:dict(v) for k,v in risk.items()})
            book[g]=row
        out[str(age)]={'groups':book,'primary':age==PRIMARY,
            'full_market_paired':mt[1],'required_for_all_targets':376,
            'full_market_shortfall':max(0,376-mt[1])}
    return dict(version='bot2_broad_regular_context_v1',session=p['session'],snapshot_id=p['snapshot_id'],
        original_decision=d.isoformat(),first_cutoff=start.isoformat(),last_cutoff=end.isoformat(),
        lag_seconds=lag,thresholds=out,first_status_counts=dict(Counter(lwhy.values())),
        last_status_counts=dict(Counter(rwhy.values())),independent_mature_reference=reference is not None,
        actual_regular_quote_endpoint_semantics_verified=False,execution_quote_count=0,
        minute_price_count=0,network_calls=0,admitted_for_execution=False)
