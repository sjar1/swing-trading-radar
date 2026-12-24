"""Offline repeatability audit of independent closed quality captures.

Compares aggregate observations only; repeated same-session captures are not
additional trading sessions, and matching unavailable inputs are not coverage.
Inputs must use the exact frozen roster and trusted artifact publication times.
"""
import argparse
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from bot2_data_confidence import timestamp
from bot2_peer_history_review import capture_audit
from bot2_sip_commitment import audit_commitment

BASE_FIELDS={'expected_minutes','valid_minutes','expected_five_minute_blocks','blocks',
             'quality_cohort','entry_window_audit','peer_breadth','same_window_repeat',
             'historical_quote_pairs'}
EXTRA_FIELDS={'iex':{'single_symbol_gap_retry'},'sip':{'prior_sip_cohort_receipt',
               'sip_prior_commitments','sip_prior_verification','prior_sip_retrospective'}}
TOP_FIELDS={'prior_iex','quality_cohort','sample','strategy_quote_plan',
            'peer_breadth_matched','strategy_quote_matched','strategy_quote_budget_shadow'}
UNAVAILABLE={'unavailable','error','missing','partial','waiting_for_matched_feed'}
_MISSING=object()


def _unavailable(v):
    if isinstance(v,dict):
        if isinstance(v.get('status'),str) and v['status'] in UNAVAILABLE:return True
        return any(_unavailable(x) for x in v.values())
    if isinstance(v,list):return any(_unavailable(x) for x in v)
    return False


def _sections(a,b,required=()):
    """Do not count missing on both sides or matching error records as evidence."""
    out={}
    for key in sorted(set(a)|set(b)|set(required)):
        x=a.get(key,_MISSING);y=b.get(key,_MISSING)
        if x is _MISSING or y is _MISSING:
            status='missing_both' if x is y else 'missing_one'
        elif x!=y:
            status='changed'
        elif _unavailable(x):
            status='unchanged_with_unavailable'
        else:
            status='matched'
        out[key]=status
    return out


def normalized_quality(report,feed):
    q=deepcopy(report['feeds'][feed]['quality'])
    if feed=='sip':
        # The only allowed normalization is commitment creation time. It is
        # separately verified against the actual capture before comparing.
        for item in q.get('sip_prior_commitments',{}).values():
            if isinstance(item,dict) and item.get('status')=='ok':
                item['data'].pop('created')
    return q


def compare(frozen,a,b,a_published,b_published):
    a_pub,b_pub=map(timestamp,(a_published,b_published))
    opened=timestamp(frozen['window']['open']);close=timestamp(frozen['window']['close'])
    a_time,b_time=map(lambda r:timestamp(r['captured_at']),(a,b))
    if not close+20*timedelta(minutes=1)<=a_time<=a_pub<b_time<=b_pub:
        raise ValueError('Need separately published chronological closed captures')
    for r in (a,b):
        if (r['status']!='closed' or type(r['orders_submitted']) is not int
                or r['orders_submitted']!=0 or timestamp(r['through'])!=close-timedelta(minutes=1)
                or timestamp(r['through'])<opened):
            raise ValueError('Need a closed zero-order aggregate at final minute')
        capture_audit(r,frozen)
    top=_sections({k:v for k,v in a.items() if k in TOP_FIELDS},
                  {k:v for k,v in b.items() if k in TOP_FIELDS},TOP_FIELDS)
    feed_sections={};commitments={}
    for feed in ('iex','sip'):
        if any(r.get('feeds',{}).get(feed,{}).get('status')!='ok' for r in (a,b)):
            feed_sections[feed]={'feed_status':'unavailable'};continue
        if feed=='sip':
            for label in ('universe','quality_cohort'):
                m,n=map(lambda t:audit_commitment(t[0],frozen,t[1],label),((a,a_pub),(b,b_pub)))
                if m['status']==n['status']=='published_metadata_valid':
                    commitments[label]={'status':'matched' if m['digest']==n['digest'] else 'mismatch',
                                        'symbols':m['symbols'],'history_values_independently_verified':False}
                else:commitments[label]={'status':'unavailable'}
        feed_sections[feed]=_sections(normalized_quality(a,feed),normalized_quality(b,feed),
                                      BASE_FIELDS|EXTRA_FIELDS[feed])
    sections={'top':top,**feed_sections}
    statuses=[s for group in sections.values() for s in group.values()]
    counts={s:statuses.count(s) for s in sorted(set(statuses))}
    # A mismatch against yesterday's historical commitment is still a failure
    # even if both today's independent captures report the same mismatch.
    rollover={}
    for r in (a,b):
        v=r.get('feeds',{}).get('sip',{}).get('quality',{}).get('sip_prior_verification',{})
        for label in ('universe','quality_cohort'):
            item=v.get(label,{})
            status=item.get('data',{}).get('status','unavailable') if item.get('status')=='ok' else 'unavailable'
            rollover.setdefault(label,[]).append(status)
    return dict(session=frozen['window']['date'],through=a['through'],first_capture=a['captured_at'],
                second_capture=b['captured_at'],first_published=a_pub.isoformat(),second_published=b_pub.isoformat(),
                sections=sections,counts=counts,commitments=commitments,prior_rollover_status=rollover,
                status='changed_or_missing' if any(s in ('changed','missing_one','missing_both','unavailable') for s in statuses)
                    else 'matching_aggregate_sections',
                independent_session_count=1,
                interpretation='Exact same-session aggregate equality only; unchanged unavailable records and repeated negative verification remain unavailable or negative. No raw equality, live execution or trade inference.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('frozen',type=Path);p.add_argument('first',type=Path);p.add_argument('second',type=Path)
    p.add_argument('--first-published',required=True);p.add_argument('--second-published',required=True)
    a=p.parse_args()
    print(json.dumps(compare(*(json.loads(f.read_text()) for f in (a.frozen,a.first,a.second)),
                             a.first_published,a.second_published),indent=2))
