import unittest
from datetime import timedelta
from bot2_orderflow_challenger import ofi_increment,review,VERSION
from bot2_moomoo_readonly import BENCHMARKS
from bot2_moomoo_stream_review import VENUES
from test_bot2_crossfeed_asof import O,C,D
from test_bot2_book_asof_review import book
from test_bot2_moomoo_cohort_pilot import C as COHORT

N=tuple(BENCHMARKS)+COHORT
S= D-timedelta(seconds=25)
E= D+timedelta(seconds=10)
SYM=COHORT[0]
ATTEST=tuple((s,v) for s in N for v in VENUES)

def frame(offset,venue,qb,qa,symbol=SYM,received=None,**kwargs):
    r=book(D+timedelta(seconds=offset),venue=venue,symbol=symbol,
           bid=10,ask=10.01,volume=qb,received=received,**kwargs)
    r['frame']['data']['ask_list'][0]['volume']=qa
    return r

def pressure(confirm=True,venues=VENUES):
    states=[(-16,200,200),(-12,150,250),(-8,100,300),(-4,75,325),(-1,50,350)]
    if confirm:states.extend([(2,450,50),(4,500,40)])
    return sorted([frame(t,v,b,a) for t,b,a in states for v in venues],key=lambda x:x['received_at'])

def run(rows,spans=((S,E),),units=ATTEST,a=E):
    r=review(rows,spans,N,O,C,a,[D],units)
    return r,next(x for x in r['entries'] if x['symbol']==SYM)

class OrderFlowTests(unittest.TestCase):
    def test_formula_unchanged_levels_and_moving_prices(self):
        self.assertEqual(ofi_increment((10,11,100,100),(10,11,200,50)),(150,112.5))
        self.assertEqual(ofi_increment((10,11,100,100),(11,12,200,50))[0],300)
        self.assertEqual(ofi_increment((11,12,200,50),(10,11,100,100))[0],-300)
        self.assertEqual(ofi_increment((10,11,100,100),(10,11,100,100))[0],0)
        for bad in ((11,10,100,100),(10,11,0,100),(10,11,True,100)):
            with self.assertRaises(ValueError):ofi_increment((10,11,100,100),bad)

    def test_sustained_sell_and_single_positive_confirmation(self):
        r,v=run(pressure())
        self.assertEqual(v['status'],'deferred_confirmation_requires_all_guards')
        self.assertEqual(v['deferred_cutoff'],(D+timedelta(seconds=5)).isoformat())
        self.assertTrue(all(x['pressure']=='sell' for w in v['original_pressure_windows'] for x in w.values()))
        self.assertTrue(all(x['pressure']=='buy' for x in v['confirmation_window'].values()))
        self.assertEqual(r['expected_cohort_decisions'],26)
        self.assertEqual(r['cohort_status']['unknown_origin_flow'],25)
        self.assertFalse(r['execution_admitted'])
        self.assertFalse(r['event_sequence_verified'])

    def test_no_confirmation_or_mixed_does_not_enter(self):
        r=pressure(False)+[frame(2,v,40,360) for v in VENUES]
        r.sort(key=lambda x:x['received_at'])
        self.assertEqual(run(r)[1]['status'],'deferred_no_confirmation')
        self.assertEqual(run(pressure(False))[1]['status'],'deferred_observation_unavailable')
        r=pressure()
        for x in r:
            if x['frame']['data']['exchange']=='ARCA':
                a=x['frame']['data'];a['bid_list'][0]['volume'],a['ask_list'][0]['volume']=a['ask_list'][0]['volume'],a['bid_list'][0]['volume']
        self.assertEqual(run(r)[1]['status'],'original_timing_requires_original_guards')

    def test_later_arrivals_never_used_at_origin_or_confirmation(self):
        t=pressure(False)
        t.extend(frame(-1,v,500,40,received=D) for v in VENUES)
        # Equal event time with conflicting values arrives at the cutoff, not before.
        t.sort(key=lambda x:x['received_at'])
        self.assertEqual(run(t)[1]['status'],'deferred_observation_unavailable')
        v=run(pressure(False),spans=((S,D),),a=D)[1]
        self.assertEqual(v['status'],'deferred_observation_unavailable')

    def test_units_missing_venue_not_guessed(self):
        self.assertEqual(run(pressure(),units=())[1]['original_pressure_windows'][0]['NASDAQ']['status'],
                         'size_unit_continuity_unverified')
        r=pressure(venues=('NASDAQ',))
        self.assertEqual(run(r)[1]['status'],'unknown_origin_flow')
        for x in r:x['frame']['data'].pop('exchange')
        report,v=run(r)
        self.assertGreater(report['counts']['unknown_venue'],0)
        self.assertEqual(v['status'],'unknown_origin_flow')

    def test_disconnect_and_missing_book_not_carried_forward(self):
        spans=((S,D-timedelta(seconds=9)),(D-timedelta(seconds=8),E))
        self.assertEqual(run(pressure(),spans=spans)[1]['status'],'unknown_origin_flow')
        self.assertEqual(run(pressure()[2:])[1]['status'],'unknown_origin_flow')

    def test_snapshot_repeats_do_not_add_flow(self):
        rows=pressure()
        repeat=frame(-12,'NASDAQ',150,250,received=D-timedelta(seconds=11))
        # Identical exchange event, later server-send still no new flow.
        repeat['frame']['timestamp']+=500
        rows.append(repeat);rows.sort(key=lambda x:x['received_at'])
        r,v=run(rows)
        self.assertEqual(r['counts']['identical_event_repeat'],1)
        self.assertEqual(v['status'],'deferred_confirmation_requires_all_guards')
        self.assertEqual(v['original_pressure_windows'][0]['NASDAQ']['distinct_updates'],1)

    def test_conflicting_same_event_and_reordered_data_veto(self):
        rows=pressure()
        rows.append(frame(-12,'NASDAQ',130,270,received=D-timedelta(seconds=11)))
        rows.sort(key=lambda x:x['received_at'])
        self.assertEqual(run(rows)[1]['status'],'unknown_origin_flow')
        rows=pressure()
        rows.append(frame(-12,'ARCA',150,250,received=D-timedelta(seconds=6)))
        rows.sort(key=lambda x:x['received_at'])
        self.assertEqual(run(rows)[1]['status'],'unknown_origin_flow')

    def test_ambiguous_level_and_invalid_book_veto(self):
        rows=pressure()
        rows[2]['frame']['data']['bid_list'].append({'price':10,'volume':400})
        self.assertEqual(run(rows)[1]['status'],'unknown_origin_flow')
        rows=pressure()
        rows[2]['frame']['data']['ask_list'][0]['price']=9
        self.assertEqual(run(rows)[1]['status'],'unknown_origin_flow')

    def test_constraint_scope_and_future(self):
        with self.assertRaises(ValueError):run([frame(-12,'NASDAQ',1,1,symbol='ZZZ')])
        with self.assertRaises(ValueError):run([frame(-12,'NASDAQ',1,1,received=D-timedelta(seconds=13))])
        with self.assertRaises(ValueError):run([],spans=((S,E),(D,E)))
        with self.assertRaises(ValueError):run([],units=((SYM,'NASDAQ'),(SYM,'NASDAQ')))
        self.assertEqual(run([])[0]['schema'],VERSION)

if __name__=='__main__':unittest.main()
