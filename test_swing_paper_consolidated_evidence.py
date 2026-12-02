import unittest
from swing_paper_consolidated_evidence import build_report
from swing_paper_evidence_validator import validate

class ConsolidatedEvidenceTests(unittest.TestCase):
    def test_report_and_validator_contract_for_no_snapshot(self):
        self.assertTrue(validate(build_report({}), require_no_snapshot=True))
    def test_report_and_validator_contract_for_verified_offline_snapshot(self):
        snapshot={"account":{"equity":"10000"},"positions":[],"orders":[],
                  "evidence":{"inventory_complete":True,"nested_orders_verified":True,
                              "price_units_verified":True,"exit_protection_verified":True}}
        self.assertTrue(validate(build_report(snapshot)))
    def test_report_and_validator_contract_for_invalid_snapshot(self):
        self.assertTrue(validate(build_report(None)))
    def test_invalid_snapshot_has_explicit_provenance(self):
        report = build_report(None)
        self.assertEqual(report["evidence_source"], "invalid_snapshot")
        self.assertFalse(report["risk_certified"])
        self.assertFalse(report["live_broker_verified"])
        self.assertFalse(report["orders_enabled"])
    def test_invalid_snapshot_has_count(self):
        report=build_report(None)
        self.assertEqual(report["blocker_count"],1)
    def test_offline_evidence_never_certifies_live_broker(self):
        data={"account":{"equity":"10000"},"positions":[],"orders":[],
              "evidence":{"inventory_complete":True,"nested_orders_verified":True,
                          "price_units_verified":True,"exit_protection_verified":True}}
        report=build_report(data)
        self.assertFalse(report["live_broker_verified"])
        self.assertFalse(report["risk_certified"])
        self.assertEqual(report["evidence_source"],"offline_snapshot")
    def test_no_snapshot_explicitly_blocks_live_certification(self):
        report = build_report({})
        self.assertEqual(report["evidence_source"], "no_snapshot")
        self.assertIn("no_broker_snapshot_provided", report["blockers"])
        self.assertFalse(report["live_broker_verified"])
        self.assertFalse(report["risk_certified"])
        self.assertFalse(report["orders_enabled"])
    def test_missing_snapshot_blocks(self):
        self.assertEqual(build_report({})["status"], "BLOCKED")
    def test_invalid_snapshot_blocks(self):
        self.assertFalse(build_report(None)["execution_ready"])
    def test_verified_empty_snapshot_is_not_authorization(self):
        data={"account":{"equity":"10000"},"positions":[],"orders":[],
              "evidence":{"inventory_complete":True,"nested_orders_verified":True,
                          "price_units_verified":True,"exit_protection_verified":True}}
        report=build_report(data)
        self.assertEqual(report["status"],"EVIDENCE_COMPLETE_NOT_AUTHORIZED")
        self.assertFalse(report["orders_enabled"])
    def test_uncovered_position_blocks(self):
        data={"account":{"equity":"10000"},
              "positions":[{"asset_class":"us_equity","symbol":"F","qty":"10"}],
              "orders":[],
              "evidence":{"inventory_complete":True,"nested_orders_verified":True,
                          "price_units_verified":True,"exit_protection_verified":True}}
        report=build_report(data)
        self.assertIn("stop_coverage_gap",report["blockers"])
        self.assertEqual(report["status"],"BLOCKED")
    def test_canceled_stop_blocks(self):
        data={"account":{"equity":"10000"},
              "positions":[{"asset_class":"us_equity","symbol":"F","qty":"10"}],
              "orders":[{"id":"1","asset_class":"us_equity","symbol":"F","status":"canceled",
                         "side":"sell","type":"stop","qty":"10","filled_qty":"0"}],
              "evidence":{"inventory_complete":True,"nested_orders_verified":True,
                          "price_units_verified":True,"exit_protection_verified":True}}
        self.assertIn("stop_coverage_gap",build_report(data)["blockers"])

if __name__=="__main__":
    unittest.main()
