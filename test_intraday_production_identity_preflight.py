import unittest
from intraday_production_identity_preflight import evaluate,REQUIRED
class Preflight(unittest.TestCase):
 def base(self):return dict.fromkeys(REQUIRED,0)|{"intraday_policy_count":2}
 def test_missing_inventory_blocks(self):self.assertFalse(evaluate({})["deployment_permitted"])
 def test_privileged_owner_blocks(self):
  x=self.base();x["tables_owned_by_privileged_roles"]=1
  self.assertIn("privileged_ownership_requires_review",evaluate(x)["blockers"])
 def test_privileged_membership_blocks(self):
  x=self.base();x["privileged_role_membership_edges"]=1
  self.assertIn("privileged_membership_requires_review",evaluate(x)["blockers"])
 def test_missing_rls_blocks(self):
  x=self.base();x["intraday_tables_without_forced_rls"]=1
  self.assertIn("forced_rls_missing",evaluate(x)["blockers"])
 def test_missing_policies_blocks(self):
  x=self.base();x["intraday_policy_count"]=0
  self.assertIn("account_policies_missing",evaluate(x)["blockers"])
 def test_unverified_backup_blocks(self):self.assertIn("backup_restore_unverified",evaluate(self.base())["blockers"])
 def test_unverified_identity_blocks(self):self.assertIn("producer_identity_unverified",evaluate(self.base())["blockers"])
 def test_no_implicit_approval_even_with_verified_inputs(self):
  self.assertFalse(evaluate(self.base(),True,True)["deployment_permitted"])
if __name__=="__main__":unittest.main()
