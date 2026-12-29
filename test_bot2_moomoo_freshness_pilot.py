import unittest
from unittest.mock import patch,Mock
from datetime import timedelta
from bot2_moomoo_freshness_pilot import *
from bot2_moomoo_readonly import _ms
from test_bot2_moomoo_rest_benchmark_pilot import Clock,quota,row,payload

class FreshnessTests(unittest.TestCase):
    def simulate(self,used=0,after=0,fail=None,revise=False,late=False):
        c=Clock(OPEN+159*M);calls=[]
        class MM:
            def read(_,n):
                calls.append(('moomoo',n));c.sleep(1.25)
                if n==fail:raise PilotError('http_429')
                if n=='subscription_before':return quota(used)
                if n=='subscription_after':return quota(after)
                s=n.split('_')[-1];d=c.t.replace(second=0,microsecond=0)
                rows=[row(s,d-j*M) for j in range(25, -1,-1)]
                # Synthetic close-labelled final newest; later round modifies DIA target.
                if revise and n=='round_2_DIA':
                    for r in rows:
                        if _ms(r['time_key'])==OPEN+160*M:r['volume']=101
                return payload(rows)
        class AL:
            def read(_,n,cut):
                calls.append(('alpaca',n));c.sleep(1)
                if n==fail:raise PilotError('alpaca_http_429')
                if n.startswith('quote'):
                    t=c.t-timedelta(seconds=20 if late else 0.2)
                    return dict(quotes={s:dict(t=iso(t),bp=10,ap=10.1) for s in ROSTER})
                return dict(bars={s:[dict(t=iso(cut-j*M),o=10,h=11,l=9,c=10.5,v=100) for j in range(22,0,-1)] for s in ROSTER},next_page_token=None)
        return collect(MM(),AL(),clock=c.now,monotonic=c.mono,sleep=c.sleep),calls
    def test_exact_complete_and_one_novel_candidate(self):
        r,calls=self.simulate()
        self.assertEqual(r['status'],'completed_diagnostic_only');self.assertEqual(r['moomoo_attempted'],62);self.assertEqual(r['alpaca_attempted'],6)
        self.assertEqual(r['subscription_before'],ZERO);self.assertEqual(r['subscription_after'],ZERO)
        self.assertEqual([n for p,n in calls if p=='alpaca'],list(ALPACA_NAMES))
        x=r['results']['close_label']['symbols']['DIA']
        self.assertTrue(x['newest_is_target']);self.assertEqual(x['state'],'stable')
        self.assertTrue(x['delays']['2']['candidate_available']);self.assertFalse(x['delays']['2']['previous_filter_available'])
        self.assertTrue(x['delays']['2']['later_stable_candidate'])
        self.assertEqual(x['first_target_vs_mature_sip'],'agree')
        self.assertEqual(x['stable_latest22'],22)
        self.assertFalse(r['admitted_for_execution']);self.assertFalse(r['final_bar_semantics_verified'])
        self.assertGreaterEqual(stamp(r['receipts'][-1]['requested_at']),stamp(r['decision_cutoff'])+16*M)
    def test_revised_and_stale(self):
        r,_=self.simulate(revise=True,late=True)
        x=r['results']['close_label']['symbols']['DIA']
        self.assertEqual(x['state'],'revised');self.assertFalse(x['delays']['2']['later_stable_candidate'])
        self.assertFalse(x['delays']['2']['quote_within_5s'])
    def test_quota_and_throttle(self):
        r,calls=self.simulate(used=1)
        self.assertEqual(calls,[('moomoo','subscription_before')]);self.assertEqual(r['status'],'quota_not_zero')
        r,calls=self.simulate(fail='quote_1')
        self.assertEqual(calls[-1],('alpaca','quote_1'));self.assertEqual(r['status'],'stopped_or_unavailable')
        self.assertEqual(r['reason'],'alpaca_http_429')
        self.assertIsNone(r['results']['close_label']['symbols']['DIA']['first_22_vs_mature_sip'])
        r,calls=self.simulate(after=1)
        self.assertNotIn(('alpaca','sip_mature'),calls);self.assertEqual(r['status'],'post_quota_unverified')
    def test_future_duplicate_and_wrong_symbol(self):
        a=OPEN+5*M
        x,c=mm_rows(payload([row('DIA',a),row('DIA',a),row('DIA',a+M)]),'DIA',a)
        self.assertIsNone(x[a]);self.assertEqual(c['duplicate'],1);self.assertEqual(c['future'],1)
        with self.assertRaises(ValueError):mm_rows(payload([row('QQQ',a)]),'DIA',a)
    def test_reference_partial_and_pagination(self):
        cut=OPEN+30*M
        with self.assertRaises(ValueError):alp_bars(dict(bars={},next_page_token='x'),cut)
        self.assertEqual(alp_bars(dict(bars={}),cut),{s:{} for s in ROSTER})
    def test_fixed_host_and_no_order_endpoint(self):
        a=AlpacaRead('key','secret')
        with patch('bot2_moomoo_freshness_pilot.http.client.HTTPSConnection') as conn:
            with self.assertRaises(PilotError):a.read('order',OPEN+30*M)
            conn.assert_not_called()
            rsp=conn.return_value.getresponse.return_value;rsp.status=200;rsp.read.return_value=b'{"quotes":{}}'
            a.read('quote_pre',OPEN+30*M)
            self.assertEqual(conn.call_args.args[0],'data.alpaca.markets')
            req=conn.return_value.request.call_args
            self.assertEqual(req.args[0],'GET');self.assertTrue(req.args[1].startswith('/v2/stocks/quotes/latest?'))
            with self.assertRaises(PilotError):a.read('quote_pre',OPEN+30*M)
    def test_wrong_window_no_requests(self):
        c=Clock(CLOSE-21*M);mm=Mock();al=Mock()
        r=collect(mm,al,clock=c.now,monotonic=c.mono,sleep=c.sleep)
        self.assertEqual(r['status'],'outside_authorized_window');mm.read.assert_not_called();al.read.assert_not_called()
if __name__=='__main__':unittest.main()
