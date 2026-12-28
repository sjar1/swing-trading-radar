"""Offline review of two aggregate receipts; no provider access or trade logic.

Counts alone do not identify shared minute membership, price agreement, venue
coverage, as-of data availability or independence. Report sharp set-theoretic
bounds on potential complementary coverage, never claims of recovered bars.
"""
import json
from datetime import datetime,timedelta
from bot2_moomoo_readonly import BENCHMARKS


def _integer(n):
    return type(n) is int and n >= 0


def complement_bounds(n, baseline, alternate):
    if not all(_integer(x) for x in (n,baseline,alternate)) or not 0 <= min(baseline,alternate) <= max(baseline,alternate) <= n:
        raise ValueError('invalid coverage counts')
    return {'new_min': max(0,alternate-baseline), 'new_max': min(alternate,n-baseline),
            'union_min': max(baseline,alternate), 'union_max': min(n,baseline+alternate),
            'overlap_min': max(0,baseline+alternate-n), 'overlap_max': min(baseline,alternate)}


def _count_receipt(row,n,cutoff,symbol):
    if (row.get('symbol')!=symbol or row.get('status')!='diagnostic_only' or row.get('admitted_for_execution') is not False
        or row.get('timestamp_convention')!='unverified' or datetime.fromisoformat(row['matched_through'])!=cutoff):
        raise ValueError('ineligible Moomoo receipt')
    result={}
    for label in ('open_label','close_label'):
        x=row[label];counts=x['counts']
        if (x.get('expected')!=n or not _integer(x.get('valid')) or not isinstance(counts,dict) or
            not all(_integer(v) for v in counts.values()) or sum(counts.values())!=n or counts.get('valid',0)!=x['valid']):
            raise ValueError('inconsistent coverage partition')
        result[label]=x['valid']
    return result


def review(pilot, ref):
    if (pilot.get('schema')!='bot2_moomoo_quote_pilot_v1' or pilot.get('status')!='completed_diagnostic_only' or
            pilot.get('orders_submitted')!=0 or ref.get('orders_submitted')!=0 or pilot.get('admitted_for_execution') is not False or
            pilot.get('session')!=ref.get('session') or pilot['reference']['time_basis']!='later_capture_retrospective_not_asof'):
        raise ValueError('wrong receipt or session')
    if set(pilot.get('attempted',[]))!=set(('permissions','history_quota','subscription_quota','benchmarks',*BENCHMARKS)) or len(pilot['attempted'])!=8 or pilot.get('successful')!=pilot['attempted']:
        raise ValueError('wrong completed request ledger')
    if ref.get('status') not in ('partial','closed') or ref.get('mode')!='PAPER_DRY_RUN':
        raise ValueError('ineligible reference source')
    n=pilot['reference']['expected_minutes']; cutoff=datetime.fromisoformat(pilot['reference']['cutoff_exclusive'])
    if not _integer(n) or n==0 or cutoff!=datetime.fromisoformat(ref['through'])+timedelta(minutes=1):
        raise ValueError('reference cutoff misalignment')
    if datetime.fromisoformat(pilot['started_at'])<=datetime.fromisoformat(ref['captured_at']):
        raise ValueError('expected later retrospective receipt')
    result={'session':pilot['session'],'expected_each':n,'independent_bbo':pilot['benchmarks']['independently_timed_bbo'],
            'retrospective_not_asof':True,'executable':False,'symbols':{},'totals':{}}
    if result['independent_bbo']!=0 or set(pilot['minute'])!=set(BENCHMARKS):
        raise ValueError('unexpected benchmark scope')
    for s in BENCHMARKS:
        i=ref['feeds']['iex']['quality']['proxy_minutes'][s];p=ref['feeds']['sip']['quality']['proxy_minutes'][s]
        if any(not _integer(v) or v>n for v in (i,p)):
            raise ValueError('invalid reference data')
        m=_count_receipt(pilot['minute'][s]['retrospective_reference_window'],n,cutoff,s)
        result['symbols'][s]={'iex':i,'sip':p,'moomoo':m,'potential_vs_iex':{k:complement_bounds(n,i,v) for k,v in m.items()}}
    vals=result['symbols'].values()
    result['totals']={'expected':n*len(BENCHMARKS),'iex':sum(x['iex'] for x in vals),'sip':sum(x['sip'] for x in vals)}
    for h in ('open_label','close_label'):
        result['totals'][h]={'moomoo':sum(x['moomoo'][h] for x in vals),**{k:sum(x['potential_vs_iex'][h][k] for x in vals) for k in ('new_min','new_max','union_min','union_max')}}
    return result


if __name__=='__main__':
    import sys,zipfile
    def read(path):
        with zipfile.ZipFile(path) as z:
            if z.namelist()!=['summary.json']:raise ValueError('unexpected ZIP contents')
            return json.loads(z.read('summary.json'))
    print(json.dumps(review(read(sys.argv[1]),read(sys.argv[2])),indent=2,allow_nan=False))
