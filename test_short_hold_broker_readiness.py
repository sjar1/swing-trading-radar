import unittest
from short_hold_broker_readiness import audit

class ReadinessTests(unittest.TestCase):
    def test_summary_never_claims_verified_stop(self):
        snapshot = {"generated_at": "2026-12-02T20:00:00Z",
                    "positions": [{"ticker": "ABC", "shares": "10"}],
                    "entry_metadata_summary": {"ABC": {"status": "filled", "entry_filled_at": "2026-12-01T20:00:00Z"}},
                    "protective_coverage": [{"ticker": "ABC", "protective_order_visible": True}],
                    "bracket_relationship_audit": [{"ticker": "ABC", "held_bracket_stop_verified": True}]}
        result = audit(snapshot)
        self.assertFalse(result["reconciliation_authorized"])
        self.assertFalse(result["positions"][0]["protective_stop_verified"])
        self.assertIn("full_broker_order_history_not_present", result["positions"][0]["reasons"])
        self.assertFalse(result["automatic_time_based_selling_enabled"])
    def test_missing_coverage_flags(self):
        result = audit({"positions": [{"ticker": "ABC"}]})
        self.assertIn("protective_stop_not_visible_in_summary", result["positions"][0]["reasons"])
        self.assertIn("bracket_linkage_not_verified_in_summary", result["positions"][0]["reasons"])

if __name__ == "__main__":
    unittest.main()
