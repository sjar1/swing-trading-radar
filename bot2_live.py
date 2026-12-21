"""Short diagnostic sample, no order path and no raw quotes in published reports."""
import json
import os
import time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

PROXIES=('SPY','IWM','QQQ','DIA')


def select(watch,slot=0):
    ranked=sorted(set(watch)-set(PROXIES),key=lambda s:(-watch[s],s))
    offset=(slot*6)%max(len(ranked),1)
    return list(PROXIES)+(ranked[offset:]+ranked[:offset])[:6]


def summarize(names, quotes, trades):
    return dict(requested=len(names),quotes=len(quotes),trades=len(trades),
                quote_only=len(quotes-trades),missing_quotes=sorted(set(names)-quotes),
                benchmark_quotes=sorted(quotes.intersection(PROXIES)))


class QuoteWindows:
    """Aggregate fixed two-second receipt windows after subscription confirmation."""
    def __init__(self,names):
        self.names=set(names)
        self.start=None
        self.first={}
        self.good=set()

    def accept(self,m,elapsed,received):
        if self.start is None or m.get('T')!='q' or m.get('S') not in self.names:
            return
        bucket=int((elapsed-self.start)//2)
        if bucket<0 or bucket>=15:
            return
        key=(bucket,m['S'])
        try:
            age=(received-datetime.fromisoformat(m['t'])).total_seconds()
            valid=(0<=age<=2 and 0<m['bp']<m['ap'] and min(m['bs'],m['as'])>0)
        except (TypeError,KeyError,ValueError):
            valid=False
        self.first.setdefault(key,valid)
        if valid:
            self.good.add(key)

    def finish(self,elapsed):
        n=0 if self.start is None else min(15,max(0,int((elapsed-self.start)//2)))
        def group(names):
            first={k:v for k,v in self.first.items() if k[0]<n and k[1] in names}
            good=sum(k in self.good for k in first)
            return dict(expected=len(names)*n,absent=len(names)*n-len(first),
                        invalid_only=len(first)-good,first_valid=sum(first.values()),
                        recovered=good-sum(first.values()))
        return dict(complete_windows=n,stocks=group(self.names-set(PROXIES)),
                    benchmarks=group(self.names.intersection(PROXIES)))


def sample(names):
    from websockets.sync.client import connect
    with connect('wss://stream.data.alpaca.markets/v2/iex',open_timeout=8,close_timeout=3) as ws:
        def expect(msg):
            reply=json.loads(ws.recv(timeout=6))[0]
            if reply.get('T')!='success' or reply.get('msg')!=msg:
                raise ValueError('Stream unavailable')
        expect('connected')
        ws.send(json.dumps(dict(action='auth',key=os.environ['ALPACA_INTRADAY_API_KEY'],
                                secret=os.environ['ALPACA_INTRADAY_API_SECRET'])))
        expect('authenticated')
        ws.send(json.dumps(dict(action='subscribe',quotes=names,trades=names)))
        quotes,trades=set(),set()
        subscribed=False
        windows=QuoteWindows(names)
        end=time.monotonic()+30
        while time.monotonic()<end:
            try:
                messages=json.loads(ws.recv(timeout=max(.01,end-time.monotonic())))
            except TimeoutError:
                break
            received=datetime.now(ZoneInfo('UTC'))
            elapsed=time.monotonic()
            if elapsed>=end:
                break
            for m in messages:
                if m['T']=='error':
                    return dict(status='stream_error',code=m.get('code'))
                if m['T']=='subscription':
                    subscribed=set(m['quotes'])==set(names)==set(m['trades'])
                    if subscribed and windows.start is None:
                        windows.start=elapsed
                windows.accept(m,elapsed,received)
                if m.get('S') not in names:
                    continue
                if m['T']=='q' and 0<m['bp']<m['ap']:
                    quotes.add(m['S'])
                if m['T']=='t' and m['p']>0:
                    trades.add(m['S'])
        return dict(status='subscribed' if subscribed else 'unconfirmed',
                    duration_seconds=30,two_second=windows.finish(min(end,time.monotonic())),**summarize(names,quotes,trades))


def main():
    path,=Path('reports').glob('*.json')
    r=json.loads(path.read_text())
    w=json.loads(Path('snapshot/session.json').read_text())['window']
    now=datetime.now(ZoneInfo('America/New_York'))
    if (os.environ.get('INTRADAY_PAPER_ORDERS')!='0' or r['mode']!='PAPER_DRY_RUN'
            or r['orders_submitted'] or r['feed']!='iex'):
        raise ValueError('Read-only IEX only')
    if not datetime.fromisoformat(w['open'])<=now<datetime.fromisoformat(w['close']):
        return
    names=select(r['watch'],(now.hour*60+now.minute-570)//30)
    for attempt in range(2):
        try:
            result=sample(names)
            break
        except (TimeoutError,OSError,EOFError) as exc:
            result=dict(status='unavailable',reason=type(exc).__name__)
            if attempt==0:
                time.sleep(2)
        except Exception as exc:
            result=dict(status='unavailable',reason=type(exc).__name__)
            break
    result.update(attempts=attempt+1,symbols=names)
    result['start']=now.isoformat()
    r['iex_stream']=result
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(r,sort_keys=True,allow_nan=False))
    tmp.replace(path)
    print('IEX diagnostic',result['status'],'symbols with quotes',result.get('quotes','unverified'),
          'symbols with trades',result.get('trades','unverified'))


if __name__=='__main__':
    main()
