"""Offline feasibility of the endpoint-complement challenger and fixed samples.

Authenticated existing aggregate margins cannot identify price-envelope
separation or symbol membership across feed/availability categories. Bound
the maximum possible additions (zero lower bound). Fixed regular-session
sampling is a pre-registered diagnostic proposal, not current collector code.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from bot2_peer_market_review import review
from bot2_data_confidence import timestamp
from bot2_gap_retry import decision_times,peer_quote_plan,M

FIXED_OFFSETS={'morning':(25,40,55),'midday':(25,130,235),'closed':(130,235,340)}


def fixed_plan(frozen,cutoff,slot):
    """Fixed offsets from regular open, no outcomes, substitution or extra GET.

    Retain only already completed decisions. The missing offsets stay explicit;
    do not fill them with alternative times to make the samples comparable.
    Shortened sessions are excluded from this regular-day proposal.
    """
    if slot not in FIXED_OFFSETS:raise ValueError('Unknown slot')
    window=frozen['window'];start=timestamp(window['open']);close=timestamp(window['close'])
    if close-start!=390*M:return dict(status='excluded_nonregular_session',slot=slot)
    cutoff=timestamp(cutoff)
    n,_,_,batches=peer_quote_plan(frozen,cutoff)
    eligible=set(decision_times(frozen,cutoff));wanted=[start+k*M for k in FIXED_OFFSETS[slot]]
    selected=[t for t in wanted if t in eligible];stamps=sorted({t for d in selected for t in (d-15*M,d)})
    planned=len(stamps)*len(batches)
    if len(selected)>3 or planned>36:raise ValueError('Unexpected fixed plan budget')
    return dict(status='research_plan_only',slot=slot,eligible_boundaries=n,
                selected=[t.isoformat() for t in selected],missing=[t.isoformat() for t in wanted if t not in eligible],
                requested_endpoints=len(stamps),planned_batches=planned,
                caveat='Fixed regular-session diagnostic proposal; same request cap. Prior-only frozen population; no live strategy changes.')


def opportunity(report,frozen,published):
    """Count exact per-sample cause margins and optimistic incremental bounds.

    Any strict complement needs an unresolved baseline, a native-unavailable
    pair, and at least one accepted fresh quote at an original-missing
    endpoint. The joint identities/price intervals are not published.
    """
    validated=review(report,frozen,published)
    detail=validated.get('temporal_detail');q=validated.get('temporal_quote_detail')
    if detail is None or q is None:return dict(status='unavailable',reason='Missing validated temporal and sampled quote margins')
    base=report['peer_quote_recovery']['data']['evaluation'];need=base['required_distinct_for_all_targets'];out={}
    for g,rows in q.items():
        why={r['time']:r for r in detail[g]};b=base['groups'][g]['alternatives']['range_or_quote_band']['boundary_rows'] if rows else []
        results=[]
        for row,r in zip(rows,b):
            if row['time']!=r['time']:raise ValueError('Sample boundary mismatch')
            missing=row['original_missing'];first=missing['first'].get('fresh',0);last=missing['last'].get('fresh',0)
            native=why[row['time']]['range_reasons'].get('native_unavailable',0)
            unresolved=row['symbols']-r['distinct_observed'];upper=min(native,unresolved,first+last)
            deficit=max(0,need-r['full_market_observed'])
            results.append(dict(time=row['time'],symbols=row['symbols'],baseline_observed=r['distinct_observed'],
                native_unavailable=native,unresolved_baseline=unresolved,missing_fresh_endpoints=first+last,
                strict_complement_additions_bound=[0,upper],
                full_market_deficit=deficit,
                maximum_count_deficit_closed=min(deficit,upper) if g=='universe' else None))
        out[g]=results
    return dict(status='bounded',session=report['session'],groups=out,
                caveat='Optimistic marginal-only capacity bound; no actual new direction, coverage repair, reference agreement or trading inference.')


def empirical_score(report,frozen,published):
    """Score the fixed endpoint challenger on an authenticated actual receipt.

    Caller verifies artifact ownership, publication, checksum and actual
    checkout. Partial/same-development-day receipts can show data recovery
    but do not contribute a prospective independent session. No P&L inference.
    """
    v=review(report,frozen,published);data=v.get('endpoint_recovery')
    if data is None:return dict(status='unavailable',session=report.get('session'),reason='Validated endpoint recovery evidence required')
    section=report['peer_endpoint_recovery']['data']['evaluation'];groups={}
    for g,z in data.items():
        ref=Counter();source=Counter();rows=[]
        raw=section['groups'][g]['alternatives']
        before=raw.get('range_or_quote_band',{}).get('boundary_rows',[])
        after=raw.get('endpoint_complement',{}).get('boundary_rows',[])
        for b,a,d in zip(before,after,z['incremental']):
            ref.update(d['reference']);source.update(d['source'])
            rows.append(dict(time=d['time'],symbols=d['symbols'],original=b['original_observed'],
                baseline=b['distinct_observed'],challenger=a['distinct_observed'],added=d['additional'],
                remaining=d['symbols']-a['distinct_observed'],
                baseline_full_target_gate=b['target_gate_pass']==d['symbols'],
                challenger_full_target_gate=a['target_gate_pass']==d['symbols'],
                new_full_target_gate=b['target_gate_pass']<d['symbols'] and a['target_gate_pass']==d['symbols'],
                reference=d['reference'],source=d['source'],
                baseline_breadth_pass=b['breadth_pass'],challenger_breadth_pass=a['breadth_pass'],
                challenger_false_pass=a['false_pass'],challenger_unresolved_pass=a['unresolved_pass']))
        base=z['alternatives'].get('range_or_quote_band',{})
        candidate=z['alternatives'].get('endpoint_complement',{})
        recovered=base.get('distinct',{})
        control={k:recovered.get('recovered_ref_'+k,0) for k in ('agree','disagree','unknown')}
        groups[g]=dict(boundaries=rows,incremental=sum(r['added'] for r in rows),
                       new_full_target_gate_boundaries=sum(r['new_full_target_gate'] for r in rows),reference=dict(ref),source=dict(source),
                       control_reference=control,control=base,challenger=candidate)
    regular=timestamp(frozen['window']['close'])-timestamp(frozen['window']['open'])==390*M
    eligible=(regular and v.get('capture_status')=='closed' and report['session']>'2026-12-28'
              and v['quote_capture']['status']=='complete' and v['quote_capture']['sampled_boundaries']==3)
    return dict(status='measured',version='strict_endpoint_complement_v1',session=report['session'],
                capture_status=v.get('capture_status'),through=report['through'],quote_capture=v['quote_capture'],
                eligible_for_prospective_screen=eligible,groups=groups,
                caveat='Actual observed contextual directions only, not missing trade prices or trades. Eligibility requires independently authenticated first valid closed daily receipt; same-day development does not add a day.')


def screen_first_five(scores):
    """Evaluate first five admissible independent daily scores, no reselection.

    Inputs must come from empirical_score on the externally authenticated
    first valid closed regular receipt for each day. Reject duplicate days;
    ineligible/missing days are listed, not scored as no trades or wins.
    """
    dates=[x.get('session') for x in scores]
    if any(not isinstance(d,str) or not d for d in dates) or len(set(dates))!=len(dates):
        raise ValueError('Require one receipt per independent session')
    ordered=sorted(scores,key=lambda x:x['session'])
    eligible=[x for x in ordered if x.get('status')=='measured' and x.get('eligible_for_prospective_screen')]
    if any(x.get('version')!='strict_endpoint_complement_v1' for x in eligible):raise ValueError('Unexpected challenger version')
    first=eligible[:5];missing=[x['session'] for x in ordered if x not in eligible]
    positive=0;gates=0;ref=Counter();control=Counter();false=0;unresolved=0
    for x in first:
        y=x['groups']['universe'];positive+=y['incremental']>0;gates+=y['new_full_target_gate_boundaries']
        ref.update(y['reference']);control.update(y['control_reference'])
        risk=y['challenger']['risk'];false+=sum(r['false_pass'] for r in risk.values());unresolved+=sum(r['unresolved_pass'] for r in risk.values())
    known=ref['agree']+ref['disagree'];base_known=control['agree']+control['disagree'];total=sum(ref.values());base_total=sum(control.values())
    # Integer cross-products preserve exact fractions and undefined stays None.
    rate_ok=None if min(known,base_known,total,base_total)==0 else (ref['disagree']*base_known<=control['disagree']*known and ref['unknown']*base_total<=control['unknown']*total)
    checks=dict(positive_at_least_four=positive>=4,new_gate_at_least_one=gates>=1,no_known_false_or_unresolved=false==unresolved==0,reference_rates_no_worse=rate_ok)
    status='awaiting_independent_days' if len(first)<5 else 'reject_screening_batch' if False in checks.values() else 'inconclusive' if None in checks.values() else 'passes_research_screen_only'
    return dict(status=status,days=len(first),dates=[x['session'] for x in first],excluded_dates=missing,
                later_not_selected=[x['session'] for x in eligible[5:]],positive_days=positive,new_gate_boundaries=gates,
                incremental_reference=dict(ref),control_reference=dict(control),known_false_passes=false,
                unresolved_passes=unresolved,checks=checks,
                caveat='Research screening only; independent sessions, not proof of profitability, strategy quality or authorization. No reset or choosing the best five.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    p.add_argument('--empirical',action='store_true')
    a=p.parse_args();fn=empirical_score if a.empirical else opportunity;print(json.dumps(fn(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
