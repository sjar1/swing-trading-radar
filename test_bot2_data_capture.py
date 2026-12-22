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

    def test_read_only_required_before_network(self):
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'1'}):
            with self.assertRaisesRegex(ValueError,'read-only'):
                a.capture(frozen(),T+60*M,Path(tmp))


if __name__=='__main__':
    unittest.main()
