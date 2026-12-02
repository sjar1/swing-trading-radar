import unittest
from swing_paper_evidence_validator import validate

class EvidenceValidatorTests(unittest.TestCase):
    def good(self):
        return {"status":"BLOCKED","blockers":["no_broker_snapshot_provided"],
                "blocker_count":1,"evidence_source":"no_snapshot",
                "orders_enabled":False,"execution_ready":False,
                "risk_certified":False,"live_broker_verified":False}
    def test_no_snapshot_must_have_blocker_even_without_strict_mode(self):
        r=self.good();r["blockers"]=["other"];r["blocker_count"]=1
        with self.assertRaises(ValueError): validate(r)
    def test_invalid_snapshot_requires_matching_blocker(self):
        r=self.good();r["evidence_source"]="invalid_snapshot"
        with self.assertRaises(ValueError): validate(r)
    def test_unknown_evidence_source_rejected(self):
        r=self.good();r["evidence_source"]="live_broker"
        with self.assertRaises(ValueError): validate(r)
    def test_negative_aggregate_count_rejected(self):
        r=self.good();r["options_position_count"]=-1
        with self.assertRaises(ValueError): validate(r)
    def test_boolean_aggregate_count_rejected(self):
        r=self.good();r["active_options_order_count"]=True
        with self.assertRaises(ValueError): validate(r)
    def test_invalid_stop_coverage_rejected(self):
        r=self.good();r["stop_coverage"]=[]
        with self.assertRaises(ValueError): validate(r)
    def test_empty_blockers_with_no_snapshot_rejected(self):
        r=self.good();r.update(status="EVIDENCE_COMPLETE_NOT_AUTHORIZED",blockers=[],blocker_count=0)
        with self.assertRaises(ValueError): validate(r)
    def test_valid_invalid_snapshot_blocked(self):
        r=self.good();r.update(evidence_source="invalid_snapshot",blockers=["invalid_snapshot"])
        self.assertTrue(validate(r))
    def test_valid_blocked_report(self):
        self.assertTrue(validate(self.good(), True))
    def test_nonobject_rejected(self):
        with self.assertRaises(ValueError): validate(None)
    def test_execution_enabled_rejected(self):
        r=self.good();r["orders_enabled"]=True
        with self.assertRaises(ValueError): validate(r)
    def test_missing_safety_flag_rejected(self):
        r=self.good();del r["risk_certified"]
        with self.assertRaises(ValueError): validate(r)
    def test_blocker_count_mismatch_rejected(self):
        r=self.good();r["blocker_count"]=0
        with self.assertRaises(ValueError): validate(r)
    def test_duplicate_blockers_rejected(self):
        r=self.good();r["blockers"]*=2;r["blocker_count"]=2
        with self.assertRaises(ValueError): validate(r)
    def test_unblocked_status_with_blockers_rejected(self):
        r=self.good();r["status"]="EVIDENCE_COMPLETE_NOT_AUTHORIZED"
        with self.assertRaises(ValueError): validate(r)
    def test_missing_snapshot_evidence_rejected(self):
        r=self.good();r["evidence_source"]="offline_snapshot"
        with self.assertRaises(ValueError): validate(r, True)
    def test_valid_complete_but_unauthorized(self):
        r=self.good();r.update(status="EVIDENCE_COMPLETE_NOT_AUTHORIZED",blockers=[],blocker_count=0,evidence_source="offline_snapshot")
        self.assertTrue(validate(r))
    def test_unknown_status_rejected(self):
        r=self.good();r["status"]="READY"
        with self.assertRaises(ValueError): validate(r)

if __name__=="__main__":
    unittest.main()
