import unittest
from copy import deepcopy
import bot2_filter_funnel as f


def sample(day='2026-12-22',status='closed'):
    base={'missing_current_volume':1,'missing_prior_volume':1}
    low=dict(base,low_volume=2,price=1,missing_market=1)
    full=dict(base,price=1,missing_market=1,coverage=1,quoted=1)
    blocks={day+'T10:00:00-05:00':dict(full,valid=4,pass125=2,missing_proxy=1)}
    levels={}
    for k in f.LEVELS:
        quoted=k<=110
        stages=full if quoted else low
        trades=[('A',-40,10)] if quoted else []
        levels[str(k)]=dict(stages=dict(stages),trades=trades,completed=len(trades),
            portfolio={'unknown':0},net={str(c):sum(n-c*q for _,n,q in trades) for c in (0,1,2,3,5)})
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,feed='iex',status=status,session=day,
        through=day+('T15:59:00-05:00' if status=='closed' else 'T10:10:00-05:00'),
        watch=['A','B','C','D','E','F'],events=0,skipped=low,
        volume_probe=dict(blocks=blocks,levels=levels))


class FilterFunnel(unittest.TestCase):
    def test_attribution_and_no_assumed_trades(self):
        a=f.inspect(sample())
        x=a['levels']['125'];y=a['levels']['110']
        self.assertEqual(x['expected'],6)
        self.assertEqual(x['missing_data'],3)
        self.assertEqual(x['prequote_keys'],0)
        self.assertEqual(x['missing_proxy_within_market_bounds'],[1,1])
        self.assertEqual(y['incremental_prequote_vs_125'],1)
        self.assertEqual(y['completed'],1)
        self.assertEqual(y['net_cents']['2'],-60)

    def test_nonnested_counts_rejected(self):
        a=sample();a['volume_probe']['levels']['100']['stages']=dict(a['skipped'])
        with self.assertRaisesRegex(ValueError,'Non-nested'):f.inspect(a)

    def test_terminal_count_mismatch_rejected(self):
        a=sample();a['volume_probe']['blocks']['2026-12-22T10:00:00-05:00']['price']=2
        with self.assertRaisesRegex(ValueError,'Block'):f.inspect(a)

    def test_missing_proxy_bounds_not_assumed(self):
        a=sample()
        b=a['volume_probe']['blocks']['2026-12-22T10:00:00-05:00']
        b['missing_proxy']=0
        self.assertEqual(f.inspect(a)['levels']['125']['missing_proxy_within_market_bounds'],[0,0])

    def test_closed_vs_partial_duplicate_and_negative_costs(self):
        a=sample();b=sample('2026-12-23','partial')
        r=f.review([a,a,b],['2026-12-22','2026-12-23'])
        self.assertEqual(r['closed_sessions'],['2026-12-22'])
        self.assertEqual(r['missing_closed_sessions'],['2026-12-23'])
        self.assertEqual(r['pooled_closed']['110']['net_cents']['2'],-60)
        self.assertEqual(r['pooled_closed']['125']['expected'],6)

    def test_cost_mismatch_and_unknown_stage_rejected(self):
        a=sample();a['volume_probe']['levels']['110']['net']['2']=0
        with self.assertRaisesRegex(ValueError,'Cost mismatch'):f.inspect(a)
        a=sample();a['volume_probe']['levels']['110']['stages']['mystery']=1
        with self.assertRaisesRegex(ValueError,'Unrecognized'):f.inspect(a)
