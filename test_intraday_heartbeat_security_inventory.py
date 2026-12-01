import unittest
from intraday_heartbeat_security_inventory import evaluate

BASE=dict(schema_exists=True,table_exists=False,schema_owner="private",current_role="private",
    schema_create=True,table_select=False,table_insert=False,table_update=False,
    table_delete=False,rls_enabled=False,rls_forced=False,policy_count=0)
class SecurityInventoryTests(unittest.TestCase):
    def test_absent_table_not_authorized(self):
        r=evaluate(**BASE)
        self.assertIn("heartbeat_table_missing",r["blockers"])
        self.assertFalse(r["migration_authorized"])
    def test_writer_permissions_flagged(self):
        r=evaluate(**dict(BASE,table_exists=True,table_insert=True,table_update=True))
        self.assertIn("inspection_role_can_insert",r["blockers"])
        self.assertIn("inspection_role_can_update",r["blockers"])
    def test_rls_flagged(self):
        r=evaluate(**dict(BASE,table_exists=True))
        self.assertIn("heartbeat_rls_not_enabled",r["blockers"])
    def test_role_identity_not_output(self):
        r=evaluate(**BASE)
        self.assertNotIn("private",str(r))
        self.assertFalse(r["backup_verified"])
        self.assertFalse(r["writer_authenticity_verified"])
    def test_invalid_metadata_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(**dict(BASE,policy_count=-1))
if __name__=="__main__":unittest.main()
