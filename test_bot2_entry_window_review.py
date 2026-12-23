import unittest
from copy import deepcopy
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import bot2_entry_window_review as r

P=r.PROXIES
NY=ZoneInfo('America/New_York')


def fixture(day='2026-12-22',minutes=25,closed=False,dia=False):
    opened=datetime.fromisoformat(day+'T09:30').replace(tzinfo=NY)
    d=len(range(25,min(minutes-45,345),5)) if closed else minutes//5-4
    through=(opened+timedelta(minutes=minutes-1)).isoformat()
    status='closed' if closed else 'partial'
    out=dict(session=day,status=status,through=through,mode='PAPER_DRY_RUN',
        orders_submitted=0,raw_retention='temporary_runner_only',
        quality_cohort={'symbols':[str(i) for i in range(26)]},snapshot_id='a'*64,feeds={})
    for feed in r.FEEDS:
        gap=dia and feed=='iex'
        market=dict(strict_four_complete=0 if gap else d,only_dia_missing=d if gap else 0,
                    only_dia_missing_native_pair_available=d if gap else 0,
                    other_proxy_missing=0,matched_advancing_count_agree=0 if gap else d,
                    matched_advancing_count_unknown=d if gap else 0)
        proxy={s:dict(valid_minute_direction=d,valid_native_direction=d,
                      matched_direction_agree=d,matched_exact_closes=d) for s in P}
        if gap:proxy['DIA']=dict(required_minutes_missing=d,valid_native_direction=d,
                                    native_pair_minute_pair_missing=d)
        groups={}
        for label,n in [('universe',500),('quality_cohort',26)]:
            k=n*d
            missing='benchmark_gap' if gap else 'prior_volume_unavailable' if feed=='sip' else None
            groups[label]=dict(symbols=n,slots=k,strict_prequote_complete=0 if missing else k,
                              multiple_missing_inputs=0,prior_unavailable=k if feed=='sip' else 0,
                              price_native_market_peer_complete=0 if gap else k,
                              only_dia_gap_native_pair_headroom=k if gap else 0,
                              missing_input_slots={missing:k} if missing else {},
                              sole_missing_input_slots={missing:k} if missing else {})
        data=dict(schema_version=1,snapshot_id=out['snapshot_id'],feed=feed,session=day,through=through,status=status,
                  entry_decisions=d,groups=groups,benchmark_windows=market,proxies=proxy)
        out['feeds'][feed]=dict(status='ok',quality=dict(expected_minutes=500*minutes,
            quality_cohort=dict(expected_minutes=26*minutes),entry_window_audit=dict(status='ok',data=data)))
    return out


def auditrow(report,feed='iex'):
    return report['feeds'][feed]['quality']['entry_window_audit']['data']


