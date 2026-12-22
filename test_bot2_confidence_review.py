import copy
import unittest
import bot2_confidence_review as r

DAY='2026-12-22'
STAMP=DAY+'T12:45:00-05:00'
THROUGH=DAY+'T12:49:00-05:00'


def group(n,feed):
    # Legitimate no-quote evidence; not a complete score.
    reasons={'quote_not_sampled':n}
    if feed=='sip':reasons['prior_volume_unavailable']=n
    return dict(symbols=n,complete=0,known_quote=0,index_buckets={'unobserved':n},reasons=reasons)


def report():
    out=dict(session=DAY,mode='PAPER_DRY_RUN',orders_submitted=0,
             raw_retention='temporary_runner_only',status='partial',through=THROUGH,
             quality_cohort={'symbols':[str(i) for i in range(26)]},feeds={})
    for f in r.FEEDS:
        row=dict(decision=STAMP,expected_peer_count=375,benchmark_missing={s:0 for s in r.PROXIES},
                 groups={'universe':group(500,f),'quality_cohort':group(26,f)},
                 benchmark_context=dict(three_all_advancing=True,four_all_advancing=False,agreement=False,missing_endpoints=0))
        out['feeds'][f]={'status':'ok','quality':dict(expected_minutes=500*200,
            quality_cohort={'expected_minutes':26*200},confidence_shadow={'status':'ok',
                'data':dict(feed=f,source_through=THROUGH,decisions=[row])})}
    return out


def row(a,f='iex'):
    return a['feeds'][f]['quality']['confidence_shadow']['data']['decisions'][0]


class Review(unittest.TestCase):
    def test_dedup_and_sign_disagreement(self):
        a=report();d=r.review([a,copy.deepcopy(a)],[DAY])['sessions'][DAY]
        self.assertEqual(d['captures'],2)
        self.assertEqual(d['matched_decisions'],1)
        self.assertEqual(d['feeds']['iex']['cohort_slots'],26)
        self.assertEqual(d['feeds']['iex']['disagree'],1)
        self.assertEqual(d['cross_feed']['four_all_advancing']['agree'],1)
    def test_conflicting_same_stamp_excluded(self):
        a=report();b=copy.deepcopy(a)
        row(b)['benchmark_context'].update(four_all_advancing=True,agreement=True)
        d=r.review([a,b],[DAY])['sessions'][DAY]
        self.assertEqual(d['feeds']['iex']['conflicting_decisions'],1)
        self.assertEqual(d['matched_decisions'],0)
    def test_missing_dia_not_agreement(self):
        a=report();x=row(a)
        x['benchmark_missing']['DIA']=1
        x['benchmark_context'].update(four_all_advancing=None,agreement=None,missing_endpoints=1)
        for g in x['groups'].values():g['reasons']['benchmark_gap']=g['symbols']
        d=r.review([a],[DAY])['sessions'][DAY]
        self.assertEqual(d['feeds']['iex']['unknown'],1)
        self.assertEqual(d['cross_feed']['four_all_advancing']['unknown'],1)
        self.assertEqual(d['cross_feed']['three_all_advancing']['comparable'],1)
    def test_no_sip_promotion(self):
        a=report();g=row(a,'sip')['groups']['quality_cohort']
        g['index_buckets']={'100':26}
        with self.assertRaises(ValueError):r.review([a],[DAY])
    def test_bad_count_rejected(self):
        a=report();row(a)['groups']['quality_cohort']['complete']=1
        with self.assertRaises(ValueError):r.review([a],[DAY])
    def test_no_capture_and_missing_close_distinct(self):
        d=r.review([report()],[DAY,'2026-12-21'])
        self.assertEqual(d['missing_sessions'],['2026-12-21'])
        self.assertEqual(d['missing_closed_sessions'],['2026-12-21',DAY])
    def test_changed_cohort_rejected(self):
        a=report();b=copy.deepcopy(a);b['quality_cohort']['symbols'][0]='new'
        with self.assertRaises(ValueError):r.review([a,b],[DAY])
    def test_wrong_cutoff_rejected(self):
        a=report();a['feeds']['iex']['quality']['confidence_shadow']['data']['source_through']=STAMP
        with self.assertRaises(ValueError):r.review([a],[DAY])
    def test_three_four_cross_feed_disagreement(self):
        a=report();row(a,'sip')['benchmark_context'].update(three_all_advancing=False,agreement=True)
        d=r.review([a],[DAY])['sessions'][DAY]
        self.assertEqual(d['cross_feed']['three_all_advancing']['disagree'],1)
        self.assertEqual(d['cross_feed']['four_all_advancing']['agree'],1)
    def test_older_report_not_scored(self):
        a=report();a['feeds']['iex']['quality'].pop('confidence_shadow')
        d=r.review([a],[DAY])['sessions'][DAY]
        self.assertEqual(d['feeds']['iex']['unavailable_captures'],1)
        self.assertEqual(d['feeds']['iex']['unique_decisions'],0)
