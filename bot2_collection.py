"""Read-only runner. Use prepare before open and collect on the same session file."""
import argparse
import json
import os
from pathlib import Path
import bot2_expansion as x


def collect(snapshot, directory):
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Read-only mode required')
    frozen = json.loads(snapshot.read_text())
    if os.getenv('BOT2_PREVIOUS_REPORT'):
        from bot2_timing import previous
        frozen['timing_history'] = previous(
            json.loads(Path(os.environ['BOT2_PREVIOUS_REPORT']).read_text()),frozen)
    result = x.scan(frozen,x.datetime.now(x.e.NY))
    from bot2_audit import audit
    result["audit"] = audit(result)
    result['prior'] = frozen['prior']
    result['frozen_at'] = frozen['frozen_at']
    directory.mkdir(exist_ok=True,parents=True)
    label = result['session']+'-'+result['feed']+'-'+result['status']
    path = directory/(label+'.json')
    payload = json.dumps(result,sort_keys=True,allow_nan=False)
    if result['status']=='closed':
        with path.open('x') as f:
            f.write(payload)
    else:
        tmp = path.with_suffix('.tmp')
        tmp.write_text(payload)
        tmp.replace(path)
    return str(path)


def compare(reports):
    sessions = {}
    feed = None
    keys = None
    for r in reports:
        if r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0:
            raise ValueError('Unexpected execution mode')
        if r['status']!='closed':
            continue
        if feed is not None and r['feed']!=feed:
            raise ValueError('Separate feeds required')
        feed = r['feed']
        names = set(r['variants'])
        if len(names)!=24 or 'reference' not in names or (keys and names!=keys):
            raise ValueError('Inconsistent variants')
        keys = names
        if sessions.setdefault(r['session'],r)!=r:
            raise ValueError('Conflicting closed reports')
    if not sessions:
        raise ValueError('No closed reports')
    rows = {}
    for name in sorted(keys):
        trades = []
        unknown = 0
        for day,r in sorted(sessions.items()):
            v = r['variants'][name]
            unknown += v['counts'].get('unknown',0)
            trades.extend((day,c['symbol'],round(c['net']*100),c['qty']) for c in v['closed'])
        rows[name] = dict(x.summary(trades),completed=len(trades),unknown=unknown)
    for row in rows.values():
        row['incremental_cents'] = {k:v-rows['reference']['cost_grid_cents'][k]
                                    for k,v in row['cost_grid_cents'].items()}
    return dict(feed=feed,sessions=sorted(sessions),variants=rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['collect','compare'])
    parser.add_argument('files',type=Path,nargs='+')
    args = parser.parse_args()
    if args.action=='collect':
        if len(args.files)!=2:
            parser.error('collect SNAPSHOT OUTPUT_DIRECTORY')
        print(collect(*args.files))
    else:
        print(json.dumps(compare(json.loads(p.read_text()) for p in args.files),indent=2))
