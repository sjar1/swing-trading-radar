import unittest
from unittest.mock import patch
from test_bot2_expansion import T,M,SYM,PRE,bar,frozen
import bot2_recovery_matrix as a
import bot2_expanded_close as close


class Recovery(unittest.TestCase):
    def test_prior_minimum(self):
        p=[[10000]*78 for _ in range(14)]
        p[0][4]=p[1][4]=None
        self.assertIsNone(a.history_mean(p,4,14))
        self.assertEqual(a.history_mean(p,4,12),(10000,12))
        p[2][4]=0
        self.assertIsNone(a.history_mean(p,4,12))

    def test_native_volume(self):
        p=[[10000]*78 for _ in range(14)]
        native={T:bar(v=15000),T+5*M:bar(v=20000)}
        minutes={T+i*M:bar(v=3000) for i in range(5)}
        self.assertEqual(a.volume(native,minutes,p,T,T+5*M,14),(1.5,'minute_agrees'))
        minutes.pop(T)
        self.assertEqual(a.volume(native,minutes,p,T,T+5*M,14),(1.5,'native_only'))
        minutes[T]=bar(v=1)
        self.assertEqual(a.volume(native,minutes,p,T,T+5*M,14),(None,'volume_conflict'))
        self.assertEqual(a.volume(native,minutes,p,T,T+4*M,14),(None,'unaligned'))
        minutes[T]=bar(11,v=3000)
        self.assertEqual(a.volume(native,minutes,p,T,T+5*M,14),(None,'price_conflict'))

    def test_repair(self):
        data={'X':{T:bar()}}
        fixed,counts=a.repair_minutes(data,{'X':{T:bar(11),T+M:bar(),T+3*M:bar()}},T,T+2*M)
        self.assertNotIn(T,fixed['X'])
        self.assertIn(T,data['X'])
        self.assertNotIn(T+M,data['X'])
        self.assertIn(T+M,fixed['X'])
        self.assertEqual(counts,{'conflict':1,'recovered':1,'invalid':1})

    def sample(self):
        f=frozen()
        # Whole session represented by early valid blocks. Most stocks have no
        # usable opening volume, while peer returns are available.
        names=SYM+list(a.P)
        native={s:{T+i*5*M:bar(10.1+i*.001,v=1000) for i in range(6)} for s in names}
        minutes={s:{} for s in names}
        for s in a.P:
            minutes[s]={T+i*M:bar(10.1+i*.0002) for i in range(32)}
        s=SYM[0]
        native[s]={T+i*5*M:bar(10.1,v=20000) for i in range(5)}
        native[s][T+20*M]=bar(10.2,10.1,v=20000)
        minutes[s].update({T+23*M:bar(10.17,10.16),T+24*M:bar(10.2,10.17),
                           T+25*M:bar(10.2,10.2),T+26*M:bar(11.1,10.2)})
        return f,native,minutes

    def test_24_matrix(self):
        f,native,minutes=self.sample()
        result=a.evaluate(f,T+389*M,native,minutes,lambda *args:(PRE,PRE,'ok'),'native14')
        self.assertEqual(len(result['variants']),24)
        self.assertEqual(result['events'],1)
        self.assertEqual(result['variants']['spread']['completed'],1)
        self.assertEqual(result['variants']['mixed_reclaim_reference']['completed'],0)
        self.assertEqual(result['skipped']['input_native_only'],1)
        report=close.summarize([result])
        self.assertEqual(report['variants']['spread']['completed'],1)

    def test_missing_exit_stays_unknown(self):
        f,native,minutes=self.sample()
        del minutes[SYM[0]][T+26*M]
        b=a.evaluate(f,T+389*M,native,minutes,lambda *args:(PRE,PRE,'ok'),'native14')
        self.assertEqual(b['variants']['spread']['completed'],0)
        self.assertEqual(b['variants']['spread']['unpriced'],{'missing_bar':1})

    def test_snapshot_boundary(self):
        f,native,minutes=self.sample()
        a.validate(f,native,minutes)
        native[SYM[0]][T+390*M]=bar()
        with self.assertRaisesRegex(ValueError,'completed bar'):
            a.validate(f,native,minutes)

    def test_offline_no_network(self):
        f,native,minutes=self.sample()
        bundle=dict(frozen=f,native=a.pack(native),minutes=a.pack(minutes),quotes={},
                    mode='PAPER_DRY_RUN',orders_submitted=0)
        with patch.object(a.x.r,'historical_get',side_effect=AssertionError('network')):
            r=a.replay(bundle)
        self.assertEqual(r['reference']['status'],'unavailable')
        self.assertEqual(r['reference']['snapshot_id'],r['experiments']['native14']['snapshot_id'])
        coverage=r['experiments']['native14']['coverage']
        self.assertEqual(coverage['expected_minutes'],390)
        self.assertEqual(coverage['expected_native'],78)
        self.assertEqual(r['experiments']['native14']['skipped']['quote_not_captured'],1)

    def test_short_session_coverage(self):
        f,native,minutes=self.sample()
        f['window'].update(close=(T+210*M).isoformat(),entry_end=(T+165*M).isoformat(),
                           flatten_start=(T+180*M).isoformat())
        report=a.evaluate(f,T+209*M,native,minutes,lambda *args:(PRE,PRE,'ok'),'native14')
        self.assertEqual(report['coverage']['expected_minutes'],210)
        self.assertEqual(report['coverage']['expected_native'],42)
        with self.assertRaisesRegex(ValueError,'closed session'):
            a.evaluate(f,T+200*M,native,minutes,lambda *args:(PRE,PRE,'ok'),'native14')

    def test_no_mixing(self):
        f,native,minutes=self.sample()
        r=a.evaluate(f,T+389*M,native,minutes,lambda *args:(PRE,PRE,'ok'),'native14')
        with self.assertRaisesRegex(ValueError,'Separate'):
            close.summarize([r,dict(r,feed='sip')])
        with self.assertRaisesRegex(ValueError,'Separate'):
            close.summarize([r,dict(r,policy='other')])


if __name__=='__main__':
    unittest.main()
