import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import os
import bot2_data_capture as a
from test_bot2_expansion import T,M,SYM,bar,frozen


class DataCapture(unittest.TestCase):
    def test_real_coverage_count(self):
        history={'X':[[1]*78 for _ in range(14)]}
        history['X'][0][4]=None
        v=a.prior_quality(history,['X'],[4,5])
        self.assertEqual(v['checks'],2)
        self.assertEqual(v['support'],{'14':1,'13':2,'12':2,'10':2})

    def test_cutoff_no_recent_sip(self):
        f=frozen()
        f['prior'].sort()
        self.assertIsNone(a.matched_cutoff(f,T+44*M))
        self.assertEqual(a.matched_cutoff(f,T+45*M),T+24*M)

    def test_bounds(self):
        f=frozen()
        f['prior'].sort()
        f['frozen_at']=(T+M).isoformat()
        with self.assertRaisesRegex(ValueError,'snapshot'):
            a.validate(f)

    def test_feed_data_agreement(self):
        names=['ABC']; keys=names+list(a.P)
        minute={s:{T+i*M:bar(v=100) for i in range(25)} for s in keys}
        native={s:{T+i*5*M:bar(v=500) for i in range(5)} for s in keys}
        minute['ABC'].pop(T)
        native['ABC'][T+5*M]=bar(v=501)
        native['ABC'].pop(T+10*M)
        result=a.data_quality(names,minute,native,T,T+24*M)
        self.assertEqual(result['blocks'],dict(native_only=1,conflict=1,
            missing_native_complete_minute=1,agreement=2))
        self.assertEqual(result['valid_minutes'],24)

    def test_no_broker_api(self):
        with self.assertRaisesRegex(ValueError,'Forbidden'):
            a.data_get_guard(a.x.e.PAPER,'/v2/orders')
        with self.assertRaisesRegex(ValueError,'Forbidden'):
            a.data_get_guard(a.x.e.DATA,'/v2/orders')
        with patch.object(a.x.e,'api',return_value={'bars':{}}):
            self.assertEqual(a.data_get_guard(a.x.e.DATA,'/v2/stocks/bars?symbols=ABC'),{'bars':{}})

    def test_receipt_ages_and_categories(self):
        names=['X'+str(i) for i in range(101)]
        now=T+M
        def fake(path):
            if names[0] in path:
                return {'quotes':{names[0]:dict(t=now.isoformat(),bp=1,ap=1.01,bs=1,**{'as':1}),
                                  names[1]:dict(t=now.isoformat(),bp=2,ap=1,bs=1,**{'as':1})}}
            return {'quotes':{names[-1]:dict(t=(now+M).isoformat(),bp=1,ap=1.01,bs=1,**{'as':1})}}
        times=iter([now,now,now+M/60,now+M,now+M+M/60,now+M+M/60])
        with patch.object(a.x.r,'historical_get',side_effect=fake):
            r=a.quote_snapshot(names,[names[0],names[-1]],lambda:next(times))
        self.assertEqual(r['quality_cohort']['within_2s'],2)
        self.assertEqual(r['universe']['counts']['invalid'],1)
        self.assertEqual(r['universe']['counts']['missing'],98)

    def test_waiting_still_captures_live_quotes(self):
        f=frozen();f['prior'].sort()
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a,'quote_snapshot',return_value={'ok':True}) as live,patch.object(a.bridge,'five',side_effect=AssertionError('no delayed data yet')):
                result=a.capture(f,T+10*M,Path(tmp))
                self.assertEqual(result['status'],'waiting_for_matched_feed')
                self.assertEqual(result['latest_iex_quotes']['status'],'ok')
                self.assertTrue(live.called)
                self.assertEqual(result['feeds'],{})
                self.assertTrue((Path(tmp)/'iex-latest.json').exists())

    def test_gap_selection(self):
        minute={'ABC':{T:bar()},'DEF':{T:bar()}}
        native={'ABC':{T:bar(v=500)},'DEF':{}}
        self.assertEqual(a.gap_sample(['ABC','DEF'],minute,native,T,T+4*M),[('ABC',T+4*M)])

    def test_trade_gap_end_and_truncation(self):
        row=dict(t=(T+M).isoformat(),p=10,s=1)
        with patch.object(a.x.r,'historical_get',return_value={'trades':{'ABC':[row]}}):
            self.assertEqual(a.trade_gap_status('ABC',T),'no_reported_trade')
        row['t']=T.isoformat()
        with patch.object(a.x.r,'historical_get',return_value={'trades':{'ABC':[row]}}):
            self.assertEqual(a.trade_gap_status('ABC',T),'reported_trade')
        with patch.object(a.x.r,'historical_get',return_value={'trades':{},'next_page_token':'a'}):
            self.assertEqual(a.trade_gap_status('ABC',T),'truncated')

    def test_storage_size_aggregate(self):
        with TemporaryDirectory() as tmp:
            a.private_write(Path(tmp)/'iex.json',{'test':'a'*1000})
            sizes=a.temporary_size(Path(tmp))
            self.assertEqual(sizes['files'],1)
            self.assertGreater(sizes['raw_bytes'],sizes['gzip_bytes_estimate'])

    def test_read_only_required_before_network(self):
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'1'}):
            with self.assertRaisesRegex(ValueError,'read-only'):
                a.capture(frozen(),T+60*M,Path(tmp))


if __name__=='__main__':
    unittest.main()
