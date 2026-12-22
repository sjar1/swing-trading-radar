import copy
import unittest

from bot2_snapshot_audit import summarize, matched


def fixture(minute=0):
    through=f'2026-12-22T10:{30+minute:02}:00-05:00'
    t='2026-12-22T10:20:00-05:00'
    d=dict(fresh=2,full5=1,full22=1,peer_pairs=2,proxy_complete=False,
           proxy_missing=dict(SPY=0,QQQ=0,IWM=0,DIA=2))
    sip=copy.deepcopy(d);sip['proxy_missing']['DIA']=0;sip['proxy_complete']=True
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,feed='iex',status='partial',
                session='2026-12-22',through=through,available=2,watch={'A':1,'B':2},
                frozen_at='2026-12-22T06:00:00-05:00',prior=['2026-12-21'],
                volume_probe={'blocks':{t:dict(valid=1,missing_current_volume=1)}},
                source_quality={'paired':{'status':'ok','data':dict(through=through,symbols=2,
                    iex=dict(status='ok',data=d),sip=dict(status='ok',data=sip))}})


class Snapshots(unittest.TestCase):
    def test_overlap_not_added(self):
        a,b=fixture(),fixture(5)
        out=summarize([b,a])
        self.assertEqual(out['latest']['expected'],2)
        self.assertEqual(out['overlaps'][0]['identical'],1)
        self.assertEqual(out['benchmark_coverage']['iex']['all_proxy_complete'],0)
        self.assertEqual(out['benchmark_coverage']['iex']['coverage_only_without_dia'],2)
        self.assertEqual(out['benchmark_coverage']['sip']['all_proxy_complete'],2)
    def test_revision_and_disappearance_reported(self):
        a,b=fixture(),fixture(5)
        t=next(iter(b['volume_probe']['blocks']))
        b['volume_probe']['blocks'][t]={'valid':2}
        self.assertEqual(summarize([a,b])['overlaps'][0]['changed'],[t])
        b['volume_probe']['blocks']={}
        self.assertEqual(summarize([a,b])['overlaps'][0]['disappeared'],[t])
    def test_duplicate_window_counted_once(self):
        a=fixture()
        self.assertEqual(summarize([a,a])['matched_windows'],1)
    def test_conflicting_duplicate_rejected(self):
        a,b=fixture(),fixture()
        b['source_quality']['paired']['data']['iex']['data']['fresh']=1
        b['source_quality']['paired']['data']['iex']['data']['peer_pairs']=1
        with self.assertRaises(ValueError):summarize([a,b])
    def test_mixed_identity_rejected(self):
        a,b=fixture(),fixture(5);b['watch']['A']=2
        with self.assertRaises(ValueError):summarize([a,b])
    def test_unavailable_feed_not_zero_coverage(self):
        a=fixture();a['source_quality']['paired']['data']['sip']={'status':'unavailable'}
        s=summarize([a])['benchmark_coverage']['sip']
        self.assertEqual(s['available_windows'],0)
        self.assertEqual(s['unavailable_windows'],1)
    def test_inconsistent_proxy_rejected(self):
        a=fixture();a['source_quality']['paired']['data']['iex']['data']['proxy_complete']=True
        with self.assertRaises(ValueError):matched(a)
    def test_price_coverage_inconsistency_rejected(self):
        a=fixture();a['source_quality']['paired']['data']['iex']['data']['full22']=2
        with self.assertRaises(ValueError):matched(a)
    def test_orders_rejected(self):
        a=fixture();a['orders_submitted']=1
        with self.assertRaises(ValueError):summarize([a])
