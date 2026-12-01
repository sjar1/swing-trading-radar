import unittest
from intraday_paper_evidence_report import review, DiagnosticEvidenceError

def good():
    return {
        "mode": "PAPER_READ_ONLY", "status": "window_observed",
        "account_identity_verified": True, "window_exhausted": True,
        "account_history_complete": False, "position_attribution_certified": False,
        "dedicated_account_proven": False, "reconciliation_heartbeat_healthy": False,
        "restart_clear": False, "entry_permitted": False,
        "execution_enabled": False, "activity_count": 0, "order_count": 0,
        "position_count": 0, "open_order_count": 0, "broker_writes": 0,
        "restart_blockers": ["history_not_certified", "attribution_not_certified"],
    }

class EvidenceReportTests(unittest.TestCase):
    def test_success_still_blocks_execution(self):
        result = review(good())
        self.assertFalse(result["single_order_pilot_certified"])
        self.assertFalse(result["execution_enabled"])
        self.assertIn("history_not_certified", result["remaining_evidence_gaps"])
        self.assertIn("attribution_not_certified", result["remaining_evidence_gaps"])
        self.assertIn("dedicated_use_not_proven", result["remaining_evidence_gaps"])
    def test_rejects_broker_write(self):
        snapshot = good()
        snapshot["broker_writes"] = 1
        with self.assertRaises(DiagnosticEvidenceError):
            review(snapshot)
    def test_rejects_missing_fields(self):
        snapshot = good()
        del snapshot["account_identity_verified"]
        with self.assertRaises(DiagnosticEvidenceError):
            review(snapshot)
    def test_rejects_unsafe_execution_flags(self):
        for flag in ("entry_permitted", "execution_enabled"):
            snapshot = good()
            snapshot[flag] = True
            with self.assertRaises(DiagnosticEvidenceError):
                review(snapshot)
    def test_rejects_non_read_only(self):
        snapshot = good()
        snapshot["mode"] = "PAPER_EXECUTION"
        with self.assertRaises(DiagnosticEvidenceError):
            review(snapshot)
    def test_conflicts_visible(self):
        snapshot = good()
        snapshot["open_order_count"] = 1
        snapshot["position_count"] = 1
        result = review(snapshot)
        self.assertIn("open_orders_require_reconciliation", result["remaining_evidence_gaps"])
        self.assertIn("positions_require_reconciliation", result["remaining_evidence_gaps"])
    def test_no_sensitive_payload_passthrough(self):
        snapshot = good()
        snapshot["account_id"] = "secret"
        snapshot["order_ids"] = ["secret-123"]
        output = str(review(snapshot))
        self.assertNotIn("secret", output)
    def test_contradictory_restart_rejected(self):
        snapshot = good()
        snapshot["restart_clear"] = True
        with self.assertRaises(DiagnosticEvidenceError):
            review(snapshot)

if __name__ == "__main__":
    unittest.main()
