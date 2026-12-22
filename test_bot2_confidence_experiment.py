import copy
import unittest
from datetime import timedelta
from unittest.mock import patch
from test_bot2_expansion import T,M,SYM,PRE,DAY,bar,frozen
import bot2_confidence_experiment as c


def sample():
    f=frozen();f['window']=c.x.session_window(DAY,T);f['prior'].sort()
    names=SYM+list(c.confidence.PROXIES)
    minute={s:{T+i*M:bar(10.1+i*.0002,10.1+i*.0002) for i in range(32)} for s in names}
    minute[SYM[0]].update({T+24*M:bar(10.2),T+25*M:bar(10.2,10.2),T+26*M:bar(10.9,10.2)})
    native={s:{T+i*5*M:bar(v=20000) for i in range(6)} for s in names}
    t=T+25*M
    pre=dict(PRE,t=(t-timedelta(seconds=1)).isoformat(),bs=1,**{'as':1})
    post=dict(PRE,t=(t+timedelta(seconds=1)).isoformat(),bs=1,**{'as':1})
    quotes={SYM[0]+'/'+t.isoformat():[pre,post,'ok']}
    return f,minute,native,quotes,'iex',T+389*M


class Experiment(unittest.TestCase):
    def test_full_paired_matrix(self):
        with patch.object(c.x.r,'historical_get',side_effect=AssertionError('network')):
            a=c.compare(*sample())
        self.assertEqual(a['status'],'closed')
        self.assertEqual(len(a['variants']),24)
        self.assertEqual(a['variants']['reference']['reference']['completed'],1)
        self.assertEqual(a['variants']['reference']['trial']['completed'],1)
        self.assertEqual(a['variants']['reference']['incremental']['2'],0)
        self.assertEqual(a['vetoed_keys'],0)
    def test_native_veto_replays_not_drops_outcome(self):
        f,m,n,q,feed,through=sample();n[SYM[0]].pop(T+20*M)
        a=c.compare(f,m,n,q,feed,through)
        b=a['variants']['reference']
        self.assertEqual(a['vetoed_keys'],1)
        self.assertEqual(b['reference']['completed'],1)
        self.assertEqual(b['trial']['completed'],0)
        self.assertEqual(b['incremental']['2'],-b['reference']['grid']['2'])
        self.assertEqual(b['incremental_concentration']['best_symbol'],SYM[0])
    def test_missing_quote_record_not_zero_profit(self):
        f,m,n,q,feed,through=sample()
        a=c.compare(f,m,n,{},feed,through)
        self.assertEqual(a['status'],'unavailable')
        self.assertIsNone(a['variants'])
        self.assertEqual(a['missing_requested_quote_keys'],1)
    def test_missing_post_quote_outcome(self):
        f,m,n,q,feed,through=sample()
        next(iter(q.values()))[1]=None
        a=c.compare(f,m,n,q,feed,through)['variants']['reference']
        self.assertEqual(a['reference']['unknown'],1)
        self.assertEqual(a['trial']['unknown'],1)
    def test_reject_partial_and_sip(self):
        f,m,n,q,feed,through=sample()
        with self.assertRaises(ValueError):c.compare(f,m,n,q,feed,through-M)
        with self.assertRaises(ValueError):c.compare(f,m,n,q,'sip',through)
    def test_combine_missing_sessions_not_zeros(self):
        a=c.compare(*sample());day=a['session']
        r=c.combine([a],[day,'2026-12-22'])
        self.assertEqual(r['matched_sessions'],[day])
        self.assertEqual(r['missing_or_unavailable'],['2026-12-22'])
        self.assertEqual(len(r['variants']),24)
        self.assertNotIn('paired_ledgers',r['sessions'][day])
        self.assertIsNone(c.combine([],['2026-12-22'])['variants'])
