from datetime import timedelta
import unittest
from test_bot2_native_context_rolling50 import snap,D,A,N,PUB,PRIOR
from bot2_native_context_receipts import proposal,normalize
from bot2_native_context_rolling50 import review
M=timedelta(minutes=1);S=timedelta(seconds=1)

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.s=snap();self.p=proposal(self.s,PUB,PRIOR,D)
    def receipt(self,i):
        b=self.p['batches'][i]
        return dict(endpoint=b['endpoint'],params=b['params'],requested_at=D-4*M,
                    received_at=D-3*M,payload={'bars':{
                        s:[dict(t=t,o=v,h=v,l=v,c=v,v=100) for t,v in (
                            (D-25*M,10),(D-10*M,10.2 if s in N else 10.1))]
                        for s in b['names']},'next_page_token':None})
    def norm(self,i,r):
        return normalize(self.s,PUB,PRIOR,D,i,r)
    def test_three_batches_bounded_and_integrated(self):
        self.assertEqual([len(b['names']) for b in self.p['batches']],[168]*3)
        self.assertEqual(self.p['max_requests'],3)
        self.assertEqual(self.p['network_calls'],0)
        rows=[r for i in range(3) for r in self.norm(i,self.receipt(i))]
        v=review(self.s,PUB,PRIOR,D,A,rows)
        self.assertEqual(v['observed_direction'],500)
        self.assertEqual(v['selected_count'],50)
        self.assertIsNone(v['groups']['rolling50']['joint_input_count'])
    def test_missing_batch_does_not_refill(self):
        rows=self.norm(0,self.receipt(0))+self.norm(1,self.receipt(1))
        v=review(self.s,PUB,PRIOR,D,A,rows)
        self.assertEqual(v['observed_direction'],336)
        self.assertEqual(v['groups']['rolling50']['peer_coverage'],0)
        self.assertEqual(v['selected_count'],0) # SPY not observed
    def test_reject_late_or_preclose(self):
        for k,t in [('received_at',D),('requested_at',D-5*M-S)]:
            r=self.receipt(0);r[k]=t
            with self.assertRaises(ValueError):self.norm(0,r)
    def test_reject_pagination_foreign_duplicate_and_wrong_feed(self):
        for mode in ('page','foreign','duplicate','feed'):
            r=self.receipt(0);s=N[0]
            if mode=='page':r['payload']['next_page_token']='opaque'
            elif mode=='foreign':r['payload']['bars']['ZZZZ']=[]
            elif mode=='duplicate':r['payload']['bars'][s].append(r['payload']['bars'][s][0])
            else:r['params']=dict(r['params'],feed='sip')
            with self.assertRaises(ValueError):self.norm(0,r)
if __name__=='__main__':unittest.main()
