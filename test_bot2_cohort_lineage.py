import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import T,M,frozen,SYM,DAY
from intraday_calendar import session_window
from bot2_cohort_lineage import audit_snapshot,rank_details,paired_history,lineage,REGULAR_BINS
from bot2_data_cohort import indices,rank


class CohortLineage(unittest.TestCase):
    def fixture(self):
        a=frozen();a['prior'].sort()
        a['window']=session_window(DAY,T)
        a['window'].update(close=(T+210*M).isoformat(),entry_end=(T+165*M).isoformat(),flatten_start=(T+180*M).isoformat())
        a['volumes']={s:[[100]*78 for _ in range(14)] for s in SYM[:30]}
        # First four alphabetical names have incomplete late-session bins.
        for s in sorted(a['volumes'])[:4]:
            for d in a['volumes'][s]:d[50]=None
        b=copy.deepcopy(a);later=T+4*timedelta(days=1)
        b['window']=session_window(dict(DAY,date=later.date().isoformat()),later)
        b['frozen_at']=(later-M*5).isoformat()
        return a,b,T-M,later-M,[v[:10] for v in a['prior']]

    def test_shorten_window_churn_distinguished_from_common_window(self):
        a,b,ap,bp,days=self.fixture()
        r=lineage(a,b,ap,bp,days,days)
        self.assertEqual(r['actual_cohort']['overlap'],22)
        self.assertEqual(r['common_regular_window_cohort']['overlap'],26)
        self.assertEqual(r['actual_rank']['earlier']['cutoff_tie_count'],30)
        self.assertEqual(r['actual_rank']['later']['cutoff_tie_count'],26)
        self.assertEqual(r['actual_rank']['earlier']['selected'],rank(a))
        self.assertEqual(r['regular_window_projection']['earlier']['selected'],rank(b))
        self.assertEqual(r['paired_iex_history']['counts']['both_unusable'],56)
        self.assertEqual(sum(r['paired_iex_history']['counts'].values()),30*14*78)

    def test_exact_dates_and_publication_fail_closed(self):
        a,b,ap,bp,days=self.fixture()
        for invalid in (days[:-1],days[::-1],days[:-1]+[T.date().isoformat()]):
            with self.assertRaises(ValueError):audit_snapshot(a,ap,invalid)
        with self.assertRaises(ValueError):audit_snapshot(a,T,days)
        with self.assertRaises(ValueError):lineage(b,a,bp,ap,days,days)

    def test_paired_presence_values_and_roster(self):
        a,b,ap,bp,days=self.fixture()
        s=sorted(a['volumes'])[0]
        b['volumes'][s][0][0]=101
        b['volumes'][s][0][1]=None
        b['volumes'][s][0][50]=100
        r=paired_history(a,b,[s])
        self.assertEqual(r['counts']['positive_changed'],1)
        self.assertEqual(r['counts']['lost_positive'],1)
        self.assertEqual(r['counts']['gained_positive'],1)
        self.assertEqual(r['counts']['both_unusable'],13)
        with self.assertRaises(ValueError):paired_history(a,b,['ZZZZZ'])
        with self.assertRaises(ValueError):rank_details(a,[1,1])
