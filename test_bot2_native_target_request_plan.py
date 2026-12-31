import copy,unittest
from test_bot2_native_technical_challenger import D,SELECT,PUB,PRIOR,O,NAMES,fixture,snap,S,M
from bot2_native_target_request_plan import proposal,normalize_native_history,MAX_PER_DECISION

class NativeTargetPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=proposal(snap(),PUB,PRIOR,D,SELECT,fixture()[0])
    def receipt(self):
        b=self.p['detailed']['native_history']
        return dict(endpoint=b['endpoint'],params=b['params'],requested_at=SELECT+S,
                    received_at=SELECT+2*S,payload={'next_page_token':None,
                    'bars':{NAMES[0]:[dict(t=O,o=10,h=10,l=10,c=10,v=100)]}})
    def test_bounded_exact_requests(self):
        self.assertEqual(self.p['max_requests'],MAX_PER_DECISION)
        self.assertEqual(self.p['selected_count'],50)
        self.assertEqual(len(self.p['detailed']['minute_control_0']['names']),25)
        self.assertEqual(len(self.p['detailed']['minute_control_1']['names']),25)
        self.assertEqual(self.p['detailed']['spy_volatility']['names'],('SPY',))
        self.assertEqual(len(self.p['reference']),6)
        self.assertTrue(all(b['params']['feed']=='sip' for b in self.p['reference'].values()))
        self.assertEqual(self.p['network_calls'],0)
    def test_native_exact_receipt(self):
        out=normalize_native_history(self.p,self.receipt())
        self.assertEqual(len(out),1)
        self.assertEqual(out[0]['volume_unit'],'shares_per_5min')
    def test_no_pagination(self):
        r=self.receipt();r['payload']['next_page_token']='more'
        with self.assertRaises(ValueError):normalize_native_history(self.p,r)
    def test_no_late_or_foreign_request(self):
        r=self.receipt();r['received_at']=D
        with self.assertRaises(ValueError):normalize_native_history(self.p,r)
        r=self.receipt();r['params']=dict(r['params'],feed='sip')
        with self.assertRaises(ValueError):normalize_native_history(self.p,r)
    def test_no_duplicate_or_incomplete_bar(self):
        r=self.receipt();r['payload']['bars'][NAMES[0]][0]['t']=D-5*M
        with self.assertRaises(ValueError):normalize_native_history(self.p,r)
        r=self.receipt();r['payload']['bars'][NAMES[0]]*=2
        with self.assertRaises(ValueError):normalize_native_history(self.p,r)
    def test_plan_roster_tamper(self):
        p=copy.deepcopy(self.p);p['detailed']['native_history']['names']=NAMES[:-1]
        with self.assertRaises(ValueError):normalize_native_history(p,self.receipt())
    def test_shortfall_not_forced(self):
        c=fixture()[0];c=[b for b in c if b['symbol']=='SPY']
        p=proposal(snap(),PUB,PRIOR,D,SELECT,c)
        self.assertEqual(p['selected_count'],0);self.assertEqual(p['detailed'],{})
        self.assertEqual(p['max_requests'],9)

if __name__=='__main__':unittest.main()
