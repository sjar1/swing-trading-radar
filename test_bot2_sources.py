import unittest
import bot2_sources as s
from test_bot2_expansion import T,M,bar


class Quality(unittest.TestCase):
    def test_alignment(self):
        d={k:{T-i*M:bar() for i in range(22)} for k in ('ABC',*s.x.r.PROXIES)}
        self.assertEqual(s.compare(d,T,{'ABC'})['full22'],1)
        del d['ABC'][T-M]
        del d['SPY'][T-8*M]
        q=s.compare(d,T,{'ABC'})
        self.assertEqual(q['full5'],0)
        self.assertFalse(q['proxy_complete'])

    def test_prior(self):
        lines=['Date|Symbol|ShortVolume|TotalVolume','20261218|ABC|25|100','20261221|XYZ|45|100']
        a=s.finra_rows(lines,'20261218',{'ABC','XYZ'})
        self.assertEqual(a['reported_short_volume_fraction'],{'ABC':.25})

    def test_archive(self):
        rows=[dict(symbol='X',retrieved_at_utc=T.isoformat(),price_as_of=(T-M).isoformat())]
        self.assertEqual(s.archived(rows,T)['X']['age_seconds'],60)
        self.assertEqual(s.archived(rows,T-M),{})
        self.assertEqual(s.optional(lambda:1/0)['status'],'unavailable')

    def test_stream_budget(self):
        import bot2_live as live
        watch={str(i):i for i in range(50)}
        watch['SPY']=200
        names=live.select(watch)
        self.assertEqual(len(set(names)),10)
        self.assertEqual(names[4],'49')
        self.assertEqual(live.summarize(names,{'SPY','IWM'},{'SPY'})['quote_only'],1)

    def test_live_age(self):
        from unittest.mock import patch
        q=dict(t=s.datetime.now(s.x.e.NY).isoformat(),bp=10,ap=10.01)
        with patch.object(s.x.r,'historical_get',return_value={'quotes':{'SPY':q,'ABC':dict(q,bp=11)}}):
            a=s.live_quotes(['SPY','ABC'])
            self.assertEqual(a['within_60s'],1)

    def test_native_volume(self):
        snap=dict(volumes={'ABC':[[100]*78 for _ in range(14)]})
        b=bar(v=150)
        b['t']=(T+20*M).isoformat()
        report=dict(watch={'ABC':1},through=(T+24*M).isoformat())
        from unittest.mock import patch
        with patch.object(s.x,'paged',return_value={'ABC':[b]}),patch.object(s.x,'minutes',return_value={'ABC':{}}):
            a=s.native(snap,report,T)
            self.assertEqual(a['extra_usable'],1)
            self.assertEqual(a['extra_above_125'],1)
