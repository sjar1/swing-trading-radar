import unittest
from datetime import datetime,timedelta,timezone
from bot2_moomoo_price_delta_review import review,M
T=datetime(2026,12,29,17,45,tzinfo=timezone.utc)
R=T+16*M;A=R+timedelta(seconds=2)
def bars(start,price=10):return {T-i*M+start:(price,price,price,price,100) for i in range(22,0,-1)}
def run(m=None,r=None):
    return review(T,{'DIA':(T,T+timedelta(seconds=2),bars(M,10) if m is None else m)},
        {'DIA':bars(timedelta(0),10) if r is None else r},R,R+timedelta(seconds=1),A)
class DeltaReview(unittest.TestCase):
    def test_modes_separate_exact_missing(self):
        x=run();a=x['modes']['close_label']['DIA']['history22'];b=x['modes']['open_label']['DIA']['history22']
        self.assertEqual((a['exact_original'],a['expected'],b['matched']),(22,22,21))
        self.assertEqual(x['modes']['close_label']['all']['history22']['expected'],660)
    def test_one_field_disagreement_only(self):
        m=bars(M);m[T]=(10,10.01,10,10,100)
        h=run(m)['modes']['close_label']['DIA']['target']
        self.assertEqual(h['single_field_difference']['high'],1)
        self.assertEqual(h['close_equal_high_low_differ'],1)
        self.assertEqual(h['exact_original'],0)
        self.assertEqual(h['all_fields_within']['0.01'],1)
        self.assertEqual(h['all_fields_within']['0.005'],0)
    def test_direction_disagree_and_no_value_leak(self):
        r=bars(timedelta(0));r[T-M]=(11,11,11,11,100)
        z=run(r=r)
        self.assertEqual(z['modes']['close_label']['DIA']['direction_15m']['disagree'],1)
        self.assertFalse(z['admitted_for_execution'])
    def test_missing_invalid(self):
        m=bars(M);m[T]=(10,9,11,10,100)
        self.assertEqual(run(m)['modes']['close_label']['DIA']['target']['missing_candidate'],1)
    def test_reject_immature_and_foreign(self):
        with self.assertRaises(ValueError):review(T,{}, {},T+15*M,R,A)
        with self.assertRaises(ValueError):review(T,{'OTHER':None},{},R,R,A)
        with self.assertRaises(ValueError):review(T,{'DIA':(T,T+timedelta(seconds=1),{T+M:(1,1,1,1,1)})},{},R,R,A)
if __name__=='__main__':unittest.main()
