"""No-order diagnostic of DIA quote-direction repeatability.

A fixed, time-only sample of at most eight decisions is not a random sample
or live receipt. Bound unsampled missing-minute opportunities; never pool
cumulative captures as independent. For regular-session replication, select
first published closed capture per registered date; expose unavailable and
conflicting rereads, rather than replace missing evidence with a good result.
"""
import argparse
from datetime import date,timedelta
import json
from pathlib import Path
from bot2_dia_review import review
from bot2_feed_overlap import audit
from bot2_data_confidence import timestamp
from bot2_gap_retry import dia_quote_plan
from bot2_same_cutoff import common_support


def describe(report,frozen,published):
    raw=audit(report,frozen,published)
    out=dict(session=raw['session'],capture_status=raw['status'],through=raw['through'],
             captured_at=raw['captured_at'],published=raw['artifact_published'],snapshot_id=raw['snapshot_id'],
             regular_session=(timestamp(frozen['window']['close'])-timestamp(frozen['window']['open'])==timedelta(minutes=390)))
    r=review(report,frozen,published)
    if r['status']!='validated':return dict(out,status='unavailable',reason=r['reason'])
    g=r['quotes']['iex_pair_missing'];present=r['quotes']['iex_pair_present'];d=report['dia_recovery_paths']['data'];a=report['feeds']['iex']['quality'].get('entry_window_audit',{})
    count=g.get('sampled',0);fresh=g.get('quote_pair_fresh',0);agree=g.get('sip_sign_agree',0);disagree=g.get('sip_sign_disagree',0);unknown=g.get('sip_sign_unknown',0)
    total_missing=(a['data']['entry_decisions']-a['data']['proxies']['DIA']['valid_minute_direction'] if a.get('status')=='ok' else None)
    if total_missing is not None and not 0<=count<=total_missing:raise ValueError('Invalid full-window missing opportunities')
    untested=total_missing-count if total_missing is not None else None
    return dict(out,status='measured',eligible=d['eligible_decisions'],sampled=d['sampled_decisions'],
                sampled_original_present=present.get('sampled',0),sampled_original_missing=count,
                quote_pair_fresh=fresh,quote_pair_unavailable=count-fresh,confirmed_agreement=agree,
                reference_disagreement=disagree,reference_unknown=unknown,
                dia_only_context_headroom=g.get('dia_only_context_headroom',0),
                confirmed_fraction_of_sampled_missing=agree/count if count else None,
                direction_agreement_given_identified_reference=agree/(agree+disagree) if agree+disagree else None,
                full_window_missing_pairs=total_missing,untested_missing_pairs=untested,
                confirmed_full_window_bounds=[agree,agree+untested] if untested is not None else None,
                quote_endpoint_status=r['quote_endpoints'],original_valid_minutes=r['original_valid'],
                original_missing_minutes=r['original_missing'],alternate_bars=r['alternate_bars'],
                trade_census=r['trade_census'],
                caveat='Historical direction confirmation only; unresolved, unavailable and unsampled pairs never count as confirmed. No live receipt or strategy inference.')


def compare_same_session(first,first_frozen,first_published,second,second_frozen,second_published):
    a=describe(first,first_frozen,first_published);b=describe(second,second_frozen,second_published)
    if (a['session']!=b['session'] or a['snapshot_id']!=b['snapshot_id'] or
            not timestamp(a['published'])<timestamp(b['captured_at'])<=timestamp(b['published'])):
        raise ValueError('Require independent chronological captures of one frozen session')
    base=dict(session=a['session'],first=a,second=b,independent_regular_sessions=int(
        a['capture_status']==b['capture_status']=='closed' and a['regular_session'] and b['regular_session']))
    if a['status']!='measured' or b['status']!='measured':return dict(base,status='unavailable',reason='Two DIA diagnostics required')
    ap=dia_quote_plan(first_frozen,timestamp(a['through']))[1];bp=dia_quote_plan(second_frozen,timestamp(b['through']))[1]
    # Confirmed-agreement event includes only missing original minute pairs,
    # not conditional agreement where the original was already present.
    bound=common_support(a['confirmed_agreement'],b['confirmed_agreement'],ap,bp,1)
    equal=(a['through']==b['through'] and first['dia_recovery_paths']['data']==second['dia_recovery_paths']['data'])
    return dict(base,status='same_window_aggregate_match' if equal else 'same_window_changed' if a['through']==b['through'] else 'overlapping_partial_windows',
                shared_decision_bound=bound,
                caveat='Common time-plan identity is known, individual success identities are not. A matched aggregate is not raw quote equality or an independent day.')