class Review(unittest.TestCase):
    def test_partial_dia_headroom_not_strict(self):
        a=fixture(dia=True)
        o=r.review([a],['2026-12-22'])
        row=o['sessions']['2026-12-22']
        self.assertEqual(row['matched_structural_difference']['quality_cohort'],26)
        self.assertEqual(row['feeds']['iex']['groups']['quality_cohort']['strict_prequote_complete'],0)
        self.assertEqual(row['feeds']['sip']['groups']['quality_cohort']['strict_prequote_complete'],0)
        self.assertIsNone(o['pooled_closed'])

    def test_duplicate_and_partial_not_pooled(self):
        a=fixture();b=fixture(minutes=390,closed=True);c=fixture('2026-12-23')
        o=r.review([a,b,b,c],['2026-12-22','2026-12-23'])
        self.assertEqual(o['matched_closed_sessions'],['2026-12-22'])
        self.assertEqual(o['pooled_closed']['iex']['entry_decisions'],64)
        self.assertEqual(o['pooled_closed']['iex']['groups']['quality_cohort']['slots'],1664)
        self.assertEqual(o['missing_closed_sessions'],['2026-12-23'])

    def test_conflicting_closed_not_counted(self):
        a=fixture();b=fixture(minutes=390,closed=True);c=fixture(minutes=390,closed=True,dia=True)
        o=r.review([a,b,c],['2026-12-22'])
        self.assertEqual(o['sessions']['2026-12-22']['conflicting_cutoffs'],1)
        self.assertEqual(o['sessions']['2026-12-22']['status'],'partial')
        self.assertIsNone(o['pooled_closed'])

    def test_regular_and_shortened_pooled_separately_from_partial(self):
        a=fixture(minutes=390,closed=True);b=fixture('2026-12-24',minutes=210,closed=True)
        o=r.review([a,b],['2026-12-22','2026-12-24'])
        self.assertEqual(o['pooled_closed']['iex']['entry_decisions'],92)
        self.assertEqual(o['pooled_closed']['sip']['groups']['quality_cohort']['prior_unavailable'],2392)

    def test_missing_legacy_diagnostic_unscored(self):
        a=fixture();a['feeds']['sip']['quality'].pop('entry_window_audit')
        o=r.review([a],['2026-12-22','2026-12-23'])
        self.assertEqual(o['sessions']['2026-12-22']['status'],'unavailable')
        self.assertEqual(o['missing_closed_sessions'],['2026-12-22','2026-12-23'])
        self.assertIsNone(o['pooled_closed'])

    def test_wrong_gate_and_native_counts_rejected(self):
        a=fixture(dia=True);auditrow(a)['groups']['quality_cohort']['only_dia_gap_native_pair_headroom']=27
        with self.assertRaises(ValueError):r.review([a],['2026-12-22'])
        a=fixture();auditrow(a)['proxies']['DIA']['matched_close_difference']=1
        with self.assertRaisesRegex(ValueError,'Benchmark pair'):r.review([a],['2026-12-22'])

    def test_sip_prior_not_relabeled(self):
        a=fixture()
        g=auditrow(a,'sip')['groups']['universe'];g['prior_unavailable']=0;g['strict_prequote_complete']=500
        g['missing_input_slots']={};g['sole_missing_input_slots']={}
        with self.assertRaisesRegex(ValueError,'SIP prior'):r.review([a],['2026-12-22'])

    def test_inconsistent_version_and_cohort_rejected(self):
        a=fixture();auditrow(a).pop('schema_version')
        with self.assertRaisesRegex(ValueError,'identity'):r.review([a],['2026-12-22'])
        a=fixture();b=deepcopy(a);b['quality_cohort']['symbols'][0]='Z'
        with self.assertRaisesRegex(ValueError,'cohort changed'):r.review([a,b],['2026-12-22'])

    def test_frozen_snapshot_identity_must_match(self):
        a=fixture();auditrow(a)['snapshot_id']='b'*64
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            r.review([a],['2026-12-22'])
        a=fixture();b=fixture(minutes=30)
        b['snapshot_id']='b'*64
        for feed in r.FEEDS:auditrow(b,feed)['snapshot_id']=b['snapshot_id']
        with self.assertRaisesRegex(ValueError,'snapshot changed'):
            r.review([a,b],['2026-12-22'])

    def test_generated_audit_matches_reviewer(self):
        import bot2_data_confidence as c
        from test_bot2_expansion import T,M,bar,frozen
        f=frozen();f['prior'].sort()
        names=set(f['volumes'])|set(c.PROXIES)
        m={s:{T+i*M:bar() for i in range(25)} for s in names}
        n={s:{T+i*M:bar(v=500) for i in range(0,25,5)} for s in names}
        m['DIA'].pop(T+24*M)
        report=fixture(day=T.date().isoformat(),dia=True)
        report['quality_cohort']['symbols']=c.cohort.rank(f)
        report['snapshot_id']=c.snapshot_id(f)
        for feed in r.FEEDS:
            report['feeds'][feed]['quality']['entry_window_audit']['data']=c.entry_window_audit(
                f,m,n,feed,T+24*M)
        result=r.review([report],[T.date().isoformat()])
        self.assertEqual(result['sessions'][T.date().isoformat()]['status'],'partial')
        self.assertEqual(result['sessions'][T.date().isoformat()]['feeds']['iex']['benchmark_windows']['only_dia_missing'],1)
