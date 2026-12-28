import copy
from datetime import datetime,timedelta,timezone
import unittest
from bot2_ranked_data_challenger import *

O=datetime.fromisoformat('2026-12-28T09:30:00-05:00')
C=O+timedelta(minutes=390)
A=O+timedelta(minutes=10)
D=A+timedelta(seconds=5)
N=tuple('T'+chr(65+i//26)+chr(65+i%26) for i in range(500))
PRIOR=['2026-12-'+x for x in ['04','07','08','09','10','11','14','15','16','17','18','21','22','23']]
PUB=O-timedelta(hours=3)


def snapshot():
    return dict(feed='iex',provider='alpaca',frozen_at=(PUB-timedelta(seconds=1)).isoformat(),
                prior=[x+'T09:30:00-05:00' for x in PRIOR],
                window=dict(date=O.date().isoformat(),open=O.isoformat(),close=C.isoformat(),
                            entry_end=(O+timedelta(minutes=345)).isoformat()),
                volumes={s:[[100]*78 for i in range(14)] for s in N})


def row(s,stamp=A,**kw):
    x=dict(code=code(s),update_time=int(stamp.timestamp()*1000),data_date=O.date().isoformat(),
           last_price=10,bid_price=9.99,ask_price=10.01,bid_vol=100,ask_vol=100,
           sec_status='NORMAL',suspension=False)
    x.update(kw)
    return x


def receipt(names,rows=None,at=A):
    return dict(requested=names,received_at=at.isoformat(),
                payload=dict(ret_code=0,data=dict(snapshot_list=[row(s,at) for s in names] if rows is None else rows)))


class RankedDataChallenger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=snapshot();cls.plan=freeze(cls.s,PUB,PRIOR)

    def test_rank_and_capacity(self):
        self.assertEqual(self.plan['eligible'],N)
        self.assertEqual(tuple(map(len,batches(self.plan))),(400,104))
        self.assertEqual(batches(self.plan)[0][-4:],BENCHMARKS)
        self.assertEqual(coverage_bound(500,433,300),dict(lower=233,upper=300))
        self.assertEqual(coverage_bound(500,433,396),dict(lower=329,upper=396))

    def test_rank_worst_day_before_total_and_open_history(self):
        s=copy.deepcopy(self.s)
        # Two omissions on one day are worse than three over three days.
        for j in (4,5):s['volumes'][N[0]][0][j]=None
        for i in (0,1,2):s['volumes'][N[1]][i][4]=None
        for i in (0,1,2):s['volumes'][N[2]][i][0]=None
        p=freeze(s,PUB,PRIOR)
        self.assertLess(p['ranked'].index(N[1]),p['ranked'].index(N[0]))
        self.assertNotIn(N[2],p['eligible'])
        self.assertEqual(p['ranked'][-1],N[2])
        self.assertEqual(len(p['eligible']),499)

    def test_cutoff_prior_only(self):
        for pub,dates in ((O,PRIOR),(PUB,PRIOR[::-1])):
            with self.assertRaises(ValueError):freeze(self.s,pub,dates)
        s=copy.deepcopy(self.s);s['window']['close']=(O+timedelta(minutes=210)).isoformat()
        with self.assertRaises(ValueError):freeze(s,PUB,PRIOR)

    def test_one_batch_target_and_no_need_for_reserve(self):
        a,b=batches(self.plan);v=select_snapshot_pool(self.plan,[receipt(a)],D)
        self.assertEqual(v['selected'],N[:250]);self.assertFalse(v['need_reserve'])
        self.assertEqual(v['snapshot_status_counts'][FRESH],396)
        self.assertEqual(v['snapshot_status_counts']['unrequested'],104)
        self.assertFalse(v['admitted_for_execution']);self.assertEqual(v['independent_bbo'],0)

    def test_refill_ranked_only_shortfall_and_no_duplicates(self):
        a,b=batches(self.plan)
        x=receipt(a,[row(s) for s in a[:230]+BENCHMARKS])
        v=select_snapshot_pool(self.plan,[x],D)
        self.assertTrue(v['need_reserve']);self.assertEqual(v['shortfall'],20)
        y=receipt(b,[row(s,A+timedelta(seconds=2)) for s in b[:30]],A+timedelta(seconds=2))
        v=select_snapshot_pool(self.plan,[x,y],D)
        self.assertEqual(v['selected'],N[:230]+N[396:416])
        self.assertEqual(v['selected_from_reserve'],20);self.assertFalse(v['need_reserve'])
        v=select_snapshot_pool(self.plan,[x,receipt(b,[],A+timedelta(seconds=2))],D)
        self.assertEqual(v['shortfall'],20);self.assertFalse(v['need_reserve'])

    def test_late_or_stale_while_refilling_never_passes(self):
        a,b=batches(self.plan)
        x=receipt(a,[row(s,A-timedelta(seconds=28)) for s in a])
        self.assertEqual(select_snapshot_pool(self.plan,[x],D)['selected_count'],0)
        x=receipt(a,[row(s,A+timedelta(seconds=1)) for s in a])
        self.assertEqual(select_snapshot_pool(self.plan,[x],D)['selected_count'],0)
        with self.assertRaises(ValueError):select_snapshot_pool(self.plan,[receipt(a,at=D)],D)
        with self.assertRaises(ValueError):select_snapshot_pool(self.plan,[receipt(a),receipt(b,at=A)],D)

    def test_age_sensitivity_same_cutoff_no_bbo_claim(self):
        a,_=batches(self.plan)
        first=[row(s,A-timedelta(seconds=10) if i<50 else A-timedelta(seconds=20) if i<100 else A) for i,s in enumerate(a)]
        v=select_snapshot_pool(self.plan,[receipt(a,first)],D)
        self.assertEqual(v['eligible_snapshot_age_counts'],{'5':296,'15':346,'30':396})
        self.assertEqual(v['selected_snapshot_age_counts'],{'5':150,'15':200,'30':250})
        self.assertEqual(v['independent_bbo'],0)

    def test_wrong_batch_and_malformed_data_fail_closed(self):
        a,b=batches(self.plan)
        with self.assertRaises(ValueError):select_snapshot_pool(self.plan,[receipt(a[::-1])],D)
        x=receipt(a,[row(s) for s in a]+[row('ZZZ')])
        v=select_snapshot_pool(self.plan,[x],D)
        self.assertEqual(v['selected_count'],0);self.assertEqual(v['snapshot_status_counts']['unavailable_batch'],396)
        x=receipt(a,[row(s) for s in a]+[row(a[0])])
        v=select_snapshot_pool(self.plan,[x],D)
        self.assertNotIn(a[0],v['selected'])
        self.assertEqual(v['snapshot_status_counts']['ambiguous'],1)

    def test_stream_stages_budget_no_actual_subscriptions(self):
        a,_=batches(self.plan);v=select_snapshot_pool(self.plan,[receipt(a)],D)
        for stage,units in ((26,60),(100,134),(150,184),(250,284)):
            r=stream_plan(self.plan,v,300,stage=stage)
            self.assertEqual(r['allocated'],units);self.assertEqual(r['stock_minute_count'],stage)
            self.assertEqual(r['stock_book_count'],26)
            self.assertEqual(r['network_calls'],0);self.assertFalse(r['admitted_for_execution'])
            self.assertGreaterEqual(r['remaining'],16)
        r=stream_plan(self.plan,v,100,stage=250)
        self.assertLess(r['stock_minute_count'],250);self.assertLessEqual(r['allocated'],84)
        self.assertEqual(stream_plan(self.plan,v,16)['allocated'],0)
        for units in (301,-1,True):
            with self.assertRaises(ValueError):stream_plan(self.plan,v,units)
        with self.assertRaises(ValueError):stream_plan(self.plan,v,300,stage=350)

    def test_stream_requires_benchmarks_and_valid_roster(self):
        a,_=batches(self.plan);v=select_snapshot_pool(self.plan,[receipt(a,[row(s) for s in a if s!='DIA'])],D)
        self.assertEqual(stream_plan(self.plan,v,300)['status'],'benchmark_snapshot_incomplete')
        v['selected_sha256']='tampered'
        with self.assertRaises(ValueError):stream_plan(self.plan,v,300)

    def test_later_archive_missing_roster_is_not_profit_or_covered(self):
        s=copy.deepcopy(self.s);o=O+timedelta(days=1);pub=PUB+timedelta(days=1)
        s['window'].update(date=o.date().isoformat(),open=o.isoformat(),close=(o+timedelta(minutes=390)).isoformat(),entry_end=(o+timedelta(minutes=345)).isoformat())
        s['frozen_at']=(pub-timedelta(seconds=1)).isoformat()
        s['prior']=s['prior'][1:]+[O.isoformat()]
        del s['volumes'][N[0]];s['volumes']['ZZZ']=[[100]*78 for _ in range(14)]
        r=compare_next(self.s,s,PUB,pub,PRIOR,PRIOR[1:]+[O.date().isoformat()])
        self.assertEqual(r['groups']['250']['expected_blocks'],16000)
        self.assertEqual(r['groups']['250']['present'],15936)
        self.assertEqual(r['groups']['250']['missing_symbols'],1)
        self.assertTrue(r['diagnostic_only'])
        with self.assertRaises(ValueError):compare_next(self.s,self.s,PUB,PUB,PRIOR,PRIOR)

if __name__=='__main__':unittest.main()
