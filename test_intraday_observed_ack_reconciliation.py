import unittest
from unittest.mock import patch
from datetime import date
from intraday_observed_ack_reconciliation import reconcile_isolated,ReconciliationBlocked
from intraday_single_order_db_adapter import DurablePilotAdapter,DurableAdapterBlocked

SCHEMA="intraday_test_0123456789abcdef"
def kwargs():
    return dict(conn=object(),schema=SCHEMA,client_order_id="intraday-1",
        transport_ack={"client_order_id":"intraday-1","broker_order_id":"paper-1"},
        broker_order={"client_order_id":"intraday-1","id":"paper-1",
          "status":"accepted","side":"buy","asset_class":"us_equity",
          "order_class":"bracket","type":"limit","time_in_force":"day",
          "qty":"1","symbol":"AAPL"},account_verified=True)

class ReconciliationTests(unittest.TestCase):
    def test_verified_observation_transitions_isolated(self):
        with patch("intraday_observed_ack_reconciliation.transition",return_value={"state":"accepted"}) as t:
            result=reconcile_isolated(**kwargs())
        self.assertEqual(result["state"],"accepted")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(t.call_args.kwargs["schema"],SCHEMA)
    def test_production_schema_refused_before_write(self):
        x=kwargs();x["schema"]="intraday_paper"
        with patch("intraday_observed_ack_reconciliation.transition") as t:
            with self.assertRaises(ReconciliationBlocked):reconcile_isolated(**x)
            t.assert_not_called()
    def test_mismatched_broker_order_refused(self):
        x=kwargs();x["broker_order"]["id"]="other"
        with patch("intraday_observed_ack_reconciliation.transition") as t:
            with self.assertRaises(ReconciliationBlocked):reconcile_isolated(**x)
            t.assert_not_called()
    def test_unverified_account_refused(self):
        x=kwargs();x["account_verified"]=False
        with self.assertRaises(ReconciliationBlocked):reconcile_isolated(**x)
    def test_commit_failure_blocks(self):
        with patch("intraday_observed_ack_reconciliation.transition",side_effect=Exception("database")):
            with self.assertRaises(Exception):reconcile_isolated(**kwargs())
    def test_blocked_session_cannot_transition_to_submission(self):
        adapter=DurablePilotAdapter(lambda:None,date(2026,11,30))
        with self.assertRaisesRegex(DurableAdapterBlocked,"production_submission_transition_disabled"):
            adapter.mark_unknown("intraday-1")

if __name__=="__main__":unittest.main()
