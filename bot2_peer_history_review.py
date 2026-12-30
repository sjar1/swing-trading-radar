"""Fail-closed offline audit of aggregate peer and prior SIP receipts.
No raw observations, trades or networking. One capture at a time; cumulative
snapshots must not be pooled as independent market observations.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from bot2_data_confidence import snapshot_id,timestamp
from bot2_data_cohort import rank
from bot2_entry_window_review import validate as entry_validate
from bot2_sip_commitment import compare_receipts,audit_commitment,audit_volume_probe
from bot2_peer_breadth import THRESHOLDS,STATES,PROXIES,METHODS,CELLS,EVENTS,risk_cell

HEX=re.compile(r'[0-9a-f]{64}')


def count(n,maximum):
    if type(n) is not int or not 0<=n<=maximum:raise ValueError('Invalid count')
    return n


def total(row,keys,n):
    if sum(count(row.get(k,0),n) for k in keys)!=n:raise ValueError('Invalid count partition')


def validate_risk(row,k,slots,size):
    cells=row['cells'];bounds=row['boundaries']
    if set(cells)!=set(CELLS) or set(bounds)!=(set(EVENTS)|{'with_targets'}):
        raise ValueError('Invalid directional risk schema')
    total(cells,CELLS,k)
    occupied=count(bounds['with_targets'],slots)
    if not (k+size-1)//size<=occupied<=min(k,slots):
        raise ValueError('Invalid occupied time boundaries')
    for event,keys in EVENTS.items():
        n=sum(cells[key] for key in keys);b=count(bounds[event],occupied)
        if not (n+size-1)//size<=b<=min(n,occupied):
            raise ValueError('Invalid time-boundary count')
    pass_events=[bounds[k] for k in ('any_false_pass','any_unresolved_pass','any_confirmed_pass')]
    if not max(pass_events)<=bounds['any_proxy_pass']<=sum(pass_events):
        raise ValueError('Inconsistent pass boundary union')
    return cells


def legacy_joint_bounds(reference,proxy,agree,disagree,slots,size):
    """Sharp integer cell/event bounds from old aggregate-only receipts.

    Exact candidate and reference row/column margins plus identified matches
    and disagreements constrain the 3x3 table. Enumerate one free cell and
    the endpoints of the feasible second cell: every reported objective is
    linear. Boundary limits are conservative count-derived limits, not
    measured timestamps or independent observations.
    """
    if type(slots) is not int or slots<0 or type(size) is not int or size<1:
        raise ValueError('Invalid time denominator')
    n=slots*size
    if set(reference)!=set(STATES) or set(proxy)!=set(STATES):
        raise ValueError('Invalid state margins')
    total(reference,STATES,n);total(proxy,STATES,n)
    A=count(agree,n);D=count(disagree,n)
    P,F,U=[reference[s] for s in STATES];cp,cf,cu=[proxy[s] for s in STATES]
    known_unknown=P+F-A-D
    if not 0<=known_unknown<=cu or cu-known_unknown>U:
        raise ValueError('Inconsistent known comparisons')
    lows={};highs={}
    def record(vals):
        cells=dict(zip(CELLS,vals))
        metrics={**cells,**{e:sum(cells[c] for c in keys) for e,keys in EVENTS.items()}}
        for key,value in metrics.items():
            lows[key]=min(lows.get(key,value),value)
            highs[key]=max(highs.get(key,value),value)
    # a=reference pass/proxy pass; b=reference pass/proxy fail.
    for a in range(min(A,P,cp)+1):
        lower=max(0,A+D-F-a,a+D-cp)
        upper=min(D,P-a,a+cf-A)
        if lower>upper:continue
        for b in {lower,upper}:
            vals=(a,b,P-a-b,D-b,A-a,F-D+b-A+a,cp-D+b-a,cf-A+a-b,cu-known_unknown)
            if min(vals)<0:raise ValueError('Internal feasible set mismatch')
            record(vals)
    if not lows:raise ValueError('No feasible joint table')
    return dict(cells={c:[lows[c],highs[c]] for c in CELLS},
                event_slots={e:[lows[e],highs[e]] for e in EVENTS},
                boundary_bounds={e:[(lows[e]+size-1)//size,min(highs[e],slots)] for e in EVENTS},
                interpretation='Sharp slot bounds, conservative time-boundary bounds. No exact cell or boundary is inferred from a non-singleton interval.')


def archived_bounds(matched,iex):
    out={}
    for label,row in matched['groups'].items():
        m=iex['groups'][label]
        results={}
        for key,t in row['thresholds'].items():
            ref={state:t.get('sip_'+state,0) for state in STATES}
            result={}
            for proxy,field in (('iex_minute','minute'),('iex_native','native'),('iex_cohort','cohort')):
                if proxy=='iex_native' and 'native_direction_pairs' not in row:continue
                candidate={state:m['thresholds'][key].get(field+'_'+state,0) for state in STATES}
                result[proxy+'_bounds']=legacy_joint_bounds(ref,candidate,t.get(proxy+'_bounds_agree',0),
                    t.get(proxy+'_bounds_disagree',0),matched['entry_boundaries'],m['symbols'])
            results[key]=result
        out[label]=results
    return out


def validate_prior_support(by_day,support,slots):
    """Reject impossible aggregate support margins, without raw values.

    The four cumulative thresholds partition the slot population into
    disjoint degree buckets. Day totals give necessary lower/upper bounds
    on each threshold and the total positives. These are consistency
    checks, not proof of a particular assignment or volume history.
    """
    if type(slots) is not int or slots<1 or len(by_day)!=14 or set(support)!={'10','12','13','14'}:
        raise ValueError('SIP support denominator')
    positives=[count(x['positive'],slots) for x in by_day]
    counts=[count(support[str(j)],slots) for j in (10,12,13,14)]
    if counts!=sorted(counts,reverse=True):
        raise ValueError('SIP support not nested')
    a,b,c,d=counts
    buckets=((slots-a,0,9),(a-b,10,11),(b-c,12,12),(c-d,13,13),(d,14,14))
    total_positive=sum(positives)
    if not sum(n*lo for n,lo,hi in buckets)<=total_positive<=sum(n*hi for n,lo,hi in buckets):
        raise ValueError('SIP support inconsistent with total positive observations')
    # Any k-day subset must contain at least the positives forced by
    # the other 14-k days, and no more than the bucket upper degree.
    ordered=sorted(positives)
    for k in range(1,15):
        lower=sum(n*max(0,lo-(14-k)) for n,lo,hi in buckets)
        upper=sum(n*min(k,hi) for n,lo,hi in buckets)
        if sum(ordered[:k])<lower or sum(ordered[-k:])>upper:
            raise ValueError('SIP support inconsistent with day margins')
    return total_positive


def capture_audit(report,frozen):
    if (report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0 or
        report['raw_retention']!='temporary_runner_only' or report['session']!=frozen['window']['date'] or
        report['snapshot_id']!=snapshot_id(frozen) or report['quality_cohort']['symbols']!=rank(frozen) or
        report['status'] not in ('partial','closed')):
        raise ValueError('Wrong capture or frozen roster')
    if not timestamp(frozen['window']['open'])<=timestamp(report['through'])<timestamp(report['captured_at']):
        raise ValueError('Invalid capture chronology')
    n=len(frozen['volumes']);groups={'universe':n,'quality_cohort':len(rank(frozen))}
    results={};measured={}
    for feed in ('iex','sip'):
        q=report['feeds'].get(feed,{}).get('quality',{})
        peer=q.get('peer_breadth',{})
        if peer.get('status')!='ok':
            results[feed]=dict(status='unavailable',reason=peer.get('reason','not_captured'));continue
        base=entry_validate(report,feed)
        if base is None:raise ValueError('Missing independent coverage audit')
        d=peer['data'];slots=d['entry_boundaries']
        if slots!=base['entry_decisions'] or set(d['groups'])!=set(groups):
            raise ValueError('Mismatched entry windows')
        for label,size in groups.items():
            row=d['groups'][label];k=slots*size;maximum=k*(n-1)
            if row['slots']!=k or row['symbols']!=size or row['expected_peer_pairs']!=maximum:
                raise ValueError('Peer denominator mismatch')
            for key in ('minute_peer_pairs','native_peer_pairs'):count(row[key],maximum)
            gate=count(row['strict_peer_gate_pass'],k)
            ng=count(row['native_peer_gate_pass'],k)
            only=count(row['native_gate_only'],k)
            if gate!=k-base['groups'][label]['missing_input_slots'].get('peer_coverage',0) or only>min(k-gate,ng):
                raise ValueError('Peer gate mismatch')
            if set(row['thresholds'])!={str(t) for t in THRESHOLDS}:raise ValueError('Unexpected threshold family')
            for t in row['thresholds'].values():
                for proxy in ('minute','native','cohort'):
                    total(t,[proxy+'_'+s for s in ('pass','fail','unknown')],k)
                known=k-t.get('minute_unknown',0)
                if count(t.get('identified_despite_failed_peer_gate',0),k)>min(known,k-gate):
                    raise ValueError('Invalid failed-gate identification')
                for prefix,ref in (('native_vs_minute','native'),('cohort_vs_universe','cohort')):
                    if sum(count(t.get(prefix+'_'+s,0),k) for s in ('agree','disagree'))>min(known,k-t.get(ref+'_unknown',0)):
                        raise ValueError('Invalid paired threshold comparisons')
        results[feed]=dict(status='ok',entry_boundaries=slots,groups=d['groups'])
        measured[feed]=d
    cross=report.get('peer_breadth_matched',{})
    if cross.get('status')=='ok':
        if set(measured)!= {'iex','sip'}:raise ValueError('Matched report requires both feeds')
        d=cross['data']
        if any(v['entry_boundaries']!=d['entry_boundaries'] for v in measured.values()):
            raise ValueError('Matched cutoff mismatch')
        if set(d['groups'])!=set(groups):raise ValueError('Matched populations differ')
        version=d.get('directional_risk_version')
        if version is not None and (version!=1 or type(version) is not int):
            raise ValueError('Unknown directional risk version')
        for label,size in groups.items():
            row=d['groups'][label];slots=d['entry_boundaries'];k=slots*size
            if set(row['thresholds'])!={str(t) for t in THRESHOLDS}:
                raise ValueError('Unexpected matched threshold family')
            if version==1 and set(row['directional_risk'])!=set(row['thresholds']):
                raise ValueError('Directional risk thresholds missing')
            if 'sole_peer_headroom' in row and (version!=1 or set(row['sole_peer_headroom'])!=set(row['thresholds'])):
                raise ValueError('Invalid sole-peer thresholds')
            for field in ('direction_pairs','native_direction_pairs'):
                if field in row:total(row[field],('agree','disagree','iex_missing','sip_missing','both_missing'),k)
            for key,t in row['thresholds'].items():
                ref=measured['sip']['groups'][label]['thresholds'][key]
                for s in ('pass','fail','unknown'):
                    if t.get('sip_'+s,0)!=ref.get('minute_'+s,0):raise ValueError('SIP reference mismatch')
                known=k-t.get('sip_unknown',0)
                proxies=('iex_minute','iex_cohort','iex_native','iex_native_cohort') if 'native_direction_pairs' in row else ('iex_minute','iex_cohort')
                for proxy in proxies:
                    total(t,[proxy+'_bounds_'+s for s in ('agree','disagree','unknown')],known)
                    total(t,[proxy+'_observed_agree',proxy+'_observed_disagree',proxy+'_no_observed_peers'],known)
                    for s in ('agree','disagree'):
                        if count(t.get(proxy+'_observed_failed_gate_'+s,0),known)>t.get(proxy+'_observed_'+s,0):
                            raise ValueError('Invalid failed-gate comparison')
                if version==1:
                    risk=row['directional_risk'][key]
                    if set(risk)!={p+'_'+m for p in PROXIES for m in METHODS}:
                        raise ValueError('Missing proxy risk')
                    for p in PROXIES:
                        for method in METHODS:
                            cells=validate_risk(risk[p+'_'+method],k,slots,size)
                            for state in STATES:
                                if sum(cells[risk_cell(state,v)] for v in STATES)!=t.get('sip_'+state,0):
                                    raise ValueError('Directional risk reference mismatch')
                            agree=cells[risk_cell('pass','pass')]+cells[risk_cell('fail','fail')]
                            disagree=cells[risk_cell('pass','fail')]+cells[risk_cell('fail','pass')]
                            unknown=cells[risk_cell('pass','unknown')]+cells[risk_cell('fail','unknown')]
                            unknown_key=p+'_bounds_unknown' if method=='bounds' else p+'_no_observed_peers'
                            if (agree,disagree,unknown)!=(t.get(p+'_'+method+'_agree',0),
                                t.get(p+'_'+method+'_disagree',0),t.get(unknown_key,0)):
                                raise ValueError('Directional risk known comparison mismatch')
                            if method=='bounds':
                                col={'iex_minute':'minute','iex_native':'native','iex_cohort':'cohort'}.get(p)
                                if col:
                                    marginal=measured['iex']['groups'][label]['thresholds'][key]
                                    for state in STATES:
                                        if sum(cells[risk_cell(v,state)] for v in STATES)!=marginal.get(col+'_'+state,0):
                                            raise ValueError('Directional risk proxy mismatch')
                    if 'sole_peer_headroom' in row:
                        subset=row['sole_peer_headroom'][key]
                        n=entry_validate(report,'iex')['groups'][label]['sole_missing_input_slots'].get('peer_coverage',0)
                        cells=validate_risk(subset,n,slots,size)
                        full=risk['iex_native_bounds']['cells']
                        if any(cells[c]>full[c] for c in CELLS):
                            raise ValueError('Sole peer cells exceed original population')
                        gate=count(subset['native_coverage_gate_pass'],n)
                        passed=sum(count(subset['native_gate_pass_ref_'+s],cells[risk_cell(s,'pass')]) for s in STATES)
                        if not max(0,gate+sum(cells[risk_cell(s,'pass')] for s in STATES)-n)<=passed<=gate:
                            raise ValueError('Sole peer gate intersection impossible')
        results['matched']=dict(status='ok',**d,directional_risk_available=version==1)
        if version is None:
            results['matched']['archived_directional_bounds']=archived_bounds(d,measured['iex'])
    else:results['matched']=dict(status='unavailable',reason=cross.get('reason','not_captured'))
    receipt=report['feeds'].get('sip',{}).get('quality',{}).get('prior_sip_cohort_receipt',{})
    if receipt.get('status')=='ok':
        d=receipt['data'];selected=rank(frozen);slots=len(selected)*78
        roster_hash=hashlib.sha256(json.dumps(sorted(selected),separators=(',',':')).encode()).hexdigest()
        if (d['version']!=1 or d['feed']!='sip' or d['session']!=report['session'] or d['symbols']!=len(selected)
            or d['roster_digest']!=roster_hash or d['slots']!=slots or not HEX.fullmatch(d['history_digest'])
            or [x['open'] for x in d['by_day']]!=frozen['prior']):
            raise ValueError('SIP receipt roster or prior dates mismatch')
        by=d['by_day'];support=d['slot_support']
        if len(by)!=14 or any(x['expected']!=slots or not HEX.fullmatch(x['digest']) for x in by):
            raise ValueError('SIP prior-day denominator mismatch')
        positive_total=validate_prior_support(by,support,slots)
        results['receipt']=dict(status='ok',data=d,positive=positive_total,expected=14*slots)
    else:results['receipt']=dict(status='unavailable',reason=receipt.get('reason','not_captured'))
    results['volume_path_probe']=audit_volume_probe(report,frozen)
    return dict(session=report['session'],status=report['status'],through=report['through'],captured_at=report['captured_at'],**results)


def repeated(first,second,frozen):
    a=capture_audit(first,frozen);b=capture_audit(second,frozen)
    if timestamp(a['captured_at'])>=timestamp(b['captured_at']):
        raise ValueError('Two chronological receipt captures required')
    if a['receipt']['status']!='ok' or b['receipt']['status']!='ok':
        return dict(status='unavailable',reason='Two verified same-roster prior SIP receipts required')
    x,y=a['receipt']['data'],b['receipt']['data']
    match=compare_receipts(x,y)
    # Fingerprints commit to values, including missingness. The same
    # digest cannot legitimately report a different positive count.
    for p,q in zip(x['by_day'],y['by_day']):
        if p['digest']==q['digest'] and p['positive']!=q['positive']:
            raise ValueError('Matched SIP day digest has different positive coverage')
    if match['status']=='matched' and x['slot_support']!=y['slot_support']:
        raise ValueError('Matched SIP history has different slot support')
    return match


def audit_rollover(prior,prior_frozen,prior_published,current,current_frozen,current_published):
    """Audit a collector's later aggregate digest verification against both frozen rosters.

    Publication times must come from trusted artifact metadata; raw SIP volume
    histories are not in the public receipt, so this verifies the collector's
    reported match and its identity, never independently recomputes the digest.
    """
    from datetime import timedelta
    from bot2_data_cohort import validate
    validate(prior_frozen);validate(current_frozen)
    old_w=prior_frozen['window'];new_w=current_frozen['window']
    opened=timestamp(new_w['open']);close=timestamp(new_w['close'])
    old_pub=timestamp(prior_published);new_pub=timestamp(current_published)
    captured=timestamp(current['captured_at'])
    if (old_w['date']>=new_w['date'] or not old_pub<opened<=captured<=new_pub
        or current['session']!=new_w['date'] or current['snapshot_id']!=snapshot_id(current_frozen)
        or current['mode']!='PAPER_DRY_RUN' or type(current['orders_submitted']) is not int
        or current['orders_submitted']!=0 or current['raw_retention']!='temporary_runner_only'
        or current['quality_cohort']['symbols']!=rank(current_frozen)
        or current['status'] not in ('partial','closed')):
        raise ValueError('Invalid chronological frozen rollover evidence')
    cutoff=timestamp(current['through'])
    if not opened<=cutoff<min(close,captured):raise ValueError('Current cutoff outside session')
    is_closed=current['status']=='closed'
    if is_closed and (cutoff!=close-timedelta(minutes=1) or captured<close+timedelta(minutes=20)):
        raise ValueError('Incomplete closed rollover receipt')
    old_all=set(prior_frozen['volumes']);new_all=set(current_frozen['volumes'])
    groups={};quality=current['feeds'].get('sip',{}).get('quality',{})
    records=quality.get('sip_prior_verification',{})
    for label,old,new in (('universe',old_all,new_all),('quality_cohort',set(rank(prior_frozen)),set(rank(current_frozen)))):
        metadata=audit_commitment(prior,prior_frozen,prior_published,label)
        row=dict(old_symbols=len(old),current_symbols=len(new),overlap_symbols=len(old&new),
                 new_unverified_symbols=sorted(new-old),removed_symbols=sorted(old-new),
                 prior_commitment=metadata,matched_overlap_symbols=0,reported_digest_status='unavailable')
        groups[label]=row
        if not is_closed:
            row['reason']='later capture is partial';continue
        row['next_commitment']=audit_commitment(current,current_frozen,current_published,label)
        record=records.get(label,{})
        if record.get('status')!='ok':
            row['reason']=record.get('reason',records.get('reason','verification not captured'));continue
        inner=record['data'];status=inner['status']
        if status not in ('matched','mismatch','unavailable','published_metadata_valid'):
            raise ValueError('Unknown reported verification status')
        if status not in ('matched','mismatch'):
            row['reason']=inner.get('reason','metadata only; no verified digest');continue
        if metadata['status']!='published_metadata_valid' or len(old_all-new_all)>26:
            raise ValueError('Digest claim without published, bounded prior roster')
        commitment=prior['feeds']['sip']['quality']['sip_prior_commitments'][label]['data']
        if commitment['opens']!=current_frozen['prior']:
            raise ValueError('Digest claim uses different prior dates')
        expected=dict(population=label,old_roster_symbols=len(old),current_roster_symbols=len(new),
             overlap_symbols=len(old&new),new_unverified_symbols=len(new-old),old_removed_symbols=len(old-new),
             old_snapshot_id=snapshot_id(prior_frozen),symbols=len(old),prior_sessions=14,
             source_session=old_w['date'],matched_overlap_symbols=len(old&new) if status=='matched' else 0)
        if (any(inner.get(k)!=v for k,v in expected.items()) or
            timestamp(inner['evidence_created'])!=old_pub):
            raise ValueError('Reported verification roster, dates or publication mismatch')
        next_meta=row['next_commitment']
        # A shortened day rolls no new full history. For an unchanged roster,
        # both commitments use exactly the same history and must match iff
        # the reported old digest matched. Changed rosters are incomparable.
        if old==new and next_meta['status']=='published_metadata_valid' and not next_meta['regular_session_added']:
            if (next_meta['digest']==metadata['digest'])!=(status=='matched'):
                raise ValueError('Shortened-session same-roster digest conflict')
        detail=inner.get('day_comparison')
        if 'by_day' in commitment:
            if not isinstance(detail,dict) or detail.get('status')!=status or detail.get('days')!=14:
                raise ValueError('Missing commitment day comparison')
            days=detail.get('changed_days')
            if not isinstance(days,list) or bool(days)!=(status=='mismatch'):
                raise ValueError('Inconsistent changed-day comparison')
            prior_days={d['open']:d for d in commitment['by_day']}
            opens=[]
            for d in days:
                day=d.get('open');value=d.get('reread_positive')
                if (day not in prior_days or d.get('committed_positive')!=prior_days[day]['positive']
                    or type(value) is not int or not 0<=value<=len(old)*78):
                    raise ValueError('Invalid changed-day coverage')
                opens.append(day)
            if opens!=sorted(set(opens)):raise ValueError('Duplicate or unordered changed days')
            row['day_comparison']=detail
        else:
            if detail is not None and detail.get('status')!='unavailable':
                raise ValueError('Day comparison claimed without prior fingerprints')
            row['day_comparison']={'status':'unavailable','reason':'legacy commitment has no per-day fingerprints'}
        row.update(reported_digest_status=status,matched_overlap_symbols=expected['matched_overlap_symbols'])
    return dict(prior_session=old_w['date'],current_session=new_w['date'],current_status=current['status'],
                current_regular_session=close-opened==timedelta(minutes=390),groups=groups,
                caveat='Published receipt and frozen-roster audit only; digest comparison was performed in collector memory. New symbols are unverified, unavailable/mismatch are not matches; no live SIP or profitability inference.')


def _risk_fingerprint(matched):
    # Same-window aggregates must agree; a later reread is not another day.
    return (matched['entry_boundaries'],{label:{k:v for k,v in row.items()
            if k not in ('directional_risk','sole_peer_headroom')}
            for label,row in matched['groups'].items()})


def summarize_closed_risk(audits,expected):
    """One distinct regular session per day; no inference from a pooled market.

    Accept already-validated capture_audit outputs. Compare old/new same-day
    receipts on the known common aggregates, prefer exact cells if consistent.
    Conflicting rereads are unavailable until resolved, not averaged away.
    """
    from datetime import date
    if not expected or expected!=sorted(set(expected)):
        raise ValueError('Explicit chronological unique dates required')
    for d in expected:date.fromisoformat(d)
    candidates={};partial=set();unavailable=set();conflicts=set()
    for a in audits:
        day=a['session']
        if day not in expected:raise ValueError('Unexpected session')
        if a['status']=='partial':partial.add(day);continue
        if a['status']!='closed':raise ValueError('Closed or partial required')
        if a['matched']['status']!='ok':unavailable.add(day);continue
        new=a['matched'];old=candidates.get(day)
        if old is not None:
            if _risk_fingerprint(old)!=_risk_fingerprint(new):
                conflicts.add(day);continue
            both=old.get('directional_risk_available') and new.get('directional_risk_available')
            if both and any(old['groups'][g].get(k)!=new['groups'][g].get(k)
                            for g in old['groups'] for k in ('directional_risk','sole_peer_headroom')):
                conflicts.add(day);continue
            if old.get('directional_risk_available'):continue
        candidates[day]=new
    exact={d:v for d,v in candidates.items() if d not in conflicts and v.get('directional_risk_available')}
    bounded={d:v['archived_directional_bounds'] for d,v in candidates.items()
             if d not in conflicts and not v.get('directional_risk_available') and 'archived_directional_bounds' in v}
    missing=sorted(set(expected)-set(exact))
    rows={}
    for day,match in sorted(exact.items()):
        tests={}
        for label,group in match['groups'].items():
            for threshold,proxies in group['directional_risk'].items():
                for proxy,row in proxies.items():
                    c=row['cells']
                    confirmed=c['ref_pass_proxy_pass'];false=c['ref_fail_proxy_pass']
                    unresolved=c['ref_unknown_proxy_pass'];rejected=c['ref_pass_proxy_fail']
                    unknown=c['ref_pass_proxy_unknown']
                    all_pass=confirmed+false+unresolved;known_pass=confirmed+false
                    ref_pass=confirmed+rejected+unknown
                    tests['/'.join((label,threshold,proxy))]=dict(
                        confirmed_pass=confirmed,false_pass=false,unresolved_pass=unresolved,
                        false_fail=rejected,proxy_undetermined_on_reference_pass=unknown,
                        candidate_passes=all_pass,reference_identified_candidate_passes=known_pass,
                        false_pass_rate_given_identified_reference=false/known_pass if known_pass else None,
                        unresolved_fraction_of_candidate_passes=unresolved/all_pass if all_pass else None,
                        false_fail_fraction_of_identified_reference_passes=rejected/ref_pass if ref_pass else None,
                        boundaries=row['boundaries'])
        rows[day]=dict(entry_boundaries=match['entry_boundaries'],tests=tests,
            sole_peer_headroom={g:v.get('sole_peer_headroom') for g,v in match['groups'].items()})
    families={}
    if rows:
        keys=set.union(*(set(v['tests']) for v in rows.values()))
        for key in sorted(keys):
            ds={d:v['tests'][key] for d,v in rows.items() if key in v['tests']}
            rates=[v['false_pass_rate_given_identified_reference'] for v in ds.values()
                   if v['false_pass_rate_given_identified_reference'] is not None]
            families[key]=dict(measured_days=len(ds),missing_days=sorted(set(expected)-set(ds)),
                days_with_confirmed_pass=sum(v['confirmed_pass']>0 for v in ds.values()),
                days_with_false_pass=sum(v['false_pass']>0 for v in ds.values()),
                days_with_unresolved_pass=sum(v['unresolved_pass']>0 for v in ds.values()),
                days_with_false_fail=sum(v['false_fail']>0 for v in ds.values()),
                days_with_no_candidate_pass=sum(v['candidate_passes']==0 for v in ds.values()),
                days_with_identified_candidate_pass=len(rates),
                worst_daily_false_pass_rate=max(rates) if rates else None)
    return dict(expected=expected,exact_sessions=sorted(exact),legacy_bounded_sessions=sorted(bounded),
                missing_exact_sessions=missing,conflicting_sessions=sorted(conflicts),
                partial_only=sorted(partial-set(candidates)-conflicts),
                unavailable_sessions=sorted(unavailable-set(candidates)),
                independent_session_replication_available=len(exact)>=2,
                days=rows,legacy_bounds_by_day=bounded,families=families,
                caveat='Descriptive session counts only. One day is one session, not thousands of independent trials. Legacy bounds and missing days are not measured passes; no threshold selection or deployment.')


def review_closed_risk(reports_and_snapshots,expected,*,shortened=False):
    from datetime import timedelta
    audits=[]
    for report,frozen in reports_and_snapshots:
        opened=timestamp(frozen['window']['open']);closed=timestamp(frozen['window']['close'])
        duration=closed-opened
        if (not shortened and duration!=timedelta(minutes=390)) or (shortened and not timedelta(0)<duration<timedelta(minutes=390)):
            raise ValueError('Regular and shortened sessions must be evaluated separately')
        if report['status']=='closed' and timestamp(report['through'])!=closed-timedelta(minutes=1):
            raise ValueError('Not a completed session')
        audits.append(capture_audit(report,frozen))
    return dict(summarize_closed_risk(audits,expected),shortened_sessions=shortened)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('frozen',type=Path);p.add_argument('reports',nargs='+',type=Path)
    p.add_argument('--prior-frozen',type=Path);p.add_argument('--prior-report',type=Path)
    p.add_argument('--prior-published');p.add_argument('--current-published')
    a=p.parse_args();frozen=json.loads(a.frozen.read_text());rows=[json.loads(x.read_text()) for x in a.reports]
    args=(a.prior_frozen,a.prior_report,a.prior_published,a.current_published)
    if any(args):
        if not all(args) or len(rows)!=1:p.error('Rollover needs both frozen rosters, one report per session, and both artifact publication times')
        result=audit_rollover(json.loads(a.prior_report.read_text()),json.loads(a.prior_frozen.read_text()),
             a.prior_published,rows[0],frozen,a.current_published)
    else:
        out=[capture_audit(r,frozen) for r in rows]
        result=dict(captures=out,repeat=[repeated(x,y,frozen) for x,y in zip(rows,rows[1:])])
    print(json.dumps(result,allow_nan=False,indent=2))
