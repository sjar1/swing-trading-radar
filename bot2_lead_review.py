"""Post-close paired review of the predeclared leader test. Net amounts in cents."""
import json
from pathlib import Path
import bot2_collection as collection
import bot2_expansion as x


def review(reports, experiment="lead_trial", group="confirmed"):
    reports = list(reports)
    common = collection.compare(reports)
    sessions = {r['session']:r for r in reports if r['status']=='closed'}
    missing = 0
    names = {'lead_trial':('confirmed','other'), 'persistence':('sustained','fresh','acceleration','both')}[experiment]
    if group not in names:
        raise ValueError('Unknown research arm')
    records = {key:[] for key in (*names,'spread')}
    unknown = dict.fromkeys(records,0)
    for day,r in sorted(sessions.items()):
        trial = r[experiment]
        missing += trial['missing']
        for key,trades in records.items():
            book = r['variants'][key] if key=='spread' else trial[key]
            unknown[key] += book['counts'].get('unknown',0)
            trades.extend((day,c['symbol'],round(c['net']*100),c['qty']) for c in book['closed'])
    results = {k:dict(x.summary(v),completed=len(v),unknown=unknown[k]) for k,v in records.items()}
    diff = records[group]+[(d,s,-n,-q) for d,s,n,q in records['spread']]
    return dict(experiment=experiment,group=group,feed=common['feed'], sessions=common['sessions'],missing=missing,
                groups=results,incremental={k:v for k,v in x.summary(diff).items() if k!='break_even_extra_cents'},mode='research_only')


if __name__=='__main__':
    import sys
    print(json.dumps(review(json.loads(Path(p).read_text()) for p in sys.argv[1:]),indent=2))
