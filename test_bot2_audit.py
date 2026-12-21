import unittest
from unittest.mock import patch
from test_bot2_expansion import T,M,bar,frozen,x,SYM,PRE
from bot2_audit import audit


def sample():
    def fake(start,end,feed,symbols):
        data = {s:{T+i*M:bar(10.1+i*.0002,10.1+i*.0002) for i in range(32)}
                for s in symbols}
        data[SYM[0]].update({T+24*M:bar(10.2),T+25*M:bar(10.2,10.2),T+26*M:bar(10.9,10.2)})
        return data
    with patch.object(x,'minutes',fake),patch.object(x.r,'quote_pair',return_value=(PRE,PRE,'ok')):
        return x.scan(frozen(),T+32*M)


class Audit(unittest.TestCase):
    def test_reconcile(self):
        r=sample()
        self.assertEqual(audit(r)['cost_checks'],360)
        r['variants']['reference']['closed'][0]['net']+=1
        with self.assertRaisesRegex(ValueError,'arithmetic'):
            audit(r)

    def test_bad_cost(self):
        r=sample()
        r['timing']['screens']['pullback']['technical']['cost_grid_cents']['3']+=1
        with self.assertRaisesRegex(ValueError,'Cost'):
            audit(r)

    def test_partial_history(self):
        r=sample()
        r['timing']['history'][r['session']]={}
        with self.assertRaisesRegex(ValueError,'boundary'):
            audit(r)
