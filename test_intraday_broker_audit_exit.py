"""Offline checks that a read-only reconciliation never appears green with blockers."""
import unittest
from intraday_broker_db_audit import audit_exit_code, compare

class AuditExitTests(unittest.TestCase):
    def test_missing_durable_session_fails_workflow(self):
        finding=compare(None,[],[],[])
        self.assertIn("durable_session_missing",finding["problems"])
        self.assertEqual(audit_exit_code(finding),3)

    def test_unblocked_session_fails_workflow(self):
        finding=compare((False,),[],[],[])
        self.assertIn("durable_session_unexpectedly_unblocked",finding["problems"])
        self.assertEqual(audit_exit_code(finding),3)

    def test_missing_order_acknowledgement_fails(self):
        finding=compare((False,),[("intraday-a","submitted")],[],[])
        self.assertEqual(audit_exit_code(finding),3)

    def test_consistent_flat_read_only_snapshot_can_complete(self):
        finding=compare((True,),[],[],[])
        self.assertEqual(finding["problems"],[])
        self.assertFalse(finding["safe_to_trade"])
        self.assertFalse(finding["execution_enabled"])
        self.assertEqual(audit_exit_code(finding),0)

    def test_invalid_result_fails_closed(self):
        self.assertEqual(audit_exit_code(None),3)
        self.assertEqual(audit_exit_code({"problems":None}),3)

if __name__=="__main__":
    unittest.main()
