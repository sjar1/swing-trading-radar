"""Offline safety regression: credential mixing and known write-capable workflows."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parent
def read(p):return (ROOT/p).read_text()
class WorkflowBoundaries(unittest.TestCase):
 def test_original_scheduled_workflow_uses_original_account_only(self):
  s=read(".github/workflows/intraday-watch.yml")
  self.assertIn("ALPACA_API_KEY",s)
  self.assertIn("ALPACA_API_SECRET",s)
  self.assertNotIn("ALPACA_INTRADAY_API_KEY",s)
  self.assertNotIn("ALPACA_INTRADAY_API_SECRET",s)
  self.assertIn("python alpaca_paper.py",s)
 def test_second_account_preflight_is_manual_and_disabled(self):
  s=read(".github/workflows/intraday-pilot-preflight.yml")
  self.assertIn("workflow_dispatch:",s)
  self.assertNotIn("schedule:",s)
  self.assertIn("INTRADAY_PAPER_ORDERS: '0'",s)
  self.assertIn("python intraday_manual_preflight.py",s)
 def test_blocked_bootstrap_is_write_capable_and_confirmation_gated(self):
  s=read(".github/workflows/intraday-blocked-session-bootstrap.yml")
  self.assertIn("INITIALIZE_BLOCKED_SESSION",s)
  self.assertIn("workflow_dispatch:",s)
  self.assertIn("INTRADAY_PAPER_ORDERS: '0'",s)
  self.assertNotIn("schedule:",s)
 def test_shared_database_inventory_never_gets_broker_credentials(self):
  s=read(".github/workflows/intraday-shared-supabase-inventory.yml")
  self.assertNotIn("ALPACA_API_KEY",s)
  self.assertNotIn("ALPACA_INTRADAY_API_KEY",s)
  self.assertIn("INTRADAY_PAPER_ORDERS: '0'",s)
 def test_offline_audit_never_gets_secrets(self):
  s=read(".github/workflows/shared-paper-credential-map.yml")
  self.assertNotIn("secrets.",s)
  self.assertNotIn("schedule:",s)
if __name__=="__main__":unittest.main()
