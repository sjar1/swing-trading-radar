import unittest
from copy import deepcopy
from test_bot2_expansion import T,M,frozen
import bot2_data_cohort as c


def sample():
    f=deepcopy(frozen())
    f['prior'].sort()
    f['volumes']={s:[[1]*78 for _ in range(14)] for s in ('AAA','BBB','CCC')}
    return f


def later(a):
    b=deepcopy(a)
    start=c.datetime.fromisoformat(a['window']['open'])
    for k,v in a['window'].items():
        if k=='date':
            b['window'][k]=(start+1440*M).date().isoformat()
        elif isinstance(v,str):
            b['window'][k]=(c.datetime.fromisoformat(v)+1440*M).isoformat()
    b['frozen_at']=(start+1439*M).isoformat()
    b['prior']=a['prior'][1:]+[start.isoformat()]
    for s in b['volumes']:
        b['volumes'][s]=b['volumes'][s][1:]+[[1]*78]
    return b


class Cohort(unittest.TestCase):
    def test_rank_uses_only_prior(self):
        a=sample()
        a['volumes']['AAA'][0][4]=None
        a['volumes']['CCC'][0][0]=a['volumes']['CCC'][1][0]=a['volumes']['CCC'][2][0]=None
        self.assertEqual(c.rank(a,3),['BBB','AAA'])

    def test_missing_not_imputed(self):
        a=sample();b=later(a)
        del b['volumes']['CCC'];b['volumes']['AAA'][-1][4]=None
        row=c.next_coverage(a,b,list(a['volumes']))
        self.assertEqual(row['missing_symbols'],1)
        self.assertEqual(row['unobserved_symbol_blocks'],64)
        self.assertEqual(row['matched_blocks'],128)
        self.assertEqual(row['present'],127)

    def test_same_session_rejected(self):
        a=sample()
        with self.assertRaisesRegex(ValueError,'later snapshot'):
            c.next_coverage(a,a,['AAA'])

    def test_revision_accounting(self):
        a=sample();b=later(a)
        b['volumes']['BBB'][0][3]=None
        b['volumes']['CCC'][0][2]=2
        result=c.revision_check(a,b)
        self.assertEqual(result['counts']['presence_changed'],1)
        self.assertEqual(result['counts']['value_changed'],1)
        self.assertEqual(sum(result['counts'].values()),result['slots'])


class CohortSeries(unittest.TestCase):
    def test_shortened_then_next_regular_archive_same_prior(self):
        a=sample();b=later(a);d=later(b)
        opened=c.datetime.fromisoformat(b['window']['open'])
        b['window'].update(close=(opened+210*M).isoformat(),
             entry_end=(opened+165*M).isoformat(),flatten_start=(opened+180*M).isoformat())
        # The next regular date has precisely the same 14 full prior sessions.
        d['prior']=list(b['prior']);d['volumes']=deepcopy(b['volumes'])
        b['volumes']['AAA'][-1][4]=None
        expected=[a['window']['date'],b['window']['date']]
        r=c.series([d,b,a,b],expected,limit=2)
        row=r['days'][a['window']['date']]
        self.assertEqual(row['archive'],b['window']['date'])
        self.assertEqual(r['pooled']['cohort']['present'],127)
        self.assertEqual(row['repeat_archives'][0]['cohort']['present'],128)
        self.assertEqual(row['repeat_archives'][0]['revision']['counts']['presence_changed'],1)
        self.assertEqual(r['matched_sessions'],[a['window']['date']])
        self.assertEqual(r['unavailable_sessions'][b['window']['date']],
                         'shortened_source_excluded_regular_archive')

    def test_repeat_archive_after_full_session_is_ambiguous(self):
        a=sample();b=later(a);d=later(b)
        d['prior']=list(b['prior']);d['volumes']=deepcopy(b['volumes'])
        with self.assertRaisesRegex(ValueError,'Ambiguous'):
            c.series([a,d,b],[a['window']['date']],limit=2)

    def test_deduplicate_and_pool_distinct_sessions(self):
        a=sample();b=later(a)
        b['volumes']['AAA'][-1][4]=None
        result=c.series([b,a,b],[a['window']['date']],limit=2)
        self.assertEqual(result['matched_sessions'],[a['window']['date']])
        self.assertEqual(result['pooled']['cohort']['expected_blocks'],128)
        self.assertEqual(result['pooled']['cohort']['present'],127)
        self.assertEqual(result['pooled']['cohort']['matched_fraction'],127/128)
        self.assertEqual(result['pooled']['cohort']['worst_observed_session'],a['window']['date'])

    def test_two_distinct_evaluation_sessions(self):
        a=sample();b=later(a);d=later(b)
        b['volumes']['AAA'][-1][4]=None
        d['volumes']['BBB'][-1][5]=None
        r=c.series([a,b,d],['2026-12-21','2026-12-22'],limit=2)
        self.assertEqual(r['matched_sessions'],['2026-12-21','2026-12-22'])
        self.assertEqual(r['pooled']['cohort']['expected_blocks'],256)
        self.assertEqual(r['pooled']['cohort']['present'],254)

    def test_missing_selection_and_later_archive_not_zero(self):
        a=sample();b=later(a)
        result=c.series([a,b],['2026-12-20','2026-12-21','2026-12-22'],limit=2)
        self.assertEqual(result['unavailable_sessions'],{
            '2026-12-20':'missing_preopen_selection','2026-12-22':'missing_next_archive'})
        self.assertEqual(result['pooled']['cohort']['expected_blocks'],128)
        absent=c.series([a],['2026-12-21'],limit=2)
        self.assertIsNone(absent['pooled']['cohort'])

    def test_unobserved_symbols_stay_distinct(self):
        a=sample();b=later(a)
        del b['volumes']['AAA'];b['volumes']['BBB'][-1][4]=None
        r=c.series([a,b],['2026-12-21'],limit=2)['pooled']['cohort']
        self.assertEqual(r['expected_blocks'],128)
        self.assertEqual(r['matched_blocks'],64)
        self.assertEqual(r['unobserved_symbol_blocks'],64)
        self.assertEqual(r['missing_matched'],1)
        self.assertEqual(r['present'],63)
        self.assertEqual(r['matched_fraction'],63/64)
        self.assertEqual(r['observed_fraction_of_expected'],63/128)

    def test_reject_conflicting_duplicate_and_short_roster(self):
        a=sample();b=later(a);changed=deepcopy(a)
        changed['volumes']['AAA'][0][4]=None
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            c.series([a,changed,b],['2026-12-21'],limit=2)
        r=c.series([a,b],['2026-12-21'],limit=4)
        self.assertEqual(r['unavailable_sessions'],{'2026-12-21':'insufficient_prior_cohort_candidates'})
        self.assertIsNone(r['pooled']['cohort'])

    def test_explicit_dates_unique(self):
        with self.assertRaisesRegex(ValueError,'chronological'):
            c.series([sample()],['2026-12-21','2026-12-21'])


if __name__=='__main__':
    unittest.main()
