import json
import unittest
from datetime import timedelta
from unittest.mock import Mock
from bot2_moomoo_appkey import PilotError
from bot2_moomoo_pilot_run import OPEN, CLOSE, REFERENCE, REQUEST_NAMES, collect, quota_receipt


def perms():
    return {'ret_code':0,'data':{'open_api_granted':True,'uid':'private-id','quotas':{'sub_limit':300,'history_kline_limit':300},'markets':[{'market':'US','items':[{'key':'us_stock','category':'stock','level':'LV3'}]}]}}

def quota(history=False):
    d={'total':300,'used':4,'remaining':296,'private':'do-not-retain'}
    if history:d.update(pool='standard',reserved=1,available=295,details=[{'target_id':'private-symbol-id'}])
    return {'ret_code':0,'data':d}

def responses(name):
    if name=='permissions':return perms()
    if name=='history_quota':return quota(True)
    if name=='subscription_quota':return quota()
    if name=='benchmarks':return {'ret_code':0,'data':{'snapshot_list':[]}}
    return {'ret_code':0,'data':{'volume_precision':0,'section_list':[],'private':'never-persist'}}

class TestPilotRunner(unittest.TestCase):
    def test_complete_eight_and_aggregate_only(self):
        client=Mock();client.read.side_effect=responses
        t=REFERENCE+timedelta(minutes=11,seconds=12);r=collect(client,now=lambda:t)
        self.assertEqual(r['status'],'completed_diagnostic_only');self.assertEqual(tuple(r['attempted']),REQUEST_NAMES)
        self.assertEqual(r['expected_minutes'],286);self.assertEqual(r['window'],'partial')
        self.assertEqual(r['minute']['DIA']['retrospective_reference_window']['open_label']['expected'],275)
        self.assertEqual(r['minute']['DIA']['pilot_window']['open_label']['valid'],0)
        self.assertFalse(r['admitted_for_execution']);self.assertEqual(r['orders_submitted'],0)
        self.assertNotIn('private-id',json.dumps(r));self.assertNotIn('private-symbol-id',json.dumps(r));self.assertNotIn('never-persist',json.dumps(r))
    def test_closed_snapshot_is_not_live(self):
        client=Mock();client.read.side_effect=responses
        r=collect(client,now=lambda:CLOSE+timedelta(minutes=40));self.assertEqual(r['window'],'closed');self.assertEqual(r['expected_minutes'],390)
        self.assertEqual(r['benchmarks']['independently_timed_bbo'],0)
    def test_wrong_session_and_before_open_block(self):
        for t in (OPEN-timedelta(minutes=1),OPEN+timedelta(days=1)):
            c=Mock();r=collect(c,now=lambda:t);self.assertEqual(r['status'],'outside_fixed_pilot_session');c.read.assert_not_called()
    def test_entitlement_missing_stops_at_one(self):
        c=Mock();p=perms();p['data']['markets']=[];c.read.return_value=p
        r=collect(c,now=lambda:REFERENCE);self.assertEqual(r['status'],'us_stock_entitlement_unverified');c.read.assert_called_once_with('permissions')
    def test_quota_identity_inconsistency_stops(self):
        c=Mock();p=quota(True);p['data']['available']=299;c.read.side_effect=[perms(),p]
        r=collect(c,now=lambda:REFERENCE);self.assertEqual(r['status'],'quota_unverified');self.assertEqual(c.read.call_count,2)
    def test_quota_fields_safe_and_booleans_rejected(self):
        r=quota_receipt(quota(True),True);self.assertEqual(r,{'status':'verified','total':300,'used':4,'remaining':296,'reserved':1,'available':295})
        q=quota();q['data']['used']=True;self.assertEqual(quota_receipt(q)['status'],'unverified')
    def test_fail_closed_and_sanitized(self):
        c=Mock();c.read.side_effect=[perms(),PilotError('SECRET_RAW_ERROR')]
        r=collect(c,now=lambda:REFERENCE);self.assertEqual(r['attempted'],['permissions','history_quota']);self.assertEqual(r['reason'],'internal_or_invalid_receipt');self.assertNotIn('SECRET',json.dumps(r))
        c=Mock();c.read.side_effect=PilotError('http_429');r=collect(c,now=lambda:REFERENCE);self.assertEqual(r['reason'],'http_429');self.assertEqual(c.read.call_count,1)
    def test_earlier_cutoff_never_fabricated(self):
        c=Mock();c.read.side_effect=responses;r=collect(c,now=lambda:OPEN+timedelta(minutes=12))
        self.assertNotIn('retrospective_reference_window',r['minute']['DIA']);self.assertEqual(r['expected_minutes'],12)

if __name__=='__main__':unittest.main()
