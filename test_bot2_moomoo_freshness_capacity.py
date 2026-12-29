import unittest
from datetime import timedelta
from bot2_moomoo_freshness_capacity import timing
from bot2_moomoo_rest_cohort_pilot import COHORT,SNAPSHOT,DAY,OPEN,CLOSE
from bot2_ranked_data_challenger import VERSION,digest
import test_bot2_moomoo_rest_cohort_pilot as f

def prior():
    rest=tuple('Z'+chr(65+i//26)+chr(65+i%26) for i in range(474))
    names=COHORT+rest
    return dict(version=VERSION,session=DAY.isoformat(),opening=OPEN.isoformat(),closing=CLOSE.isoformat(),
        selection_published=(OPEN-timedelta(minutes=5)).isoformat(),snapshot_id=SNAPSHOT,ranked=names,
        eligible=names[:465],ranked_sha256=digest(names),eligible_sha256=digest(names[:465]),original_cohort=COHORT)
class CapacityTests(unittest.TestCase):
    def test_replay_frozen(self):
        r,_=f.CohortPilotTests().simulate()
        x=timing(r,prior());self.assertEqual(x['target'],250);self.assertEqual(x['first_batch'],400)
        self.assertEqual(x['reserve_batch'],69);self.assertEqual(x['prior_250_contains_original26'],26)
        for a in x['rounds'].values():
            self.assertEqual(a['0']['total_completions'],0);self.assertEqual(a['60']['total_completions'],30)
        self.assertTrue(x['no_minute_freshness_inferred']);self.assertFalse(x['admitted_for_execution'])
    def test_mismatch(self):
        r,_=f.CohortPilotTests().simulate()
        p=prior();p['snapshot_id']='wrong'
        with self.assertRaises(ValueError):timing(r,p)
        p=prior();p['original_cohort']=tuple(reversed(COHORT))
        with self.assertRaises(ValueError):timing(r,p)
if __name__=='__main__':unittest.main()
