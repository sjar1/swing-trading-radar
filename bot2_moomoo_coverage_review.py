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




def review_cohort(pilot, ref, previous, frozen_raw):
    """Compare one exact frozen cohort receipt with the earlier feed receipt and
    first Moomoo benchmark pilot. Counts are retrospective; no minute membership,
    prices, direction, actual live recovery, BBO or independent-session claim.
    """
    from bot2_moomoo_cohort_pilot import frozen_rosters, digest_names
    from bot2_data_confidence import snapshot_id
    if (pilot.get('schema')!='bot2_moomoo_cohort_pilot_v1' or
            pilot.get('status')!='completed_diagnostic_only' or
            pilot.get('mode')!='READ_ONLY_DATA_DIAGNOSTIC' or
            pilot.get('orders_submitted')!=0 or pilot.get('admitted_for_execution') is not False or
            pilot.get('attempted')!=35 or pilot.get('successful')!=35 or pilot.get('max_requests')!=35 or
            pilot.get('retrospective_reference_not_asof') is not True):
        raise ValueError('incomplete or ineligible cohort pilot')
    first=review(previous,ref)
    if pilot.get('session')!=ref.get('session') or datetime.fromisoformat(pilot['started_at'])<=datetime.fromisoformat(previous['finished_at']):
        raise ValueError('wrong session or receipt order')
    cutoff=datetime.fromisoformat(pilot['reference_cutoff_exclusive'])
    if cutoff!=datetime.fromisoformat(ref['through'])+timedelta(minutes=1):
        raise ValueError('reference cutoff misalignment')
    roster,cohort=frozen_rosters(frozen_raw)
    names=ref['quality_cohort']['symbols']
    if (pilot.get('frozen_artifact')!='18044576332' or
        pilot.get('roster_sha256')!=digest_names(roster) or
        ref.get('snapshot_id')!=snapshot_id(json.loads(frozen_raw)) or
        tuple(names)!=cohort or digest_names(cohort)!=pilot.get('cohort_sha256') or
        ref['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']['roster_digest']!=pilot['cohort_sha256']):
        raise ValueError('cohort fingerprint mismatch')
    n=first['expected_each'];N=26*n;blocks=26*(n//5)
    r=pilot['cohort']['reference_window']
    if r['symbols_expected']!=26 or r['symbols_attempted_or_returned']!=26:
        raise ValueError('incomplete cohort responses')
    out={'session':pilot['session'],'retrospective_not_asof':True,'independent_sessions':1,
         'executable':False,'cohort':{'expected_minutes':N,'expected_five_minute_blocks':blocks},
         'benchmarks':{},'snapshots':{},'universe_minute_coverage':'not_requested'}
    for feed in ('iex','sip'):
        q=ref['feeds'][feed]['quality']['quality_cohort']
        if (q['expected_minutes']!=N or q['expected_five_minute_blocks']!=blocks or
            not _integer(q['valid_minutes']) or not 0<=q['valid_minutes']<=N or
            not all(_integer(v) for v in q['blocks'].values()) or sum(q['blocks'].values())!=blocks):
            raise ValueError('invalid reference cohort')
        # Agreement is only the explicitly agreeing complete-minute/native subset;
        # native_only is not silently converted into complete minute blocks.
        out['cohort'][feed]={'valid_minutes':q['valid_minutes'],'native_or_agree_blocks':q['blocks'].get('native_only',0)+q['blocks'].get('agreement',0),
                             'native_minute_agreement_blocks':q['blocks'].get('agreement',0)}
    for label in ('open_label','close_label'):
        a=r['labels'][label];v=a['valid_minutes'];b=a['complete_five_minute_blocks']
        if (a['expected_minutes']!=N or a['missing_unrequested_minutes']!=0 or a['expected_five_minute_blocks']!=blocks
            or not all(_integer(x) for x in a['counts'].values()) or sum(a['counts'].values())!=N or
            not _integer(v) or a['counts'].get('valid',0)!=v or not _integer(b) or not 0<=b<=min(blocks,v//5)):
            raise ValueError('inconsistent cohort partition')
        out['cohort'][label]={'valid_minutes':v,'complete_five_minute_blocks':b,
                              'potential_vs_iex':complement_bounds(N,out['cohort']['iex']['valid_minutes'],v)}
    if set(pilot['benchmarks'])!=set(BENCHMARKS):raise ValueError('benchmark scope mismatch')
    for s in BENCHMARKS:
        v=_count_receipt(pilot['benchmarks'][s]['reference_window'],n,cutoff,s)
        b=first['symbols'][s]
        out['benchmarks'][s]={'iex':b['iex'],'sip':b['sip'],'previous_moomoo':b['moomoo'],'moomoo':v,
                              'same_count_by_label':{k:v[k]==b['moomoo'][k] for k in v},
                              'potential_vs_iex':{k:complement_bounds(n,b['iex'],v[k]) for k in v}}
    batches=pilot['snapshot_batches']
    if len(batches)!=2 or [x['expected'] for x in batches]!=[400,104]:
        raise ValueError('snapshot batch scope mismatch')
    for group,total in [('universe',500),('cohort',26),('benchmarks',4)]:
        a=pilot['snapshots'][group]
        if (a['expected']!=total or a['independently_timed_bbo']!=0 or
            not all(_integer(v) for v in a['counts'].values()) or sum(a['counts'].values())!=total or
            a['recent_snapshot']!=a['counts'].get('recent_snapshot_unverified_bbo_age',0)):
            raise ValueError('snapshot partition or BBO mismatch')
        out['snapshots'][group]=a
    return out


if __name__=='__main__':
    import sys,zipfile
    def read(path,member='summary.json'):
        with zipfile.ZipFile(path) as z:
            if z.namelist()!=[member]:raise ValueError('unexpected ZIP contents')
            return z.read(member)
    if len(sys.argv)==3:
        out=review(json.loads(read(sys.argv[1])),json.loads(read(sys.argv[2])))
    elif len(sys.argv)==5:
        out=review_cohort(*(json.loads(read(p)) for p in sys.argv[1:4]),read(sys.argv[4],'session.json'))
    else:raise SystemExit('usage: review.py PILOT REFERENCE [FIRST_PILOT FROZEN_ZIP]')
    print(json.dumps(out,indent=2,allow_nan=False))
