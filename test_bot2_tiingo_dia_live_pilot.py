import json,unittest
from datetime import timedelta
from urllib.parse import urlsplit,parse_qs
import bot2_tiingo_dia_live_pilot as p
D=p.FIRST
S=p.S
M=p.M

class Resp:
    def __init__(self,data,status=200):self.status=status;self.data=data
    def read(self,n):return json.dumps(self.data).encode()
class Conn:
    def __init__(self,data,status=200):self.data=data;self.status=status;self.calls=[]
    def request(self,*args,**kw):self.calls.append((args,kw))
    def getresponse(self):return Resp(self.data,self.status)
    def close(self):pass

def tiingo(t,vol=0):return dict(date=t.isoformat(),open=100,high=101,low=99,close=100,volume=vol)
def alp(t):return dict(t=t.isoformat(),o=100,h=101,l=99,c=100,v=10)

class Tests(unittest.TestCase):
    def test_plan_fixed_and_disjoint(self):
        a=p.event_plan();self.assertEqual(len(a),14);self.assertEqual(len({x[0] for x in a}),14)
        self.assertEqual((a[0][0],a[-1][0]),(D,D+30*M+p.MATURE_DELAY))
    def test_paths(self):
        self.assertEqual(urlsplit(p.path('iex',D)).path,'/v2/stocks/bars')
        for src in ('iex','sip'):
            q=parse_qs(urlsplit(p.path(src,D)).query);self.assertEqual(q['symbols'],['DIA']);self.assertEqual(q['feed'],[src])
        q=parse_qs(urlsplit(p.path('tiingo',D)).query);self.assertEqual(q['forceFill'],['false']);self.assertIn('volume',q['columns'][0])
        with self.assertRaises(p.Stop):p.path('iex',D+M)
    def test_normalization(self):
        a=p.normalize('tiingo',[tiingo(D-16*M),tiingo(D-M),tiingo(D)],D,D+S)
        self.assertEqual(len(a),3);self.assertEqual(a[D]['v'],0)
        self.assertEqual(len(p.normalize('iex',{'bars':{'DIA':[alp(D-M)]}},D,D+S)),1)
    def test_reject_duplicate_future_wrong_scope(self):
        for data in ([tiingo(D),tiingo(D)],[tiingo(D+M)]):
            with self.assertRaises(p.Stop):p.normalize('tiingo',data,D,D+S)
        for data in ({'bars':{'SPY':[]}}, {'bars':{'DIA':[]},'next_page_token':'x'}, {'bars':{'DIA':[alp(D)]}}):
            with self.assertRaises(p.Stop):p.normalize('iex',data,D,D+S)
    def test_read_one_and_budget(self):
        c=Conn([tiingo(D-M)]);r=p.Reader('tok','key','sec',lambda:D+S,lambda *a,**k:c)
        self.assertEqual(r.read('tiingo',D,'live')['rows'][D-M]['v'],0)
        self.assertEqual(c.calls[0][0][0],'GET')
        self.assertNotIn('tok',c.calls[0][0][1])
        with self.assertRaises(p.Stop):r.read('tiingo',D,'live')
    def test_redirect_block_and_no_retry(self):
        c=Conn([],301);r=p.Reader('tok','key','sec',lambda:D+S,lambda *a,**k:c)
        with self.assertRaisesRegex(p.Stop,'http_301'):r.read('tiingo',D,'live')
        self.assertEqual(len(c.calls),1)
    def test_late_request_and_wrong_date(self):
        r=p.Reader('tok','key','sec',lambda:D+2*S,lambda *a,**k:None)
        with self.assertRaisesRegex(p.Stop,'missed_fixed_request_window'):r.read('tiingo',D,'live')
        a=p.run('tok','key','sec',clock=lambda:D-p.timedelta(days=1))
        self.assertEqual(a['request_count'],0)
    def test_revision_flags_no_raw(self):
        def receipt(rec,price=100,vol=0):
            return dict(source='tiingo',symbol='DIA',requested_at=rec-S,received_at=rec,
                rows={t:dict(o=price,h=price,l=price,c=price,v=vol) for t in (D-16*M,D-M)})
        a=p.revision(receipt(D+S),receipt(D+21*M,101),D,D+22*M,'open')
        self.assertFalse(a['prices_stable']);self.assertTrue(a['direction_stable'])
        self.assertEqual(a['first_endpoint_volume_states'],['explicit_zero','explicit_zero'])
    def test_end_to_end_simulated_exactly_28(self):
        import threading
        lock=threading.Lock();clock=[p.LAUNCH]
        def now():
            with lock:return clock[0]
        def sleep(s):
            with lock:clock[0]+=timedelta(seconds=s)
        def conn(host,**kwargs):
            class C:
                def request(self,method,path,headers):
                    self.q=parse_qs(urlsplit(path).query)
                def getresponse(self):
                    at=now()
                    if host==p.HOSTS['tiingo']:
                        d=max(d for d in p.DECISIONS if d<=at)
                        if any(at==x+p.MATURE_DELAY for x in p.DECISIONS):
                            d=next(x for x in p.DECISIONS if at==x+p.MATURE_DELAY)
                        data=[tiingo(t) for t in (d-16*M,d-15*M,d-M,d)]
                    else:
                        d=p.timestamp(self.q['end'][0])+M
                        data={'bars':{'DIA':[alp(d-16*M),alp(d-M)]}}
                    return Resp(data)
                def close(self):pass
            return C()
        a=p.run('tok','key','sec',now,sleep,conn)
        self.assertEqual(a['status'],'completed_diagnostic',a)
        self.assertEqual(a['completed_decisions'],7)
        self.assertEqual(a['request_count'],28)
        self.assertFalse(a['execution_admitted']);self.assertFalse(a['raw_data_retained'])
        self.assertNotIn('tok',json.dumps(a))

if __name__=='__main__':unittest.main()
