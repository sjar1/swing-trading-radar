import unittest

from swing_paper_evidence_scenarios import run_matrix
from swing_paper_scenario_evidence_validator import validate_scenario_evidence


class ScenarioArtifactValidatorTests(unittest.TestCase):
    def setUp(self):
        self.report = run_matrix()

    def test_generated_artifact_passes(self):
        self.assertTrue(validate_scenario_evidence(self.report))

    def test_rejects_unexpected_top_level_account_data(self):
        self.report["account"] = {"id": "synthetic-secret"}
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_unexpected_top_level_snapshot(self):
        self.report["snapshot"] = {"positions": []}
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_reordered_missing_snapshot_scenario(self):
        self.report["scenarios"][0], self.report["scenarios"][1] = (
            self.report["scenarios"][1], self.report["scenarios"][0]
        )
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_missing_scenario(self):
        self.report["scenarios"].pop()
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_duplicate_scenario(self):
        self.report["scenarios"][1]["scenario"] = self.report["scenarios"][0]["scenario"]
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_false_pass_counts(self):
        self.report["passed_count"] -= 1
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_enabled_orders(self):
        self.report["orders_enabled"] = True
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_broker_verification_claim(self):
        self.report["live_broker_verified"] = True
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_symbol_leakage(self):
        self.report["scenarios"][0]["symbol"] = "SYNTHOPT"
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_unblocked_risk_scenario(self):
        self.report["scenarios"][0]["status"] = "EVIDENCE_COMPLETE_NOT_AUTHORIZED"
        self.report["scenarios"][0]["blocker_count"] = 0
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)

    def test_rejects_boolean_counts(self):
        self.report["scenarios"][0]["blocker_count"] = True
        with self.assertRaises(ValueError):
            validate_scenario_evidence(self.report)


if __name__ == "__main__":
    unittest.main()
