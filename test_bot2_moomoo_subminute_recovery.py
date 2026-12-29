import unittest
from datetime import timedelta
from bot2_moomoo_subminute_recovery import compare
from test_bot2_moomoo_rest_benchmark_pilot import row,payload,OPEN,CLOSE,M

class SecondRecoveryTests(unittest.TestCase):
    def fixture(self,seconds=1,missing=None,duplicate=None,revise=None,mode='close',late=False):
        e=OPEN+30*M;dt=timedelta(seconds=seconds);b=e-M
        labels=[b+(i+(mode=='close'))*dt for i in range(60//seconds)]
        a=[row('DIA',t,volume=1) for i,t in enumerate(labels) if i!=missing]
        if duplicate is not None:a.append(row('DIA',labels[duplicate],volume=1))
        a.append(row('DIA',e+dt,volume=2))
        z=[row('DIA',t,volume=2 if i==revise else 1) for i,t in enumerate(labels)]
        z.append(row('DIA',e+M,volume=2))
        first=(payload(a),e+dt,e+dt+timedelta(seconds=1))
        later=(payload(z),first[2]+M,first[2]+M+timedelta(seconds=1))
        d=e if late else first[2]
        return compare(first,later,symbol='DIA',opening=OPEN,closing=CLOSE,minute_end=e,decision=d,
            seconds=seconds,native_later=(10,11,9,10.5,len(labels)))
    def test_one_second_exact_closed_minute(self):
        r=self.fixture();v=r['cases']['close_exclude_newest'];self.assertTrue(v['same_source_stable'])
        self.assertTrue(v['first_matches_native']);self.assertEqual(v['first_known_valid'],60)
        self.assertEqual(r['receipt_lag_seconds'],2);self.assertFalse(r['admitted_for_execution'])
    def test_five_second_complete(self):
        r=self.fixture(seconds=5);v=r['cases']['close_exclude_newest'];self.assertEqual(v['first_known_valid'],12)
        self.assertTrue(v['same_source_stable']);self.assertEqual(r['receipt_lag_seconds'],6)
    def test_gap_duplicate_fail_closed(self):
        for kw in ({'missing':3},{'duplicate':4}):
            r=self.fixture(**kw);v=r['cases']['close_exclude_newest'];self.assertEqual(v['first_known_valid'],59)
            self.assertFalse(v['first_complete'])
    def test_revision_and_late(self):
        r=self.fixture(revise=4);self.assertTrue(r['cases']['close_exclude_newest']['revised'])
        r=self.fixture(late=True);self.assertEqual(r['cases']['close_exclude_newest']['first_known_valid'],0)
    def test_open_convention_separate(self):
        r=self.fixture(mode='open');self.assertTrue(r['cases']['open_exclude_newest']['same_source_stable'])
        self.assertFalse(r['cases']['close_exclude_newest']['first_complete'])
    def test_invalid_reference(self):
        e=OPEN+30*M;p=payload([])
        with self.assertRaises(ValueError):compare((p,e,e),(p,e+M,e+M),symbol='DIA',opening=OPEN,closing=CLOSE,
            minute_end=e,decision=e,seconds=1,native_later=(10,11,9,10,0))
if __name__=='__main__':unittest.main()
