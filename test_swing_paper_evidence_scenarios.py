import unittest
from swing_paper_evidence_scenarios import run_matrix, scenarios
from swing_paper_consolidated_evidence import build_report
from swing_paper_evidence_validator import validate

class ScenarioMatrixTests(unittest.TestCase):
    def test_all_scenarios_pass(self):
        result=run_matrix()
        self.assertEqual(len(result["scenarios"]),6)
        self.assertTrue(all(x["passed"] for x in result["scenarios"]))
        self.assertFalse(result["orders_enabled"])
        self.assertFalse(result["live_broker_verified"])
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
