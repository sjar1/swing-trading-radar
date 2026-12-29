import unittest
import test_bot2_moomoo_recovery_pilot as fixture
from bot2_moomoo_cleanup_challenger import proposal,ack_census,reconcile,UNSUB,REMOVE,ZERO

def ack(k):
    return {'ret_code':0,'data':{'id':k,'code':0}}

class CleanupChallengerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RecoveryTests.setUpClass()
        cls.plan=fixture.RecoveryTests.proposal

    def test_exact_dimensions(self):
        p=proposal(self.plan)
        self.assertEqual(p['unsubscribe']['kline'],self.plan['kline'])
        self.assertEqual(p['unsubscribe']['order_book'],self.plan['order_book'])
        self.assertEqual(set(p['unsubscribe']),{'id','action','kline','order_book'})
        self.assertEqual(p['remove'],{'id':REMOVE,'action':'remove_session'})
        self.assertEqual(p['network_calls'],0)

    def test_unknown_then_valid_ack(self):
        a=ack_census([({'id':'private-do-not-retain','type':'other'},20),
            ({'ret_code':0,'id':UNSUB},20),({'type':'ORDER_BOOK'},20),
            (ack(UNSUB),20)],UNSUB)
        self.assertTrue(a['matching_ack'])
        self.assertEqual(a['shape_counts']['unrecognized_control_shape'],1)
        self.assertEqual(a['shape_counts']['matching_top_id_without_nested_ack'],1)
        self.assertNotIn('private-do-not-retain',str(a))

    def test_unknown_or_top_id_alone_is_not_ack(self):
        for f in ({'id':REMOVE,'ret_code':0},{'ret_code':0},{'type':'ORDER_BOOK'},ack(UNSUB)):
            a=ack_census([(f,20)],REMOVE)
            self.assertFalse(a['matching_ack'])

    def test_errors_stop_even_if_later_valid(self):
        for f in ({'ret_code':-3},{'ret_code':0,'data':{'id':UNSUB,'code':0},'skipped':[{}]},
                  {'ret_code':True},dict(ack(UNSUB),id='different')):
            a=ack_census([(f,20),(ack(UNSUB),20)],UNSUB)
            self.assertFalse(a['matching_ack']);self.assertEqual(a['frames'],1)

    def test_bounded_drain(self):
        a=ack_census([({'type':'ORDER_BOOK'},20)]*3+[(ack(UNSUB),20)],UNSUB,max_frames=3)
        self.assertEqual(a['status'],'cleanup_budget_exceeded')
        a=ack_census([({'type':'ORDER_BOOK'},20)]*3,UNSUB,max_bytes=40)
        self.assertFalse(a['matching_ack']);self.assertEqual(a['frames'],3)

    def test_two_independent_zeros_and_two_acks(self):
        def receipt(t,q=ZERO):return dict(observed_at=f'2026-12-29T16:49:{t:02}Z',quota=q)
        a=ack_census([(ack(UNSUB),20)],UNSUB)
        b=ack_census([(ack(REMOVE),20)],REMOVE)
        before,under,after=receipt(1),receipt(2),receipt(3)
        self.assertTrue(reconcile(before,a,under,b,after,closed=True,same_session_attested=True)['cleanup_confirmed'])
        for aa,bb,u,z,closed,same in [(a,b,receipt(2,dict(ZERO,used=34,remaining=266)),after,True,True),
            (a,b,under,receipt(3,dict(ZERO,used=34,remaining=266)),True,True),
            (a,{},under,after,True,True),(a,a,under,after,True,True),(a,b,under,after,False,True),(a,b,under,after,True,False)]:
            self.assertFalse(reconcile(before,aa,u,bb,z,closed=closed,same_session_attested=same)['cleanup_confirmed'])
        with self.assertRaises(ValueError):reconcile(before,a,under,b,under,closed=True,same_session_attested=True)

if __name__=='__main__':unittest.main()
