import unittest,json
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bot2_joint_context_transport import JointMoomoo,JointAlpaca,PilotError
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O
from datetime import timedelta
D=O+timedelta(minutes=30)
class Response:
    def __init__(self,data,status=200):self.status=status;self.data=data
    def read(self,n):return json.dumps(self.data).encode()
class Fake:
    result={};status=200;calls=[]
    def __init__(self,host,**kw):self.host=host
    def request(self,m,url,**kw):self.calls.append((self.host,m,url))
    def getresponse(self):return Response(self.result,self.status)
    def close(self):pass
class Transport(unittest.TestCase):
    def setUp(self):Fake.calls=[];Fake.result={};Fake.status=200;self.s=snapshot()
    def alp(self):return JointAlpaca('fake','fake',self.s,PUB,PRIOR,D,provider_data_only_verified=True)
    def mm(self):return JointMoomoo('fake',Ed25519PrivateKey.generate(),self.s,PUB,PRIOR,D,provider_quote_only_verified=True)
    def test_no_network_on_construction(self):
        with patch('bot2_joint_context_transport.http.client.HTTPSConnection',side_effect=AssertionError):
            self.alp();self.mm()
    def test_scope_and_request_allowlists(self):
        with self.assertRaises(PilotError):JointAlpaca('fake','fake',self.s,PUB,PRIOR,D)
        a=self.alp();m=self.mm()
        self.assertEqual(len(a._requests),24);self.assertEqual(len(m._requests),8)
        self.assertEqual(sum(x.method=='POST' for x in m._requests.values()),4)
        with self.assertRaises(PilotError):a.read('/v2/orders')
        with self.assertRaises(PilotError):m.read('subscribe')
    def test_exact_feed_and_duplicate(self):
        a=self.alp()
        with patch('bot2_joint_context_transport.http.client.HTTPSConnection',Fake):
            a.read('iex_0_0');a.read('sip_0_0')
            with self.assertRaises(PilotError):a.read('iex_0_0')
        self.assertEqual(len(Fake.calls),2)
        self.assertTrue(all(v[0]=='data.alpaca.markets' and v[1]=='GET' for v in Fake.calls))
        self.assertIn('feed=iex',Fake.calls[0][2]);self.assertIn('feed=sip',Fake.calls[1][2])
    def test_page_token_from_response_only(self):
        a=self.alp()
        with patch('bot2_joint_context_transport.http.client.HTTPSConnection',Fake):
            with self.assertRaises(PilotError):a.read('dia_trade_0_1')
            Fake.result={'next_page_token':'abc&feed=iex'}
            a.read('dia_trade_0_0');Fake.result={'next_page_token':None}
            a.read('dia_trade_0_1')
        self.assertIn('page_token=abc%26feed%3Diex',Fake.calls[-1][2])
        self.assertEqual(Fake.calls[-1][2].count('feed='),1)
        self.assertIn('/v2/stocks/DIA/trades?',Fake.calls[-1][2])
    def test_throttle_fail_closed(self):
        a=self.alp();Fake.status=429
        with patch('bot2_joint_context_transport.http.client.HTTPSConnection',Fake):
            with self.assertRaises(PilotError):a.read('iex_0_0')
            Fake.status=200
            with self.assertRaises(PilotError):a.read('iex_0_1')
        self.assertEqual(len(Fake.calls),1)
    def test_bad_token_stops(self):
        a=self.alp();Fake.result={'next_page_token':'a'*1025}
        with patch('bot2_joint_context_transport.http.client.HTTPSConnection',Fake):
            with self.assertRaises(PilotError):a.read('dia_trade_0_0')
            with self.assertRaises(PilotError):a.read('iex_0_0')
    def test_parallel_cap(self):
        a=self.alp()
        # Reserve 3 concurrent requests without allowing any socket or completion.
        for i in range(3):a._begin(f'iex_0_{i}')
        with self.assertRaises(PilotError):a._begin('iex_0_3')
if __name__=='__main__':unittest.main()
