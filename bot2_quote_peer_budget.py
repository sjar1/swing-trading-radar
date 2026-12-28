"""Offline feasibility of broad IEX quote-based context without extra requests.

A valid live quote is not a trade bar. Existing latest-quote snapshots were
received in separate batches, sometimes with a common-cutoff measurement.
Removing only the extra age penalty after each observed response receipt
cannot give more fresh stocks than the own-receipt counts. An earlier or
different request/response time could change own-receipt ages, so this is
not an upper bound on a future parallel collector or streaming capture.
Do not claim historical 15-minute pair coverage.
"""
import argparse
from datetime import timedelta
from math import ceil
import json
from pathlib import Path
from bot2_feed_overlap import audit,bounds,combine
from bot2_data_confidence import timestamp

AGE_KEYS={'age_le_2s','age_2_to_5s','age_5_to_60s','age_gt_60s','future','invalid','missing','request_error'}


def group(v,n):
    if v['requested']!=n or set(v['counts'])-AGE_KEYS or any(type(x) is not int or not 0<=x<=n for x in v['counts'].values()) or sum(v['counts'].values())!=n:
        raise ValueError('Invalid quote-age partition')
    d=v['counts'];a=d.get('age_le_2s',0);b=a+d.get('age_2_to_5s',0);c=b+d.get('age_5_to_60s',0)
    if (v['within_2s'],v['within_5s'],v['within_60s'])!=(a,b,c):raise ValueError('Invalid freshness counts')
    return dict(within_2s=a,within_5s=b,within_60s=c)


def review(report,frozen,published):
    base=audit(report,frozen,published)
    section=report.get('latest_iex_quotes',{})
    if section.get('status')!='ok':return dict(status='unavailable',session=base['session'],reason='Live snapshot unavailable')
    q=section['data'];n=len(frozen['volumes']);c=len(report['quality_cohort']['symbols']);begin,end=map(timestamp,(q['started'],q['completed']))
    if not timestamp(report['captured_at'])<=begin<=end<=timestamp(published):raise ValueError('Invalid snapshot chronology')
    batches=q['batches'];times=[timestamp(b['received_at']) for b in batches]
    if times!=sorted(times) or any(not begin<=t<=end for t in times) or any(type(b['requested']) is not int or not 1<=b['requested']<=100 for b in batches) or sum(b['requested'] for b in batches)!=n+4:
        raise ValueError('Invalid batch receipts')
    sizes={'universe':n,'quality_cohort':c,'benchmarks':4};own={g:group(q[g],nn) for g,nn in sizes.items()}
    if any(q['quality_cohort']['counts'].get(k,0)>q['universe']['counts'].get(k,0) for k in AGE_KEYS):
        raise ValueError('Cohort quote partition outside universe')
    common=None
    co=q.get('common_cutoff',{})
    if co.get('status')=='ok':
        if timestamp(co['through'])!=end or set(co['groups'])!=set(sizes):raise ValueError('Common cutoff mismatch')
        common={g:group(co['groups'][g],nn) for g,nn in sizes.items()}
        if any(co['groups']['quality_cohort']['counts'].get(k,0)>co['groups']['universe']['counts'].get(k,0) for k in AGE_KEYS):
            raise ValueError('Common cohort quote partition outside universe')
        for label in sizes:
            # Future-at-own-receipt quote may not become counted at common;
            # collector rejects future-at-receipt before common age accounting.
            if any(common[label][k]>own[label][k] for k in own[label]):raise ValueError('Unexpected common-cutoff gain')
    goal=max(5,ceil(.75*(n-1)))+1
    return dict(status='measured',session=base['session'],snapshot_id=base['snapshot_id'],received_through=end.isoformat(),
                start=begin.isoformat(),batch_count=len(batches),elapsed_seconds=(end-begin).total_seconds(),
                own_receipt=own,common_cutoff=common,required_distinct_for_all_peer_targets=goal,
                own_fresh_shortfall=max(0,goal-own['universe']['within_5s']),
                common_fresh_shortfall=max(0,goal-common['universe']['within_5s']) if common else None,
                common_age_penalty=own['universe']['within_5s']-common['universe']['within_5s'] if common else None,
                caveat='Necessary single-endpoint coverage only. Existing receipt counts are not a prospective 15-minute pair, or a limit on new observations. No quote substitutions, execution claims or gate changes.')


def compare(first,first_frozen,first_published,second,second_frozen,second_published):
    a=review(first,first_frozen,first_published);b=review(second,second_frozen,second_published)
    if a['status']!='measured' or b['status']!='measured':return {'status':'unavailable'}
    if (a['session']!=b['session'] or a['snapshot_id']!=b['snapshot_id'] or not timestamp(first_published)<timestamp(b['start'])):
        raise ValueError('Require nonoverlapping receipt windows and identical frozen roster')
    if a['common_cutoff'] is None or b['common_cutoff'] is None:return {'status':'unavailable','reason':'Common cutoff required'}
    n=len(first_frozen['volumes']);c=len(first['quality_cohort']['symbols']);v=a['common_cutoff'];w=b['common_cutoff']
    u=bounds(c,v['quality_cohort']['within_5s'],w['quality_cohort']['within_5s'])
    rest=bounds(n-c,v['universe']['within_5s']-v['quality_cohort']['within_5s'],w['universe']['within_5s']-w['quality_cohort']['within_5s'])
    overlap=combine([u,rest])['cells']['both_present'];seconds=(timestamp(b['received_through'])-timestamp(a['received_through'])).total_seconds()
    return dict(status='descriptive',session=a['session'],seconds_between_common_receipts=seconds,
                exact_15_minute_spacing=seconds==900,common_fresh_name_bounds=overlap,cohort_common_fresh_bounds=u['cells']['both_present'],
                both_endpoint_coverage_can_reach_full_peer_gate=overlap[1]>=a['required_distinct_for_all_peer_targets'],
                caveat='Bounds on shared fresh-name presence only. Not exact intersecting observations, directions, execution, or a validated 15-minute comparison.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(review(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
