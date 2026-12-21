"""Offline missing outcome audit. Never infer an execution from a prior quote."""
from collections import Counter
import json
import sys
import bot2_spread_study as study


def audit(days,labels=study.f.ALTERNATIVES):
    results={}
    for name,subset in [('prior',lambda d:d<=study.CUT),
                        ('later',lambda d:'2026-09-17'<=d<='2026-12-16'),
                        ('recent',lambda d:d>'2026-12-16')]:
        statuses=Counter()
        symbols=Counter()
        missing=Counter()
        details=Counter()
        sessions=0
        for stamp,day in days.items():
            if not subset(stamp):
                continue
            sessions+=1
            unknown=[]
            ledger=study.f.portfolio(day,labels,unresolved=unknown)
            if ledger['counts'].get('unknown',0)!=len(unknown):
                raise ValueError('Missing outcome count mismatch')
            statuses['completed']+=len(ledger['closed'])
            statuses['no_fill']+=ledger['counts'].get('no_fill',0)
            for c in unknown:
                reason=c['outcome']
                statuses[reason]+=1
                symbols[c['symbol']]+=1
                missing[c.get('quote_status','unrecorded')]+=1
                if reason=='missing_update':
                    side='above' if c['ask']>c['entry'] else 'at_or_below'
                    spread='wide' if round(c['ask']-c['bid'],6)>.01 else 'one_cent_or_less'
                    details[side+'_'+spread]+=1
        results[name]=dict(sessions=sessions,counts=statuses,symbols=symbols,
                           quote_status=missing,prior_ask=details)
    return results


if __name__=='__main__':
    print(json.dumps(audit(study.read_days(sys.argv[1:]))))
