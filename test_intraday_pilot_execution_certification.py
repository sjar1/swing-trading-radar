import unittest
from intraday_pilot_execution_certification import assess

class PilotCertificationTests(unittest.TestCase):
    def test_no_submit_adapter_cannot_certify_real_order(self):
        result=assess()
        self.assertFalse(result["certified_for_single_order"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["broker_writes"],0)
        self.assertIn("broker_submission_adapter_implemented",result["blockers"])
        self.assertIn("verified_position_flatten_executor_implemented",result["blockers"])

    def test_timeout_and_duplicate_submission_are_blocked(self):
        checks=assess()["checks"]
        self.assertTrue(checks["protocol_records_before_network"])
        self.assertTrue(checks["safe_timeout_no_retry"])
        self.assertTrue(checks["ambiguous_submission_blocks_retry"])

if __name__=="__main__":
    unittest.main()
