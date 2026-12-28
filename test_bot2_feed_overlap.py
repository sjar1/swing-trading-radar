import copy
import itertools
import unittest
from test_bot2_expansion import T,M,frozen
from bot2_data_cohort import rank
from bot2_data_confidence import snapshot_id
from bot2_feed_overlap import bounds,combine,audit


class FeedOverlap(unittest.TestCase):
    def test_sharp_bounds_exhaustive_small_populations(self):
        for n in range(5):
            masks=list(itertools.product((False,True),repeat=n))
            for a in range(n+1):
                for b in range(n+1):
                    cells=[(sum(x and y for x,y in zip(i,j)),
                            sum(not x and y for x,y in zip(i,j)),
                            sum(x and not y for x,y in zip(i,j)),
                            sum(not x and not y for x,y in zip(i,j)))
                           for i in masks if sum(i)==a for j in masks if sum(j)==b]
                    r=bounds(n,a,b)
                    for key,k in zip(r['cells'],range(4)):
                        self.assertEqual(r['cells'][key],[min(c[k] for c in cells),max(c[k] for c in cells)])

    def test_stratification_improves_bounds(self):
        a=bounds(10,10,0);b=bounds(10,0,10)
        refined=combine([a,b])
        self.assertEqual(refined['cells']['both_present'],[0,0])
        self.assertEqual(bounds(20,10,10)['cells']['both_present'],[0,10])
        self.assertEqual(refined['cells']['sip_only'],[10,10])

    def fixture(self):
        f=frozen();f['prior'].sort()
        names=rank(f);n=len(f['volumes']);c=len(names)
        proxies={'SPY':25,'QQQ':25,'DIA':5,'IWM':25}
        def data(size,complete,native,valid,proxy):
            return dict(expected_minutes=25*size,valid_minutes=valid,
                        expected_five_minute_blocks=5*size,
                        blocks={'agreement':complete,'native_only':native-complete,'missing_both':5*size-native},
                        proxy_minutes=proxy)
        r=dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',
            session=f['window']['date'],snapshot_id=snapshot_id(f),status='partial',
            through=(T+24*M).isoformat(),captured_at=(T+45*M).isoformat(),quality_cohort={'symbols':names},feeds={})
        for feed,base,sub,proxy in (
            ('iex',data(n,n,4*n,15*n,proxies),data(c,c,4*c,15*c,proxies),proxies),
            ('sip',data(n,4*n,5*n,24*n,{s:25 for s in proxies}),data(c,4*c,5*c,24*c,{s:25 for s in proxies}),None)):
            base['quality_cohort']=sub;r['feeds'][feed]={'status':'ok','quality':base}
        return f,r,T+46*M

    def test_actual_shape_and_explicit_missing(self):
        f,r,pub=self.fixture();out=audit(r,f,pub)
        self.assertEqual(out['benchmarks']['individual']['DIA']['cells']['sip_only'],[20,20])
        self.assertEqual(out['metrics']['minute']['cohort']['cells']['sip_only'],[9*26,10*26])
        self.assertEqual(out['metrics']['native_five_minute']['cohort']['cells']['sip_only'],[26,26])
        r['feeds']['sip']={'status':'unavailable'}
        self.assertEqual(audit(r,f,pub)['comparison_status'],'unavailable')
        r.update(status='waiting_for_matched_feed',through=None,feeds={},captured_at=(T+15*M).isoformat())
        self.assertEqual(audit(r,f,pub)['comparison_status'],'unavailable')

    def test_reject_bad_provenance_counts_and_cutoff(self):
        f,r,pub=self.fixture()
        for change in ('roster','orders','cutoff','partition','minute','benchmark'):
            v=copy.deepcopy(r);q=v['feeds']['iex']['quality']
            if change=='roster':v['quality_cohort']['symbols'].reverse()
            elif change=='orders':v['orders_submitted']=False
            elif change=='cutoff':v['through']=(T+29*M).isoformat()
            elif change=='partition':q['blocks']['native_only']+=1
            elif change=='minute':q['valid_minutes']=0
            else:q['proxy_minutes']=dict(q['proxy_minutes'],DIA=6)
            with self.assertRaises(ValueError):audit(v,f,pub)
        with self.assertRaises(ValueError):audit(r,f,T+44*M)
