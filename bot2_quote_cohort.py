"""Offline comparison. Freeze data availability from earlier decisions only."""
import json
import sys
from collections import Counter
import bot2_spread_study as s


def freeze(days):
    seen={}
    for date,day in days.items():
        if date>s.CUT:
            continue
        for row in day['rows']+day['trials']:
            if row['signal']!='qualified' or row.get('trial') not in (None,*s.f.PATTERNS):
                continue
            key=(date,row['symbol'],row['decision'])
            ok=row.get('quote_status')=='ok'
            if seen.setdefault(key,ok)!=ok:
                raise ValueError('Conflicting quote flags')
    n=Counter(k[1] for k in seen)
    good=Counter(k[1] for k,v in seen.items() if v)
    return sorted(sym for sym in n if n[sym]>=5 and 5*good[sym]>=4*n[sym])


def compare(days,cohort):
    result={}
    for name,screen in [('control',lambda c:True),('reliable',lambda c:c['symbol'] in cohort)]:
        rows,counts=s.replay(days,screen)
        if name=='control':
            inverse=[(d,k,-v,-q) for d,k,v,q in rows]
        result[name]=dict(completed=len(rows),unknown=counts['unknown'],no_fill=counts['no_fill'],
                          **s.metrics(rows),incremental=s.metrics(rows+inverse))
    return result


def study(days):
    if sum(k<=s.CUT for k in days)!=170 or s.CUT not in days:
        raise ValueError('Incomplete selection period')
    cohort=freeze(days)
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(later)!=62:
        raise ValueError('Incomplete evaluation')
    return dict(symbols=cohort,later=compare(later,cohort),
                recent=compare({d:v for d,v in days.items() if d>'2026-12-16'},cohort))


if __name__=='__main__':
    print(json.dumps(study(s.read_days(sys.argv[1:]))))
