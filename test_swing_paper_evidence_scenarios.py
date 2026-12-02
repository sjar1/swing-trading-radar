import unittest
from swing_paper_evidence_scenarios import run_matrix, scenarios, format_summary
from swing_paper_consolidated_evidence import build_report
from swing_paper_evidence_validator import validate

class ScenarioMatrixTests(unittest.TestCase):
    def test_all_scenarios_pass(self):
        result=run_matrix()
        self.assertEqual(len(result["scenarios"]),10)
        self.assertEqual(result["scenario_count"],10)
        self.assertEqual(result["passed_count"],10)
        self.assertTrue(all(x["passed"] for x in result["scenarios"]))
        self.assertFalse(result["orders_enabled"])
        self.assertFalse(result["live_broker_verified"])
    def test_summary_is_aggregate_only_and_disclaims_broker_verification(self):
        summary=format_summary(run_matrix())
        self.assertIn("Scenarios passed:** 10/10", summary)
        self.assertIn("**Broker verification:** No", summary)
        self.assertIn("**Orders enabled:** No", summary)
        self.assertIn("short_option_position", summary)
        self.assertNotIn("SYNTHOPT", summary)
        self.assertNotIn("synthetic-1", summary)
    def test_scenario_names_unique(self):
        names=[name for name,_,_,_ in scenarios()]
        self.assertEqual(len(names),len(set(names)))
    def test_new_order_and_option_risks_are_blocked(self):
        expected={"short_option_position","option_allocation_over_limit",
                  "pending_replace_order","unpriced_buy_order"}
        for name,snapshot,_,blockers in scenarios():
            if name in expected:
                with self.subTest(name=name):
                    report=build_report(snapshot)
                    self.assertEqual(report["status"],"BLOCKED")
                    self.assertTrue(blockers.issubset(set(report["blockers"])))
        self.assertTrue(expected.issubset({name for name,_,_,_ in scenarios()}))
    def test_each_scenario_is_unauthorized(self):
        for name,snapshot,_,_ in scenarios():
            with self.subTest(name=name):
                report=build_report(snapshot)
                self.assertTrue(validate(report))
                self.assertIs(report["orders_enabled"],False)
                self.assertIs(report["execution_ready"],False)
                self.assertIs(report["risk_certified"],False)
                self.assertIs(report["live_broker_verified"],False)

if __name__=="__main__":
    unittest.main()
