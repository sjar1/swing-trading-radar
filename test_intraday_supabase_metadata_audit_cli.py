"""Offline tests for Supabase session pooler safety configuration."""
import contextlib,io,os,sys,types,unittest
from unittest.mock import patch
import intraday_supabase_metadata_audit_cli as cli

class Cursor:
    def __init__(self):self.sql=[]
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def execute(self,statement):self.sql.append(statement)
    def fetchone(self):return ("on",)

class Conn:
    def __init__(self):self.cur=Cursor()
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def cursor(self):return self.cur

class SupabaseAuditCliTests(unittest.TestCase):
    def test_session_readonly_set_explicitly_no_startup_options(self):
        conn=Conn()
        seen={}
        def connect(url,**kwargs):
            seen.update(kwargs)
            return conn
        mock_driver=types.SimpleNamespace(connect=connect)
        inv={"tables":[{"name":t,"rls_enabled":False,"rls_forced":False,
              "current_role_select":True,"current_role_insert":False,
              "current_role_update":False,"current_role_delete":False}
              for t in ("sessions","order_intents")],
             "columns":{"sessions":[],"order_intents":[]},
             "required_columns_present":True,"constraints":[],"indexes":[],"rls_policies":[]}
        def audit(*,conn):
            self.assertIn("SET SESSION default_transaction_read_only = on",conn.cur.sql)
            self.assertIn("SET SESSION statement_timeout = 8000",conn.cur.sql)
            self.assertIn("SHOW default_transaction_read_only",conn.cur.sql)
            return inv
        env={"INTRADAY_SUPABASE_AUDIT_DATABASE_URL":"postgresql://intraday_audit_reader.projectref:secret@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
             "INTRADAY_PAPER_ORDERS":"0","INTRADAY_SUPABASE_CA_PEM":"-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"}
        with patch.dict(os.environ,env),patch.dict(sys.modules,{"psycopg":mock_driver}),patch.object(cli,"inspect",side_effect=audit),patch.object(cli.os.path,"isfile",return_value=True):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                result=cli.main()
        self.assertEqual(result,0,out.getvalue())
        self.assertEqual(seen["sslmode"],"verify-full")
        self.assertTrue(seen["sslrootcert"].endswith("/root.crt") or seen["sslrootcert"] == "/etc/ssl/certs/ca-certificates.crt")
        self.assertTrue(seen["autocommit"])
        self.assertNotIn("options",seen)
        self.assertNotIn("secret",out.getvalue())
    def test_fail_closed_missing_trading_kill_switch(self):
        with patch.dict(os.environ,{"INTRADAY_SUPABASE_AUDIT_DATABASE_URL":"postgresql://a:b@c/postgres","INTRADAY_PAPER_ORDERS":"1"}):
            with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(cli.main(),2)
    def test_incorrect_pooler_url_structure_blocked_before_connect(self):
        examples=[
            ("postgresql://postgres.projectref:secret@aws-0-us-east-1.pooler.supabase.com:5432/postgres","AUDIT_URL_REQUIRES_CUSTOM_ROLE_DOT_PROJECT_REF"),
            ("postgresql://intraday_audit_reader.projectref:secret@aws-0-us-east-1.pooler.supabase.com:6543/postgres","AUDIT_URL_POOLER_PORT_OR_DATABASE_INCORRECT"),
            ("postgresql://intraday_audit_reader.projectref:secret@db.projectref.supabase.co:5432/postgres","AUDIT_URL_NOT_SUPABASE_SHARED_POOLER")]
        for url,expected in examples:
            with self.subTest(expected=expected):
                env={"INTRADAY_SUPABASE_AUDIT_DATABASE_URL":url,"INTRADAY_PAPER_ORDERS":"0","INTRADAY_SUPABASE_CA_PEM":"-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"}
                with patch.dict(os.environ,env),patch.object(cli.os.path,"isfile",return_value=True):
                    output=io.StringIO()
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(cli.main(),3)
                    self.assertIn(expected,output.getvalue())
                    self.assertNotIn("secret",output.getvalue())
    def test_pooler_error_classification_is_sanitized(self):
        self.assertEqual(cli._safe_connection_failure(RuntimeError("unsupported startup parameter: options")),"POOLER_STARTUP_OPTION_REJECTED")
if __name__=="__main__":unittest.main()
