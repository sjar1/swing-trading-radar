"""Offline matched-direction evidence, not a live blended feed.

Only complete same-source endpoint pairs enter the direction maps. The
counterfactual complement abstains on conflicts and reports directional risk
against a later delayed-SIP reference. No combined prices or volumes, no
changed gates, and no actual admission. Requires transient normalized records;
existing aggregate receipts cannot reconstruct membership or direction.
"""
from collections import Counter
from datetime import timedelta
from math import ceil
from bot2_crossfeed_asof import _names,_window,_index,_at,M,DELAYS
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import classify,counts,totals,risk_cell,CELLS,THRESHOLDS

MODES=(('moomoo_rt','open'),('moomoo_rt','close'),
       ('moomoo_kline','open'),('moomoo_kline','close'))
PARTS=('both_missing','iex_only','alternate_only','both_agree','conflict')


def _sign(idx,source,symbol,mode,decision,cutoff):
    a=_at(idx,source,symbol,decision-16*M,mode,cutoff)[1]
    b=_at(idx,source,symbol,decision-M,mode,cutoff)[1]
    if a is None or b is None:return None
    return (b[3]>a[3])-(b[3]<a[3])


def _group_signs(names,idx,source,mode,decision,cutoff):
    return {s:_sign(idx,source,s,mode,decision,cutoff) for s in names}


def _valid(sign):
    return sign is None or type(sign) is int and sign in (-1,0,1)


def pair_audit(names,cohort,base,alternate,reference,reference_cutoff_mature):
    """Sharp breadth-risk partitions conditional on supplied direction maps.

    The comparison is a counterfactual context hypothesis only. Target-self
    exclusion is applied against the full frozen roster, including missing
    peer names. A missing reference is unknown, never a confirmation.
    """
    if (not 2<=len(names)<=500 or len(set(names))!=len(names)
        or not 1<=len(cohort)<=26 or len(set(cohort))!=len(cohort) or not set(cohort)<=set(names)
        or type(reference_cutoff_mature) is not bool
        or any(set(m)!=set(names) or not all(_valid(x) for x in m.values()) for m in (base,alternate,reference))
        or not reference_cutoff_mature and any(x is not None for x in reference.values())):
        raise ValueError('invalid exact direction scope')
    complement={};parts={};added_ref={};lost_ref={}
    for s in names:
        x,y,z=base[s],alternate[s],reference[s]
        if x is None and y is None:
            p='both_missing';v=None
        elif x is None:
            p='alternate_only';v=y
            added_ref[s]='unknown' if z is None else 'agree' if z==v else 'disagree'
        elif y is None:p='iex_only';v=x
        elif x==y:p='both_agree';v=x
        else:
            p='conflict';v=None
            lost_ref[s]='unknown' if z is None else 'iex_agree' if z==x else 'alternate_agree' if z==y else 'both_disagree'
        parts[s]=p;complement[s]=v
    views={'iex':base,'alternate':alternate,'conflict_abstaining_complement':complement}
    total={k:totals(names,v) for k,v in views.items()};ref_total=totals(names,reference)
    need=max(5,ceil(.75*(len(names)-1)))
    out={}
    for group,targets in (('universe',names),('quality_cohort',cohort)):
        partition=Counter(parts[s] for s in targets)
        added=Counter(added_ref[s] for s in targets if s in added_ref)
        conflicts=Counter(lost_ref[s] for s in targets if s in lost_ref)
        groups={}
        for label,values in views.items():
            coverage=0;new=0;lost=0;risks={str(k):Counter() for k in THRESHOLDS}
            for s in targets:
                n,o,a=counts(names,values,s,total[label])
                _,bo,_=counts(names,base,s,total['iex'])
                _,ro,ra=counts(names,reference,s,ref_total)
                gate=o>=need;original_gate=bo>=need
                coverage+=int(gate);new+=int(gate and not original_gate);lost+=int(original_gate and not gate)
                for k in THRESHOLDS:
                    proxy=classify(n,o,a,k) if gate else 'unknown'
                    ref=classify(n,ro,ra,k) if reference_cutoff_mature else 'unknown'
                    risks[str(k)][risk_cell(ref,proxy)]+=1
            groups[label]=dict(distinct=sum(values[s] is not None for s in targets),
                target_peer_count_passes=coverage,new_peer_count_passes=new,lost_peer_count_passes=lost,
                risk={k:{c:v[c] for c in CELLS} for k,v in risks.items()})
        out[group]=dict(symbols=len(targets),members={k:partition[k] for k in PARTS},
            alternate_only_reference={k:added[k] for k in ('agree','disagree','unknown')},
            conflict_reference={k:conflicts[k] for k in ('iex_agree','alternate_agree','both_disagree','unknown')},
            views=groups)
    return dict(expected_peers=len(names)-1,required_other_peers=need,
                reference_cutoff_mature=reference_cutoff_mature,reference_directions_observed=ref_total[1],groups=out,
                diagnostic_only=True,execution_admitted=False)


def review(records,roster,cohort,opening,closing,audit_at,decisions):
    """Evaluate actual pre-cutoff same-source directions and delayed reference.

    No use of the next minute during delay sensitivity. SIP reference is
    considered only when audit time is >=20 minutes after the original
    boundary; the actual received/revision timestamps still constrain it.
    Four Moomoo source/label hypotheses remain separate; none is accepted.
    """
    names=_names(roster);quality=_names(cohort)
    if len(names)<2 or set(names)&set(BENCHMARKS) or not set(quality)<=set(names) or len(quality)>26:
        raise ValueError('invalid frozen peer universe')
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(d<o+25*M for d in ds):
        raise ValueError('require original entry-time endpoint history')
    idx,timing=_index(records,set(names)|set(BENCHMARKS),o,c,a)
    entries=[]
    for d in ds:
        ref_ready=a>=d+20*M
        reference=_group_signs(names,idx,'sip','open',d,a) if ref_ready else dict.fromkeys(names)
        row=dict(decision_boundary=d.isoformat(),reference_cutoff=a.isoformat() if ref_ready else None,delays={})
        for lag in DELAYS:
            cutoff=d+timedelta(seconds=lag)
            if cutoff>min(a,c):
                row['delays'][str(lag)]={'status':'unavailable_cutoff_not_observed','cutoff':cutoff.isoformat()}
                continue
            base=_group_signs(names,idx,'iex','open',d,cutoff)
            hypotheses={}
            for source,mode in MODES:
                alternate=_group_signs(names,idx,source,mode,d,cutoff)
                hypotheses[source+'/'+mode]=pair_audit(names,quality,base,alternate,reference,ref_ready)
            row['delays'][str(lag)]=dict(status='counterfactual_only',cutoff=cutoff.isoformat(),hypotheses=hypotheses)
        entries.append(row)
    return dict(schema='bot2_crossfeed_peer_agreement_v1',timing=timing,entries=entries,
                finality_verified=False,label_semantics_verified=False,
                live_delayed_sip_substitution=False,prices_or_volumes_merged=False,
                execution_admitted=False,orders_submitted=0,
                caveat='Requires actual normalized transient receipts; retrospective SIP is not live, and counterfactual membership is not a live feed or a signal.')
