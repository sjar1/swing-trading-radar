import unittest
from intraday_launch_readiness import assess, ReadinessEvidenceError, REQUIRED

def sample():
    return {**{key: False for key in REQUIRED}, "execution_enabled": False, "entry_permitted": False,
            "broker_writes": 0, "database_writes": 0}

class ReadinessTests(unittest.TestCase):
    def test_missing_evidence_fails_closed(self):
        with self.assertRaises(ReadinessEvidenceError): assess({})
    def test_partial_evidence_reports_blockers(self):
        e = sample()
        e["account_identity_verified"] = True
        e["bounded_history_covered"] = True
        result = assess(e)
        self.assertIn("persisted_heartbeat_verified", result["remaining_blockers"])
        self.assertFalse(result["execution_enabled"])
    def test_even_all_evidence_never_authorizes(self):
        e = sample()
        e.update({key: True for key in REQUIRED})
        result = assess(e)
        self.assertTrue(result["all_evidence_present"])
        self.assertFalse(result["entry_permitted"])
        self.assertFalse(result["single_order_pilot_authorized"])
    def test_unsafe_flags_rejected(self):
        for key, value in (("execution_enabled", True), ("entry_permitted", True),
                           ("broker_writes", 1), ("database_writes", 1)):
            e = sample()
            e[key] = value
            with self.assertRaises(ReadinessEvidenceError): assess(e)
    def test_invalid_types_rejected(self):
        for key, value in (("account_identity_verified", 1), ("broker_writes", False)):
            e = sample()
            e[key] = value
            with self.assertRaises(ReadinessEvidenceError): assess(e)

if __name__ == "__main__":
    unittest.main()
