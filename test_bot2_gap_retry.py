import unittest
from unittest.mock import Mock
from copy import deepcopy
from test_bot2_expansion import T,M,bar
import bot2_gap_retry as r

class GapRetry(unittest.TestCase):
    def inputs(self):
        names=['ABC','DEF','GHI','JKL']; cohort=['ABC','DEF']
        minute={s:{T+i*M:bar() for i in range(25)} for s in names+list(r.P)}
        minute['DIA'].pop(T+24*M);minute['DIA'].pop(T+9*M);minute['ABC'].pop(T)
        return names,cohort,minute
    def test_consistent_recovery_and_no_mutation(self):
        n,c,m=self.inputs();before=deepcopy(m)
        def get(start,end,feed,names):
            self.assertEqual((start,end,feed),(T,T+24*M,'iex'))
            self.assertEqual(len(names),1);return {names[0]:{T+i*M:bar() for i in range(25)}}
        z=r.retry(n,c,m,T,T+24*M,'iex',get)
        self.assertEqual(m,before);self.assertEqual(z['requests'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_endpoint_recovery'],2)
        self.assertEqual(z['groups']['quality_cohort']['counts']['consistent_late_recovery'],1)
    def test_inconsistent_no_recovery(self):
        n,c,m=self.inputs()
        def get(start,end,feed,names):
            rows={T+i*M:bar() for i in range(25)}
            rows[T+M]=bar(v=500)
            return {names[0]:rows}
        z=r.retry(n,c,m,T,T+24*M,'iex',get)
        self.assertEqual(z['benchmarks']['DIA']['valid_retry_for_gap'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_endpoint_recovery'],0)
    def test_missing_remains_missing(self):
        n,c,m=self.inputs();z=r.retry(n,c,m,T,T+24*M,'iex',lambda a,b,f,sy:{sy[0]:m[sy[0]]})
        self.assertEqual(z['benchmarks']['DIA']['still_missing_or_invalid'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_late_recovery'],0)
    def test_request_cap_and_budget(self):
        names=['A','B','C','D','E','F','G','H']; cohort=names[:4]
        m={s:{} for s in names+list(r.P)}
        get=lambda a,b,f,sy:{sy[0]:{}}
        z=r.retry(names,cohort,m,T,T+24*M,'iex',get)
        self.assertEqual(z['requests'],10)
        times=iter([0,36]+[36]*12)
        z=r.retry(names,cohort,m,T,T+24*M,'iex',get,lambda:next(times))
        self.assertEqual(z['requests'],0)
    def test_bad_response_and_provider_error_not_coverage(self):
        n,c,m=self.inputs()
        z=r.retry(n,c,m,T,T+24*M,'iex',lambda *a:{'UNKNOWN':{}})
        self.assertEqual(z['benchmarks']['DIA']['status'],'unavailable')
        self.assertEqual(z['groups']['quality_cohort']['statuses']['request_unavailable'],1)
    def test_direct_minute_single_page(self):
        from unittest.mock import patch
        with patch.object(r.time,'sleep'),patch.object(r.x.r,'api',return_value={'bars':{},'next_page_token':'unsafe'}) as get:
            with self.assertRaises(ValueError):
                r.direct_minute(T,T+24*M,'iex',['DIA'])
            get.assert_called_once()
            self.assertIn('symbols=DIA',get.call_args.args[1])
            self.assertIn('feed=iex',get.call_args.args[1])
