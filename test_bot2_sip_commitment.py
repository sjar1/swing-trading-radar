import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import T,M,SYM,DAY,bar,frozen
import bot2_sip_commitment as c
import bot2_expansion as x


def fixture():
    f=frozen();f['prior'].sort();f['window']=x.session_window(DAY,T)
    names=SYM[:26]
    hist={s:[[1000+i]*78 for i in range(14)] for s in names}
    native={s:{T+i*5*M:bar(v=2000) for i in range(78)} for s in names}
    comm=c.create(f,hist,native,T+389*M,T+411*M,names)
    later=copy.deepcopy(f)
    tomorrow=T+timedelta(days=1)
    later['window']=x.session_window(dict(DAY,date=tomorrow.date().isoformat()),tomorrow)
    later['frozen_at']=(tomorrow-M).isoformat();later['prior']=comm['opens']
    new={s:hist[s][1:]+[[2000]*78] for s in names}
    return f,names,hist,native,comm,later,new


class Commitment(unittest.TestCase):
    def test_match_and_no_raw(self):
        f,n,h,b,comm,later,new=fixture()
        self.assertNotIn('volumes',comm);self.assertNotIn('rows',comm)
        self.assertEqual(c.verify(comm,n,later,new,T+412*M)['status'],'matched')
    def test_changed_volume_or_missing_detected(self):
        f,n,h,b,comm,later,new=fixture();new[n[0]][-1][0]=None
        self.assertEqual(c.verify(comm,n,later,new,T+412*M)['status'],'mismatch')
    def test_roster_change_not_matched(self):
        f,n,h,b,comm,later,new=fixture()
        self.assertEqual(c.verify(comm,n[:-1]+[SYM[26]],later,new,T+412*M)['status'],'unavailable')
    def test_future_commitment_rejected(self):
        f,n,h,b,comm,later,new=fixture()
        with self.assertRaises(ValueError):c.verify(comm,n,later,new,T+1440*M)
    def test_sip_only_closed(self):
        f,n,h,b,comm,later,new=fixture()
        with self.assertRaises(ValueError):c.create(f,h,b,T+388*M,T+411*M,n)
        with self.assertRaises(ValueError):c.create(f,h,b,T+389*M,T+411*M,n,'iex')
        with self.assertRaises(ValueError):c.verify(comm,n,later,new,T+412*M,'iex')
    def test_short_session_excluded_from_rolling_prior(self):
        f,n,h,b,comm,later,new=fixture()
        f['window'].update(close=(T+210*M).isoformat(),entry_end=(T+165*M).isoformat(),flatten_start=(T+180*M).isoformat())
        v=c.create(f,h,b,T+209*M,T+231*M,n)
        self.assertEqual(v['opens'],f['prior']);self.assertFalse(v['regular_session_added'])
    def test_numeric_representation_and_missing(self):
        f,n,h,b,comm,later,new=fixture()
        h[n[0]][0][0]=1000.;a=c.digest(n,f['prior'],h)
        h[n[0]][0][0]=1000;self.assertEqual(a,c.digest(n,f['prior'],h))
        h[n[0]][0][0]=None;self.assertNotEqual(a,c.digest(n,f['prior'],h))
