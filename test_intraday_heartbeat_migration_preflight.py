import unittest
from intraday_heartbeat_migration_preflight import evaluate, EXPECTED

class PreflightTests(unittest.TestCase):
    def test_absent_schema_is_not_authorized(self):
        r=evaluate(schema_exists=False,table_exists=False,can_create_schema=True,can_create_table=False,existing_columns=[])
        self.assertIn("schema_absent",r["blockers"])
        self.assertFalse(r["migration_authorized"])
    def test_compatible_table_still_no_migration(self):
        r=evaluate(schema_exists=True,table_exists=True,can_create_schema=True,can_create_table=True,existing_columns=list(EXPECTED))
        self.assertEqual(r["blockers"],[])
        self.assertFalse(r["migration_applied"])
        self.assertFalse(r["execution_enabled"])
    def test_incompatible_table_blocks(self):
        r=evaluate(schema_exists=True,table_exists=True,can_create_schema=False,can_create_table=False,existing_columns=["id"])
        self.assertIn("existing_table_incompatible",r["blockers"])
        self.assertIn("healthy",r["missing_required_columns"])
    def test_invalid_flags_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(schema_exists=1,table_exists=False,can_create_schema=False,can_create_table=False,existing_columns=[])
if __name__=="__main__":unittest.main()
