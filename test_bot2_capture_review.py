import unittest
from copy import deepcopy
from bot2_capture_review import review


def sample():
    through='2026-12-22T13:04:00-05:00'
    groups={g:{s:{'expected':n*b,'counts':{'identical_valid':n*b-1,'both_absent':1}}
               for s,b in (('minute',5),('native',1))} for g,n in (('quality_cohort',26),('benchmarks',4))}
    def feed(name):
        return dict(status='ok',quality=dict(quality_cohort=dict(expected_minutes=130,expected_five_minute_blocks=26),
            same_window_repeat=dict(status='ok',data=dict(feed=name,through=through,groups=deepcopy(groups)))))
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',
      status='partial',session='2026-12-22',through=through,quality_cohort={'symbols':[f'X{i}' for i in range(26)]},
      feeds={k:feed(k) for k in ('iex','sip')})


class CaptureReview(unittest.TestCase):
    def test_absent_not_valid(self):
        row=review(sample())['feeds']['iex']['groups']['quality_cohort']['minute']
        self.assertEqual(row['identical_valid'],129)
        self.assertEqual(row['unchanged'],130)
        self.assertEqual(row['both_absent'],1)
    def test_unavailable_separate(self):
        r=sample();r['feeds']['sip']['quality'].pop('same_window_repeat')
        self.assertEqual(review(r)['feeds']['sip']['status'],'unavailable')
    def test_wrong_denominator(self):
        r=sample();r['feeds']['iex']['quality']['same_window_repeat']['data']['groups']['benchmarks']['native']['expected']=5
        with self.assertRaises(ValueError):review(r)
    def test_wrong_cutoff(self):
        r=sample();r['feeds']['iex']['quality']['same_window_repeat']['data']['through']='2026-12-22T13:09:00-05:00'
        with self.assertRaises(ValueError):review(r)
    def test_changed_counts_not_pass(self):
        r=sample();x=r['feeds']['iex']['quality']['same_window_repeat']['data']['groups']['benchmarks']['native']
        x['counts']={'identical_valid':2,'recovered':1,'lost':1}
        self.assertTrue(review(r)['feeds']['iex']['groups']['benchmarks']['native']['any_revision'])
    def test_no_orders(self):
        r=sample();r['orders_submitted']=1
        with self.assertRaises(ValueError):review(r)
