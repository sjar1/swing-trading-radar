import unittest
from unittest.mock import patch
from intraday_end_to_end_paper_certification_audit import audit,current_status,SCENARIOS,EndToEndCertificationBlocked
from intraday_paper_integration_readiness import REQUIRED_EVIDENCE
def run(components=None,scenarios=None):
    return audit(component_evidence={k:False for k in REQUIRED_EVIDENCE} if components is None else components,
                 scenario_results={k:False for k in SCENARIOS} if scenarios is None else scenarios)
class EndToEndPaperCertificationTests(unittest.TestCase):
    def test_default_blocked(self):self.assertFalse(current_status()["certified_for_single_order"])
    def test_all_false_counts(self):self.assertEqual(run()["scenario_checks_passed"],0)
    def test_all_true_still_blocked(self):
        r=run({k:True for k in REQUIRED_EVIDENCE},{k:True for k in SCENARIOS})
        self.assertFalse(r["certified_for_single_order"])
        self.assertFalse(r["production_execution_gate_open"])
    def test_missing_component(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(components={})
    def test_missing_scenario(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(scenarios={})
    def test_extra_component(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(components={**{k:False for k in REQUIRED_EVIDENCE},"bypass":True})
    def test_extra_scenario(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(scenarios={**{k:False for k in SCENARIOS},"bypass":True})
    def test_component_type(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(components={k:(1 if k==REQUIRED_EVIDENCE[0] else False) for k in REQUIRED_EVIDENCE})
    def test_scenario_type(self):
        with self.assertRaises(EndToEndCertificationBlocked):run(scenarios={k:(None if k==SCENARIOS[0] else False) for k in SCENARIOS})
    def test_component_blocker(self):self.assertIn("component:"+REQUIRED_EVIDENCE[0],run()["blockers"])
    def test_scenario_blocker(self):self.assertIn("scenario:"+SCENARIOS[0],run()["blockers"])
    def test_production_blocker(self):self.assertTrue(any(x.startswith("production:") for x in run()["blockers"]))
    def test_no_broker_writes(self):self.assertEqual(run()["broker_writes"],0)
    def test_no_database_writes(self):self.assertEqual(run()["database_writes"],0)
    def test_no_auto_trading(self):self.assertFalse(run()["automatic_trading_enabled"])
    def test_no_live_paper_claim(self):self.assertFalse(run()["live_paper_rehearsal_verified"])
    def test_no_exit_claim(self):self.assertFalse(run()["broker_protective_exit_executed"])
    def test_all_scenarios_count(self):self.assertEqual(run(scenarios={k:True for k in SCENARIOS})["scenario_checks_passed"],len(SCENARIOS))
    def test_all_components_count(self):self.assertEqual(run(components={k:True for k in REQUIRED_EVIDENCE})["component_checks_passed"],len(REQUIRED_EVIDENCE))
    def test_mock_certification_no_override(self):
        with patch("intraday_end_to_end_paper_certification_audit.assess",return_value={"blockers":[]}):
            r=run({k:True for k in REQUIRED_EVIDENCE},{k:True for k in SCENARIOS})
        self.assertFalse(r["certified_for_single_order"])
if __name__=="__main__":unittest.main()
