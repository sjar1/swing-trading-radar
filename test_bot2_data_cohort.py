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
    for k,v in a['window'].items():
        if k=='date':
            b['window'][k]=(T+1440*M).date().isoformat()
        elif isinstance(v,str):
            b['window'][k]=(c.datetime.fromisoformat(v)+1440*M).isoformat()
    b['frozen_at']=(T+1439*M).isoformat()
    b['prior']=a['prior'][1:]+[T.isoformat()]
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


if __name__=='__main__':
    unittest.main()
