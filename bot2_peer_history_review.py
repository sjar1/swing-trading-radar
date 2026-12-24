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
from bot2_sip_commitment import compare_receipts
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
        positives=[count(x['positive'],slots) for x in by]
        counts=[count(support[str(j)],slots) for j in (10,12,13,14)]
        if counts!=sorted(counts,reverse=True) or not max(0,sum(positives)-13*slots)<=counts[-1]<=min(positives):
            raise ValueError('SIP support inconsistent with missing rows')
        results['receipt']=dict(status='ok',data=d,positive=sum(positives),expected=14*slots)
    else:results['receipt']=dict(status='unavailable',reason=receipt.get('reason','not_captured'))
    return dict(session=report['session'],status=report['status'],through=report['through'],captured_at=report['captured_at'],**results)


def repeated(first,second,frozen):
    a=capture_audit(first,frozen);b=capture_audit(second,frozen)
    if timestamp(a['captured_at'])>=timestamp(b['captured_at']):
        raise ValueError('Two chronological receipt captures required')
    if a['receipt']['status']!='ok' or b['receipt']['status']!='ok':
        return dict(status='unavailable',reason='Two verified same-roster prior SIP receipts required')
    return compare_receipts(a['receipt']['data'],b['receipt']['data'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('frozen',type=Path);p.add_argument('reports',nargs='+',type=Path)
    a=p.parse_args();frozen=json.loads(a.frozen.read_text());rows=[json.loads(x.read_text()) for x in a.reports]
    out=[capture_audit(r,frozen) for r in rows]
    print(json.dumps(dict(captures=out,repeat=[repeated(x,y,frozen) for x,y in zip(rows,rows[1:])]),allow_nan=False,indent=2))
