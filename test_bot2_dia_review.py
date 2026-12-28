import copy
import unittest
import test_bot2_feed_overlap
from bot2_dia_review import review
from test_bot2_expansion import T,M


class DiaReview(unittest.TestCase):
    def fixture(self):
        f,r,pub=test_bot2_feed_overlap.FeedOverlap().fixture()
        d=dict(version=1,feed='iex',status='diagnostic',through=r['through'],request_cap=20,requests=4,wall_start_budget_seconds=65,
               eligible_decisions=1,sampled_decisions=1,quote_endpoints=2,
               alternate_bars=dict(status='ok',expected=25,counts=dict(identical_valid=5,still_missing_or_invalid=20),consistent_recovery=0),
               trade_census=dict(status='ok',pages=1,expected=25,trades=5,trade_conditions={'price_updating':5},
                                 missing_bar_minutes={'no_reported_trade':20},valid_bar_minutes={'known_price_updating_trade':5}),
               quote_endpoint_status={'fresh':2},quote_comparison={'iex_pair_present':{},'iex_pair_missing':{
                   'sampled':1,'quote_pair_fresh':1,'sip_sign_agree':1,'dia_only_context_headroom':1}})
        r['dia_recovery_paths']={'status':'ok','data':d};return f,r,pub

    def test_valid_and_old_unavailable(self):
        f,r,p=self.fixture();z=review(r,f,p);self.assertEqual(z['original_missing'],20);self.assertEqual(z['status'],'validated')
        del r['dia_recovery_paths'];self.assertEqual(review(r,f,p)['status'],'unavailable')

    def test_faults_rejected(self):
        f,r,p=self.fixture()
        for name in ('bar','trade','quote','cap','window'):
            s=copy.deepcopy(r);d=s['dia_recovery_paths']['data']
            if name=='bar':d['alternate_bars']['counts']['identical_valid']=6
            elif name=='trade':d['trade_census']['missing_bar_minutes']['no_reported_trade']=19
            elif name=='quote':d['quote_comparison']['iex_pair_missing']['sip_sign_agree']=0
            elif name=='cap':d['requests']=21
            else:d['through']=(T+29*M).isoformat()
            with self.subTest(name=name),self.assertRaises(ValueError):review(s,f,p)
