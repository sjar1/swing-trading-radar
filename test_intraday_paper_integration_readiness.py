"""Offline tests for non-bypassable PAPER integration readiness gate."""
import unittest
from unittest.mock import patch
from intraday_paper_integration_readiness import review,current_status,REQUIRED_EVIDENCE,IntegrationReadinessBlocked

class IntegrationReadinessTests(unittest.TestCase):
    def test_current_status_blocked(self):
        result=current_status()
        self.assertFalse(result["certified_for_single_order"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["broker_writes"],0)
    def test_all_evidence_flags_cannot_override_real_certification(self):
        result=review({name:True for name in REQUIRED_EVIDENCE})
        self.assertTrue(result["component_evidence_complete"])
        self.assertFalse(result["certified_for_single_order"])
        self.assertTrue(any(x.startswith("certification:") for x in result["blockers"]))
    def test_missing_exclusivity_blocks(self):
        flags={name:True for name in REQUIRED_EVIDENCE}
        flags["account_exclusive_use_verified"]=False
        self.assertIn("account_exclusive_use_verified",review(flags)["blockers"])
    def test_missing_fill_history_blocks(self):
        flags={name:True for name in REQUIRED_EVIDENCE}
        flags["complete_fill_attribution"]=False
        self.assertIn("complete_fill_attribution",review(flags)["blockers"])
    def test_missing_exit_executor_blocks(self):
        flags={name:True for name in REQUIRED_EVIDENCE}
        flags["executable_cancel_and_close_recovery_verified"]=False
        self.assertIn("executable_cancel_and_close_recovery_verified",review(flags)["blockers"])
    def test_unexpected_key_rejected(self):
        with self.assertRaises(IntegrationReadinessBlocked):
            review({**{name:False for name in REQUIRED_EVIDENCE},"override":True})
    def test_missing_key_rejected(self):
        with self.assertRaises(IntegrationReadinessBlocked):
            review({})
    def test_nonboolean_rejected(self):
        flags={name:False for name in REQUIRED_EVIDENCE}
        flags["account_identity_verified"]=1
        with self.assertRaises(IntegrationReadinessBlocked):
            review(flags)
    def test_invalid_input_rejected(self):
        with self.assertRaises(IntegrationReadinessBlocked):
            review(None)
    def test_never_writes_even_with_fake_certification(self):
        with patch("intraday_paper_integration_readiness.assess",return_value={"blockers":[]}):
            result=review({name:True for name in REQUIRED_EVIDENCE})
        self.assertFalse(result["certified_for_single_order"])
        self.assertFalse(result["authorization_override_allowed"])
        self.assertEqual(result["database_writes"],0)
if __name__=="__main__":unittest.main()
