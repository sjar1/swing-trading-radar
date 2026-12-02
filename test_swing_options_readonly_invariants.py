"""Offline invariants for the consolidated options audit and workflow."""
import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parent

class TestReadOnlyInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit=(ROOT/"swing_options_bundled_audit.py").read_text()
        cls.workflow=(ROOT/".github/workflows/swing-options-planning-audit.yml").read_text()
    def test_explicit_paper_order_gate(self):
        self.assertIn('os.getenv("ALPACA_PAPER_ORDERS") != "0"',self.audit)
    def test_explicit_intraday_order_gate(self):
        self.assertIn('os.getenv("INTRADAY_PAPER_ORDERS") != "0"',self.audit)
    def test_workflow_paper_order_off(self):
        self.assertIn("ALPACA_PAPER_ORDERS: '0'",self.workflow)
    def test_workflow_intraday_order_off(self):
        self.assertIn("INTRADAY_PAPER_ORDERS: '0'",self.workflow)
    def test_workflow_read_only_permissions(self):
        self.assertIn("contents: read",self.workflow)
    def test_workflow_is_manual_only(self):
        self.assertIn("workflow_dispatch:",self.workflow)
        self.assertNotIn("\n  schedule:",self.workflow)
    def test_audit_never_calls_order_post(self):
        self.assertNotIn("requests.post(",self.audit)
        self.assertNotIn("urlopen(Request(",self.audit)
    def test_risk_gate_runs_before_output(self):
        self.assertLess(self.audit.index("result.update(risk_gate_summary(result))"),self.audit.index("print(json.dumps(result, sort_keys=True))"))

if __name__=="__main__":unittest.main()
