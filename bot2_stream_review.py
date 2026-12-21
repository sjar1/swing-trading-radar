"""Offline diagnostic only. Stream sampling and later snapshot ages are separate."""
import sys,json
from pathlib import Path
from datetime import datetime
from collections import Counter
from bot2_live import PROXIES


def report(reports):
    stocks=set()
    sampled=set()
    streams={}
    snapshots={}
    totals=Counter()
    missing=0
    session=None
    for r in reports:
        if r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0:
            raise ValueError('Dry run required')
        if session is None:
            session=r['session']
        if r['session']!=session:
            raise ValueError('Different session')
        stream=r.get('iex_stream',{})
        if stream.get('status')=='subscribed':
            t=datetime.fromisoformat(stream['start'])
            if streams.setdefault(t,stream)!=stream:
                raise ValueError('Conflicting stream')
        q=r.get('source_quality',{}).get('iex_quotes',{})
        if q.get('status')=='ok':
            v=q['data']
            if not 0<=v['within_5s']<=v['within_60s']<=v['valid']<=v['requested']:
                raise ValueError('Invalid snapshot')
            if snapshots.setdefault(datetime.fromisoformat(v['as_of']),v)!=v:
                raise ValueError('Conflicting snapshot')
    for stream in streams.values():
        names=set(stream['symbols'])
        absent=set(stream['missing_quotes'])
        if not absent<=names or len(names)!=stream['requested'] or len(names-absent)!=stream['quotes']:
            raise ValueError('Stream counts disagree')
        sampled.update(names-set(PROXIES))
        stocks.update(names-absent-set(PROXIES))
        detail=stream.get('two_second')
        if detail is None:
            missing+=1
            continue
        row=detail['stocks']
        keys=['first_valid','recovered','invalid_only','absent']
        n=detail['complete_windows']
        if (type(n)!=int or not 0<=n<=15 or row['expected']!=n*len(names-set(PROXIES))
            or any(type(row[k])!=int or row[k]<0 for k in keys)
            or sum(row[k] for k in keys)!=row['expected']):
            raise ValueError('Window counts disagree')
        totals.update(row)
    return dict(session=session,streams=len(streams),unique_stocks=len(sampled),
                stocks_with_quote=len(stocks),streams_without_window_data=missing,
                two_second=dict(totals) if totals['expected'] else None,
                snapshots=[(v['requested'],v['within_5s'],v['within_60s']) for _,v in sorted(snapshots.items())])


if __name__=='__main__':
    print(json.dumps(report(json.loads(Path(p).read_text()) for p in sys.argv[1:])))
