"""Inspect overlapping expanded Bot 2 dry runs without adding cumulative totals."""
import json,sys
from datetime import datetime
from pathlib import Path
import bot2_audit
import bot2_close_review as close


def check(report):
    core=bot2_audit.audit(report)
    summary=close.review(report)
    bridge=report.get('bridge',{})
    through=datetime.fromisoformat(report['through'])
    frozen=datetime.fromisoformat(report['frozen_at']).astimezone(through.tzinfo)
    if frozen.date()!=through.date() or frozen>=through.replace(hour=9,minute=30,second=0,microsecond=0):
        raise ValueError('Universe timing')
    if bridge.get('through'):
        match=datetime.fromisoformat(bridge['through'])
        if match>through or match.date()!=through.date():
            raise ValueError('Invalid matched cutoff')
    gaps=[]
    if not summary['paired_close']:
        gaps.append('incomplete matched close')
    if not bridge.get('sector_labels'):
        gaps.append('sector labels unavailable')
    if report.get('iex_stream',{}).get('status')!='subscribed':
        gaps.append('stream not verified')
    books={}
    for feed in ('iex','sip'):
        for group in ('original','quality'):
            key=feed+'/'+group
            row=bridge.get('feeds',{}).get(feed,{}).get(group,{})
            models=row.get('models',{})
            if 'native' not in models:
                gaps.append(key+' missing')
                continue
            signals=models['native']['signals']
            stages=row['stages']
            stats={}
            for name in ('adx','compression','sector'):
                if name not in models:
                    gaps.append(key+' missing '+name)
                    continue
                available=signals-stages.get('missing_'+name,0)
                passed=models[name]['signals']
                if not 0<=passed<=available<=signals:
                    raise ValueError('Invalid technical coverage')
                stats[name]=dict(available=available,passed=passed)
            base=summary['portfolios'][key+'/native']
            if base['unknown']:
                gaps.append(key+' unresolved')
            if 'first_valid_update' in models:
                alt=summary['portfolios'][key+'/first_valid_update']
                if models['first_valid_update']['signals']!=signals:
                    raise ValueError('Quote comparison changed entry selection')
                stats['quote_change']=dict(completed=alt['completed']-base['completed'],
                    unknown=alt['unknown']-base['unknown'],stress=alt['stress']-base['stress'])
            else:
                gaps.append(key+' lacks quote comparison')
            if key+'/five_minute_exit' not in summary['exit_checks']:
                gaps.append(key+' lacks paired exits')
            books[key]=dict(signals=signals,completed=base['completed'],unknown=base['unknown'],
                            reasons=base['unpriced'],checks=stats)
    return dict(through=report['through'],matched=summary['matched_through'],
                cost_checks=core['cost_checks'],portfolios=len(summary['portfolios']),
                gaps=gaps,books=books,paired_close=summary['paired_close'])


def collect(reports):
    seen={}
    sessions={}
    for r in reports:
        checked=check(r)
        key=r['session']
        fingerprint=(r['frozen_at'],r['watch'],r.get('bridge',{}).get('watch'))
        if key in seen:
            old=seen[key]
            if old[:2]!=fingerprint[:2] or (old[2]!=None and fingerprint[2]!=None and old[2]!=fingerprint[2]):
                raise ValueError('Watchlist changed within session')
        if key not in seen or fingerprint[2]!=None:
            seen[key]=fingerprint
        t=datetime.fromisoformat(r['through'])
        records=sessions.setdefault(key,{})
        if t in records and records[t]!=checked:
            raise ValueError('Conflicting snapshots')
        records[t]=checked
    return {k:dict(snapshots=len(v),latest=v[max(v)]) for k,v in sessions.items()}


if __name__=='__main__':
    print(json.dumps(collect(json.loads(Path(p).read_text()) for p in sys.argv[1:]),indent=2))
