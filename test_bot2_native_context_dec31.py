"""Synthetic transport and clock regression; never contacts provider."""
from datetime import datetime,timedelta
from pathlib import Path
import json,unittest,zipfile
from unittest.mock import patch
from bot2_native_context_dec31 import (collect,Transport,frozen,START,DECISIONS,MAX_GETS,
    PUB,PRIOR,DAY,quote_rows,minute_rows)
from bot2_ranked_data_challenger import freeze
from bot2_moomoo_readonly import BENCHMARKS
from test_bot2_ranked_data_challenger import N

M=timedelta(minutes=1);S=timedelta(seconds=1)

def sample():
    o=datetime.fromisoformat(DAY+'T09:30:00-05:00')
    return dict(feed='iex',provider='alpaca',frozen_at=(o-4*60*M).isoformat(),
        prior=[x+'T09:30:00-05:00' for x in PRIOR],
        window=dict(date=DAY,open=o.isoformat(),close=(o+390*M).isoformat(),
            entry_start=(o+15*M).isoformat(),entry_end=(o+345*M).isoformat()),
        volumes={s:[[100]*78 for _ in range(14)] for s in N})

class Fake:
    def __init__(self,s):
        self.t=START-2*M;self.calls=[];self.s=s
    def now(self):
        self.t+=.002*S;return self.t
    def sleep(self,sec):self.t+=sec*S
    def get(self,name,endpoint,p):
        self.calls.append((name,endpoint,p));self.t+=.1*S
        names=p['symbols'].split(',')
        if endpoint.endswith('latest'):
            base=10+int((self.t-START)//M)/100
            return {'quotes':{s:dict(t=(self.t-.1*S).isoformat(),bp=base,ap=base+.001,bs=100,**{'as':100}) for s in names}}
        a,b=map(datetime.fromisoformat,(p['start'],p['end']))
        step=5*M if p['timeframe']=='5Min' else M
        labels=[];t=a
        while t<=b:labels.append(t);t+=step
        def row(s,t):
            # Native SPY outperformed by all stocks; SIP agrees in direction.
            price=10+(t-datetime.fromisoformat(self.s['window']['open']))/M*(.001 if s in BENCHMARKS else .002)
            return dict(t=t.isoformat(),o=price,h=price,l=price,c=price,v=100)
        return dict(bars={s:[row(s,t) for t in labels] for s in names},next_page_token=None)

class PilotTests(unittest.TestCase):
    def test_full_synthetic_flow_and_cap(self):
        s=sample();f=Fake(s)
        r=collect(s,f.get,now=f.now,sleep=f.sleep,wave=lambda items,fn:[fn(i) for i in items])
        self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['request_count'],MAX_GETS)
        self.assertEqual(len(r['entries']),2)
        for e in r['entries']:
            n=e['native'];self.assertEqual(n['observed_direction'],500)
            self.assertEqual(n['selected_count'],50)
            self.assertEqual(n['groups']['rolling50']['joint_input_count'],50)
            self.assertEqual(n['reference_agreement'],{'agree':500})
            self.assertFalse(n['execution_admitted'])
        self.assertEqual(len({x[0] for x in f.calls}),MAX_GETS)
        self.assertFalse(r['admitted_for_execution'])
        # Do not return symbol-specific raw observations in the aggregate.
        self.assertNotIn(N[0],json.dumps(r))
    def test_missed_window_no_calls(self):
        s=sample();f=Fake(s);f.t=START
        r=collect(s,f.get,now=f.now,sleep=f.sleep)
        self.assertEqual(r['status'],'missed_launch_window');self.assertEqual(r['request_count'],0)
    def test_transport_scope_denies_foreign_and_orders(self):
        t=Transport(sample(),'fake','fake',verified=True)
        for endpoint,params in [('/v2/orders',dict(symbols=N[0],feed='iex')),('/v2/stocks/quotes/latest',dict(symbols='ZZZZ',feed='iex')),('/v2/stocks/quotes/latest',dict(symbols=N[0],feed='sip'))]:
            with self.assertRaises(ValueError):t.read('x',endpoint,params)
        self.assertEqual(len(t.used),0)
    def test_minute_and_quote_fail_closed(self):
        d=DECISIONS[0]
        self.assertEqual(quote_rows({'quotes':{N[0]:{'t':d.isoformat()}}},N[:1],d-S,d,d,d-M),[])
        with self.assertRaises(ValueError):
            minute_rows({'bars':{},'next_page_token':'bad'},N[:1],d-M,d-M,d,d,'iex')
    def test_transport_failure_no_retry(self):
        s=sample();f=Fake(s);calls=[]
        def fail(*args):calls.append(args);raise ValueError('test failure')
        r=collect(s,fail,now=f.now,sleep=f.sleep,wave=lambda items,fn:[fn(i) for i in items])
        self.assertEqual(r['status'],'stopped_or_unavailable')
        self.assertEqual(r['request_count'],1);self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
