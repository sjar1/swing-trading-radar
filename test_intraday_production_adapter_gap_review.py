import unittest
from unittest.mock import patch
from intraday_production_adapter_gap_review import review,AdapterReadinessBlocked,IMPLEMENTATION
from intraday_paper_integration_readiness import REQUIRED_EVIDENCE
from intraday_end_to_end_paper_certification_audit import SCENARIOS
class ProductionAdapterGapTests(unittest.TestCase):
    def test_four_implementation_items(self):self.assertEqual(len(review()["implementation_gaps"]),4)
    def test_default_not_authorized(self):self.assertFalse(review()["single_paper_order_authorized"])
    def test_no_execution(self):self.assertFalse(review()["execution_enabled"])
    def test_no_automatic_trading(self):self.assertFalse(review()["automatic_trading_enabled"])
    def test_no_broker_writes(self):self.assertEqual(review()["broker_writes"],0)
    def test_no_database_writes(self):self.assertEqual(review()["database_writes"],0)
    def test_all_evidence_true_still_blocked(self):
        r=review(component_evidence={k:True for k in REQUIRED_EVIDENCE},
                 scenario_results={k:True for k in SCENARIOS})
        self.assertFalse(r["production_execution_gate_open"])
    def test_missing_components_listed(self):self.assertEqual(len(review()["missing_component_evidence"]),len(REQUIRED_EVIDENCE))
    def test_missing_scenarios_listed(self):self.assertEqual(len(review()["unverified_scenarios"]),len(SCENARIOS))
    def test_component_matrix_partial(self):
        r=review(component_evidence={k:k==REQUIRED_EVIDENCE[0] for k in REQUIRED_EVIDENCE})
        self.assertEqual(len(r["missing_component_evidence"]),len(REQUIRED_EVIDENCE)-1)
    def test_scenario_matrix_partial(self):
        r=review(scenario_results={k:k==SCENARIOS[0] for k in SCENARIOS})
        self.assertEqual(len(r["unverified_scenarios"]),len(SCENARIOS)-1)
    def test_component_missing_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(component_evidence={})
    def test_scenario_missing_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(scenario_results={})
    def test_component_integer_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(component_evidence={k:1 for k in REQUIRED_EVIDENCE})
    def test_scenario_integer_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(scenario_results={k:1 for k in SCENARIOS})
    def test_component_extra_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(component_evidence={**{k:False for k in REQUIRED_EVIDENCE},"bypass":True})
    def test_scenario_extra_rejected(self):
        with self.assertRaises(AdapterReadinessBlocked):review(scenario_results={**{k:False for k in SCENARIOS},"bypass":True})
    def test_unknown_blocker_rejected(self):
        with patch("intraday_production_adapter_gap_review.assess",return_value={"checks":{},"blockers":["unknown"]}):
            with self.assertRaises(AdapterReadinessBlocked):review()
    def test_invalid_gate_rejected(self):
        with patch("intraday_production_adapter_gap_review.assess",return_value={}):
            with self.assertRaises(AdapterReadinessBlocked):review()
    def test_mock_all_green_still_blocked(self):
        with patch("intraday_production_adapter_gap_review.assess",return_value={"checks":{k:True for k in IMPLEMENTATION},"blockers":[]}):
            self.assertFalse(review()["single_paper_order_authorized"])
if __name__=="__main__":unittest.main()
