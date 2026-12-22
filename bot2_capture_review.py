"""Audit aggregate same-window reread evidence, not trading decisions."""
from datetime import datetime
from collections import Counter
import argparse
import json
from pathlib import Path

FEEDS=('iex','sip')
GROUPS={'quality_cohort':26,'benchmarks':4}
COUNTS={'identical_valid','both_absent','recovered','lost','revised_valid','invalid_either'}


def review(report):
    if report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0:
        raise ValueError('Expected zero-order dry run')
    if report['raw_retention']!='temporary_runner_only':
        raise ValueError('Unexpected raw retention')
    if report['status'] not in ('partial','closed') or not report.get('through'):
        raise ValueError('Expected matched capture')
    stamp=datetime.fromisoformat(report['through'])
    if stamp.utcoffset() is None or stamp.date().isoformat()!=report['session']:
        raise ValueError('Invalid matched cutoff')
    selected=report['quality_cohort']['symbols']
    if len(selected)!=26 or len(set(selected))!=26:
        raise ValueError('Expected frozen 26-stock cohort')
    out={}
    for feed in FEEDS:
        grp=report['feeds'].get(feed,{})
        if grp.get('status')!='ok':
            out[feed]={'status':'unavailable'}
            continue
        q=grp['quality']
        diag=q.get('same_window_repeat',{})
        if diag.get('status')!='ok':
            out[feed]={'status':'unavailable','reason':diag.get('reason','not_captured')}
            continue
        d=diag['data']
        if d['feed']!=feed or d['through']!=report['through'] or set(d['groups'])!=set(GROUPS):
            raise ValueError('Repeat window identity mismatch')
        cohort=q['quality_cohort']
        if cohort['expected_minutes']%26 or cohort['expected_five_minute_blocks']%26:
            raise ValueError('Invalid cohort denominators')
        expected={'minute':cohort['expected_minutes']//26,
                  'native':cohort['expected_five_minute_blocks']//26}
        groups={}
        for group,n in GROUPS.items():
            if set(d['groups'][group])!=set(expected):
                raise ValueError('Missing series')
            rows={}
            for series,bins in expected.items():
                row=d['groups'][group][series];counts=row['counts']
                if (set(counts)-COUNTS or any(type(v) is not int or v<0 for v in counts.values())
                        or row['expected']!=n*bins or sum(counts.values())!=row['expected']):
                    raise ValueError('Repeat denominator/count mismatch')
                # Both-absent is not a successful recovery, and a repeat
                # read with fewer valid rows must never be a quality pass.
                ct=Counter(counts)
                rows[series]=dict(expected=row['expected'],identical_valid=ct['identical_valid'],
                    both_absent=ct['both_absent'],recovered=ct['recovered'],lost=ct['lost'],
                    revised_valid=ct['revised_valid'],invalid_either=ct['invalid_either'],
                    unchanged=ct['identical_valid']+ct['both_absent'],
                    any_revision=bool(ct['recovered']+ct['lost']+ct['revised_valid']+ct['invalid_either']))
            groups[group]=rows
        out[feed]=dict(status='ok',groups=groups)
    return dict(session=report['session'],through=report['through'],status=report['status'],
                feeds=out,interpretation='Fixed cutoff; absent rows remain absent; do not infer tradability')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    print(json.dumps(review(json.loads(args.report.read_text())),indent=2))
