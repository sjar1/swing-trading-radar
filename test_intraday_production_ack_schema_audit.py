import unittest
from intraday_production_ack_schema_audit import audit,SchemaAuditBlocked,REQUIRED
class Cursor:
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def execute(self,sql):self.db.sql.append(sql)
    def fetchall(self):return self.db.rows
class Tx:
    def __enter__(self):return self
    def __exit__(self,*args):return False
class DB:
    def __init__(self):
        self.rows=[(t,c,"NO","text") for t,cols in REQUIRED.items() for c in cols]
        self.sql=[]
    def transaction(self):return Tx()
    def cursor(self):return Cursor(self)
class SchemaAuditTests(unittest.TestCase):
    def setUp(self):self.db=DB()
    def test_columns_present(self):self.assertTrue(audit(conn=self.db)["required_columns_present"])
    def test_no_writes(self):
        r=audit(conn=self.db)
        self.assertEqual((r["database_writes"],r["broker_writes"]),(0,0))
    def test_read_only_transaction(self):
        audit(conn=self.db)
        self.assertEqual(self.db.sql[0],"SET TRANSACTION READ ONLY")
    def test_only_select(self):
        audit(conn=self.db)
        self.assertTrue(self.db.sql[1].lstrip().startswith("SELECT"))
    def test_no_execution(self):self.assertFalse(audit(conn=self.db)["execution_enabled"])
    def test_no_production_ack(self):self.assertFalse(audit(conn=self.db)["production_ack_writes_enabled"])
    def test_not_certified(self):self.assertFalse(audit(conn=self.db)["atomic_ack_writer_certified"])
    def test_no_constraint_claim(self):self.assertFalse(audit(conn=self.db)["constraints_verified"])
    def test_no_privilege_claim(self):self.assertFalse(audit(conn=self.db)["privileges_verified"])
    def test_no_rls_claim(self):self.assertFalse(audit(conn=self.db)["row_level_security_verified"])
    def test_missing_version(self):
        self.db.rows=[r for r in self.db.rows if r[:2]!=("order_intents","version")]
        self.assertIn("version",audit(conn=self.db)["missing_columns"]["order_intents"])
    def test_missing_block(self):
        self.db.rows=[r for r in self.db.rows if r[:2]!=("sessions","trading_blocked")]
        self.assertFalse(audit(conn=self.db)["required_columns_present"])
    def test_missing_all(self):
        self.db.rows=[]
        self.assertFalse(audit(conn=self.db)["required_columns_present"])
    def test_duplicate_column(self):
        self.db.rows.append(self.db.rows[0])
        with self.assertRaises(SchemaAuditBlocked):audit(conn=self.db)
    def test_invalid_nullable(self):
        self.db.rows[0]=(*self.db.rows[0][:2],"MAYBE","text")
        with self.assertRaises(SchemaAuditBlocked):audit(conn=self.db)
    def test_invalid_type(self):
        self.db.rows[0]=(*self.db.rows[0][:3],None)
        with self.assertRaises(SchemaAuditBlocked):audit(conn=self.db)
    def test_invalid_row(self):
        self.db.rows.append(("order_intents",))
        with self.assertRaises(SchemaAuditBlocked):audit(conn=self.db)
    def test_invalid_connection(self):
        with self.assertRaises(SchemaAuditBlocked):audit(conn=None)
    def test_invalid_result(self):
        self.db.rows=None
        with self.assertRaises(SchemaAuditBlocked):audit(conn=self.db)
    def test_ignores_unrequired_columns(self):
        self.db.rows.append(("order_intents","updated_at","YES","timestamp with time zone"))
        self.assertTrue(audit(conn=self.db)["required_columns_present"])
if __name__=="__main__":unittest.main()
