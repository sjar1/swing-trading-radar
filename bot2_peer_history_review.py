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
from bot2_peer_breadth import THRESHOLDS

HEX=re.compile(r'[0-9a-f]{64}')


def count(n,maximum):
    if type(n) is not int or not 0<=n<=maximum:raise ValueError('Invalid count')
    return n


def total(row,keys,n):
    if sum(count(row.get(k,0),n) for k in keys)!=n:raise ValueError('Invalid count partition')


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
        for label,size in groups.items():
            row=d['groups'][label];k=d['entry_boundaries']*size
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
        results['matched']=dict(status='ok',**d)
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
