import unittest
from datetime import datetime, timezone
from short_hold_exit_planner import plan

class ShortHoldExitPlannerTests(unittest.TestCase):
    def snapshot(self, entry=None):
        return {
            "generated_at": "2026-12-02T20:00:00+00:00",
            "equity": 5000,
            "positions": [{"ticker": "TEST", "shares": "12", "entry": 10, "market_value": 120}],
            "protective_coverage": [{"ticker": "TEST", "suggested_stop": 9, "protective_order_visible": True}],
            "entry_metadata_summary": ({"TEST": {"status": "filled", "entry_filled_at": entry,
                                  "original_stop": 9, "original_3r_target": 13}} if entry else {}),
        }

    def test_unknown_entry_date_never_exit(self):
        row = plan(self.snapshot(), datetime(2026, 12, 9, tzinfo=timezone.utc))["positions"][0]
        self.assertEqual(row["status"], "UNKNOWN_ENTRY_DATE_NO_EXIT")
        self.assertFalse(row["order_submitted"])
        self.assertFalse(row["order_cancelled"])

    def test_short_hold_window_is_review_only(self):
        result = plan(self.snapshot("2026-11-30T15:00:00+00:00"),
                      datetime(2026, 12, 3, tzinfo=timezone.utc))
        self.assertEqual(result["positions"][0]["status"], "REVIEW_2_TO_6_SESSIONS")
        self.assertEqual(result["orders_submitted"], 0)
        self.assertEqual(result["orders_cancelled"], 0)

    def test_seven_sessions_is_review_only(self):
        result = plan(self.snapshot("2026-11-30T15:00:00+00:00"),
                      datetime(2026, 12, 9, tzinfo=timezone.utc))
        self.assertEqual(result["positions"][0]["status"], "REVIEW_7_PLUS_SESSIONS")
        self.assertTrue(result["positions"][0]["broker_reconciliation_required"])

if __name__ == "__main__":
    unittest.main()