def regular_review(items,expected):
    """items = (report, frozen, trusted artifact publication).

    First closed receipt is chosen by publication irrespective of result;
    same-window conflicting measured closed receipts are explicit failures of
    repeatability, and the first receipt's missing status is not overwritten.
    Caller must authenticate artifact metadata and ZIP digest before input.
    """
    if not expected or expected!=sorted(set(expected)):raise ValueError('Explicit chronological regular dates required')
    for d in expected:date.fromisoformat(d)
    rows={d:[] for d in expected};partials=set();seen=set()
    for report,frozen,pub in items:
        r=describe(report,frozen,pub);d=r['session']
        if d not in rows or not r['regular_session']:raise ValueError('Separate expected regular session required')
        key=(d,r['captured_at'])
        if key in seen:raise ValueError('Duplicate receipt identity')
        seen.add(key)
        if r['capture_status']!='closed':partials.add(d);continue
        rows[d].append((r,report))
    selected={};conflicts=[];unavailable=[];details={};missing=[]
    for d,receipts in rows.items():
        if not receipts:missing.append(d);continue
        ordered=sorted(receipts,key=lambda x:timestamp(x[0]['published']))
        first,initial=ordered[0];selected[d]=first
        details[d]={'first_status':first['status'],'closed_receipts':len(ordered),'later_measured':sum(r['status']=='measured' for r,_ in ordered[1:])}
        if (any(r['snapshot_id']!=first['snapshot_id'] for r,_ in ordered) or
                any(timestamp(a['published'])>=timestamp(b['captured_at']) for (a,_),(b,_) in zip(ordered,ordered[1:]))):
            conflicts.append(d);continue
        if first['status']!='measured':unavailable.append(d);continue
        if any(r['status']=='measured' and rep['dia_recovery_paths']['data']!=initial['dia_recovery_paths']['data'] for r,rep in ordered[1:]):
            conflicts.append(d)
    usable={d:r for d,r in selected.items() if d not in conflicts and r['status']=='measured'}
    tested={d:r for d,r in usable.items() if r['sampled_original_missing']>0}
    coverage_days=[r['confirmed_fraction_of_sampled_missing'] for r in tested.values()]
    return dict(expected_regular_sessions=expected,measured_closed_sessions=sorted(usable),missing_closed_sessions=missing,
                unavailable_first_closed=unavailable,conflicting_closed=conflicts,partial_only=sorted(partials-set(selected)),
                measured_days_with_missing_pair_test=sorted(tested),day_details=details,days=selected,
                summary=dict(independent_measured_days=len(usable),days_with_test=len(tested),
                             days_with_disagreement=sum(r['reference_disagreement']>0 for r in tested.values()),
                             days_with_unconfirmed_missing_pair=sum(r['confirmed_agreement']<r['sampled_original_missing'] for r in tested.values()),
                             worst_day_confirmed_fraction=min(coverage_days) if coverage_days else None,
                             mean_daily_confirmed_fraction=sum(coverage_days)/len(coverage_days) if coverage_days else None,
                             sampled_missing_pairs=sum(r['sampled_original_missing'] for r in tested.values()),
                             confirmed_agreement=sum(r['confirmed_agreement'] for r in tested.values()),
                             unconfirmed_pairs=sum(r['sampled_original_missing']-r['confirmed_agreement'] for r in tested.values())),
                caveat='One regular closed session per day, first publication fixed. Equal absence or no missing pairs is not evidence of recovery. Descriptive daily metrics only, not independent quote-trial confidence, launch eligibility or P&L.')



def joint_headroom(report,frozen,published):
    """Conditional sharp marginal bounds on quote-context engineering headroom.

    A confirmed DIA pair and three other complete contexts are not a signal.
    Without per-boundary identities, intersect target-slot capacity with the
    count of supported benchmark-missing boundaries. All repairs to other
    inputs are hypothetical authentic data restoration, not relaxation.
    """
    d=describe(report,frozen,published)
    if d['status']!='measured':return dict(status='unavailable',reason='Validated DIA diagnostic required')
    from bot2_entry_window_review import validate
    e=validate(report,'iex')
    if e is None or 'benchmark_windows' not in report['feeds']['iex']['quality']['entry_window_audit']['data']:
        return dict(status='unavailable',reason='Full entry-window audit required')
    a=report['feeds']['iex']['quality']['entry_window_audit']['data'];b=e['entry_decisions'];context=a['benchmark_windows']
    only=context['only_dia_missing'];other=context['other_proxy_missing'];strict=context['strict_four_complete'];gap=only+other
    if any(type(x) is not int or not 0<=x<=b for x in (only,other,strict)) or only+other+strict!=b:
        raise ValueError('Benchmark window partition mismatch')
    # The quote comparison reports SIP agreement and other-context support
    # separately; their joint support is not identified unless margins force it.
    fresh=d['quote_pair_fresh'];agree=d['confirmed_agreement'];head=d['dia_only_context_headroom']
    qlo=max(0,agree+head-fresh);qhi=min(agree,head)
    if not 0<=qlo<=qhi<=only:raise ValueError('Invalid confirmed DIA-context capacity')
    native=context['only_dia_missing_native_pair_available']
    if type(native) is not int or not 0<=native<=only:raise ValueError('Invalid native context capacity')
    result={}
    for label,g in e['groups'].items():
        if 'missing_input_patterns' not in g:return dict(status='unavailable',reason='Exact joint-gap patterns required')
        n=g['symbols'];slots=g['slots'];patterns=g['missing_input_patterns']
        if slots!=b*n or g['missing_input_slots'].get('benchmark_gap',0)!=gap*n:
            raise ValueError('Benchmark target-slot denominator mismatch')
        other_sets=((),('peer_coverage',),('minute_gap',),('peer_coverage','minute_gap'))
        rows={}
        for repairs in other_sets:
            # Only target slots needing a benchmark repair and no remaining
            # reason outside the separately specified restoration set.
            candidate=sum(v for key,v in patterns.items() if key!='-' and 'benchmark_gap' in key.split('|') and
                         set(key.split('|'))<=set(repairs)|{'benchmark_gap'})
            rows['|'.join(repairs) or 'none']=dict(benchmark_dependent_slots=candidate,
                quote_and_hypothetical_repairs_additional=[max(0,candidate+n*qlo-gap*n),min(candidate,n*qhi)])
        result[label]=rows
    return dict(status='bounded',session=d['session'],through=d['through'],entry_boundaries=b,
                confirmed_quote_context_boundaries=[qlo,qhi],native_context_available_boundaries=native,
                quote_native_context_overlap_bounds=[max(0,qlo+native-only),min(qhi,native)],
                groups=result,caveat='Quote direction confirmation only, not original bar availability. Other data restoration hypothetical; no gate change, candidate, trade or P&L inference.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(describe(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
