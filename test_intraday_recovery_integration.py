"""Offline cross-component recovery scenarios; no broker or database connections."""
import unittest
from intraday_execution_protocol import PilotState, SafetyStop
from intraday_broker_db_audit import compare
from intraday_eod_reconciliation import audit

class RecoveryIntegrationTests(unittest.TestCase):
    def test_partial_fill_and_interrupted_cancel_fail_closed(self):
        state=PilotState("intraday-20261130-test")
        state.submit_attempt()
        state.acknowledge("broker-entry","intraday-20261130-test")
        state.fill(2)
        state.fill(1)
        self.assertEqual(state.position_qty,3)
        order={"id":"broker-entry","client_order_id":state.client_id,"status":"partially_filled"}
        db=compare((True,),[(state.client_id,"partially_filled")],[order],
                   [{"symbol":"TEST","qty":"3"}])
        self.assertFalse(db["safe_to_trade"])
        self.assertIn("position_attribution_unverified",db["problems"])
        eod=audit([(state.client_id,"partially_filled","broker-entry")],[order],
                  [{"symbol":"TEST","qty":"3"}],[order],
                  {"flatten_due":True,"past_close":False})
        self.assertFalse(eod["verified"])
        self.assertIn("open_orders_at_flatten_deadline",eod["problems"])
        self.assertIn("positions_at_flatten_deadline",eod["problems"])
        state.flatten_plan(["broker-entry"],True,True)
        with self.assertRaises(SafetyStop):
            state.close_plan(["broker-entry"],True)
        with self.assertRaises(SafetyStop):
            state.cancel_ack(["broker-entry"])
        state.cancel_ack([])
        self.assertEqual(state.close_plan([],True)["close_qty"],3)
        with self.assertRaises(SafetyStop):
            state.close_ack([{"symbol":"TEST","qty":"1"}],[])
        self.assertTrue(state.close_ack([],[])["flat"])

    def test_unknown_ack_cannot_retry_or_flatten(self):
        state=PilotState("intraday-20261130-unknown")
        state.submit_attempt()
        self.assertFalse(state.timeout()["retry_allowed"])
        with self.assertRaises(SafetyStop):
            state.submit_attempt()
        with self.assertRaises(SafetyStop):
            state.flatten_plan([],True,True)
        db=compare((True,),[(state.client_id,"unknown")],[],[])
        self.assertFalse(db["safe_to_trade"])
        self.assertIn("intent_without_broker_order",db["problems"])

    def test_untracked_broker_order_blocks_reconciliation(self):
        order={"id":"broker-untracked","client_order_id":"intraday-untracked","status":"filled"}
        db=compare((True,),[],[order],[])
        self.assertIn("untracked_intraday_broker_order",db["problems"])
        eod=audit([],[order],[],[],{"flatten_due":False,"past_close":False})
        self.assertFalse(eod["verified"])
        self.assertIn("untracked_intraday_order:intraday-untracked",eod["problems"])

if __name__=="__main__":
    unittest.main()
