import copy
import hashlib
import io
import json
import unittest
import zipfile
from bot2_dia_quote_receipt_review import review,verify_archive


def sample():
    return dict(planned_anchors=4,planned_decisions=2,endpoint_status={'fresh':4,'unobserved':0},
        pair_status={'separated':2},raw_values_retained=False,orders_submitted=0,session='2026-12-30',
        status='completed_quote_diagnostic',request_count=4,diagnostic_only=True,
        reference_agreement=None,execution_admitted=False)

def archive(summary,member='summary.json'):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:z.writestr(member,json.dumps(summary) if isinstance(summary,dict) else summary)
    raw=buf.getvalue()
    return raw,dict(expected_size=len(raw),expected_sha256='sha256:'+hashlib.sha256(raw).hexdigest())

class ReceiptReviewTests(unittest.TestCase):
    def test_complete_not_reference_validation(self):
        r=review(sample());self.assertEqual(r['verdict'],'all_pairs_separated');self.assertFalse(r['trading_ready']);self.assertEqual(r['reference_unknown_pairs'],2)
    def test_overlap_unknown(self):
        s=sample();s['pair_status']={'overlap_unknown':2};self.assertEqual(review(s)['verdict'],'no_direction_support')
    def test_missing_pair(self):
        s=sample();s.update(endpoint_status={'fresh':2,'late_or_stale':2},pair_status={'separated':1,'missing_pair':1});self.assertEqual(review(s)['separated_pairs'],1)
    def test_halt(self):
        s=sample();s.update(endpoint_status={'access_or_throttle_stop':1,'not_requested_halted':3},pair_status={'missing_pair':2},request_count=1);self.assertEqual(review(s)['requests'],1)
    def test_missed_no_requests(self):
        s=sample();s.update(endpoint_status={'missed_window':4},pair_status={'missing_pair':2},request_count=0);self.assertEqual(review(s)['fresh_endpoints'],0)
    def test_bad_counts(self):
        for change in ({'endpoint_status':{'fresh':3,'unobserved':1}}, {'pair_status':{'separated':1}}, {'pair_status':{'missing_pair':2}}, {'request_count':5}, {'request_count':3}, {'endpoint_status':{'fresh':True,'unavailable':3}}, {'endpoint_status':{'not_requested_halted':4},'request_count':0,'pair_status':{'missing_pair':2}}):
            with self.subTest(change=change),self.assertRaises(ValueError):review(dict(sample(),**change))
    def test_bad_schema_or_safety(self):
        for change in ({'session':'2026-12-31'},{'orders_submitted':False},{'orders_submitted':1},{'reference_agreement':True},{'raw_values_retained':True},{'price':5},{'execution_admitted':True}):
            with self.subTest(change=change),self.assertRaises(ValueError):review(dict(sample(),**change))
    def test_verified_zip(self):
        raw,meta=archive(sample());self.assertEqual(verify_archive(raw,**meta)['fresh_endpoints'],4)
    def test_bad_zip_digest_or_size_or_member(self):
        raw,meta=archive(sample());
        for bad in (dict(meta,expected_size=len(raw)-1),dict(meta,expected_sha256='0'*64)):
            with self.assertRaises(ValueError):verify_archive(raw,**bad)
        raw,meta=archive(sample(),'other.json')
        with self.assertRaises(ValueError):verify_archive(raw,**meta)
    def test_duplicate_json_fields(self):
        raw,meta=archive('{"session":"a","session":"b"}')
        with self.assertRaises(ValueError):verify_archive(raw,**meta)
