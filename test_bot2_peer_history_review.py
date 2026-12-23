import copy
import unittest
from test_bot2_peer_breadth import sample
from test_bot2_expansion import T,M
import bot2_peer_breadth as breadth
import bot2_data_confidence as confidence
import bot2_data_cohort as cohort
import bot2_sip_commitment as sip
import bot2_peer_history_review as review


def fixture():
    f,m,n=sample();through=T+24*M
    selected=cohort.rank(f)
    r=dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',
           session=f['window']['date'],status='partial',through=through.isoformat(),
           captured_at=(T+45*M).isoformat(),snapshot_id=confidence.snapshot_id(f),
           quality_cohort={'symbols':selected},feeds={})
    directions=breadth.directions(f,m,n,through)
    for feed in ('iex','sip'):
        q=dict(expected_minutes=500*25,quality_cohort={'expected_minutes':26*25},
               entry_window_audit={'status':'ok','data':confidence.entry_window_audit(f,m,n,feed,through)},
               peer_breadth={'status':'ok','data':breadth.aggregate(f,directions)})
        r['feeds'][feed]={'status':'ok','quality':q}
    r['peer_breadth_matched']={'status':'ok','data':breadth.matched(f,directions,directions)}
    h={s:[[100]*78 for _ in range(14)] for s in selected}
    r['feeds']['sip']['quality']['prior_sip_cohort_receipt']={'status':'ok','data':sip.prior_receipt(f,h,selected)}
    return f,r


class PeerHistoryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.f,cls.r=fixture()

    def test_good_and_two_distinct_receipts(self):
        result=review.capture_audit(self.r,self.f)
        self.assertEqual(result['receipt']['positive'],28392)
        second=copy.deepcopy(self.r);second['captured_at']=(T+46*M).isoformat()
        self.assertEqual(review.repeated(self.r,second,self.f)['status'],'matched')
        with self.assertRaises(ValueError):review.repeated(self.r,self.r,self.f)

    def test_missing_not_zero(self):
        a=copy.deepcopy(self.r);a['feeds']['sip']['quality'].pop('prior_sip_cohort_receipt')
        self.assertEqual(review.capture_audit(a,self.f)['receipt']['status'],'unavailable')
        second=copy.deepcopy(self.r);second['captured_at']=(T+46*M).isoformat()
        self.assertEqual(review.repeated(a,second,self.f)['status'],'unavailable')

    def test_gate_and_partition_fail_closed(self):
        a=copy.deepcopy(self.r);a['feeds']['iex']['quality']['peer_breadth']['data']['groups']['universe']['strict_peer_gate_pass']=1
        with self.assertRaises(ValueError):review.capture_audit(a,self.f)
        b=copy.deepcopy(self.r);b['peer_breadth_matched']['data']['groups']['universe']['native_direction_pairs']['agree']+=1
        with self.assertRaises(ValueError):review.capture_audit(b,self.f)

    def test_receipt_bound_and_identity(self):
        a=copy.deepcopy(self.r);a['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']['by_day'][0]['positive']=1
        with self.assertRaises(ValueError):review.capture_audit(a,self.f)
        b=copy.deepcopy(self.r);b['snapshot_id']='0'*64
        with self.assertRaises(ValueError):review.capture_audit(b,self.f)
