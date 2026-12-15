import unittest
from intraday_protective_exit_protocol import decide,ExitProtocolBlocked

def args():
    return dict(phase="initial",position_qty="1",open_order_ids=["stop-1"],
        owned_order_ids=["stop-1"],broker_snapshot_complete=True,account_verified=True)

class ExitProtocolTests(unittest.TestCase):
    def test_cancel_before_close(self):
        self.assertEqual(decide(**args())["next"],"plan_cancel_owned_orders")
    def test_cancel_request_not_proof(self):
        x=args();x["phase"]="cancel_requested"
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_cancel_confirmed_but_order_still_open(self):
        x=args();x["phase"]="cancel_requested";x["cancel_confirmed"]=True
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_confirmed_cancel_then_plan_close(self):
        x=args();x.update(phase="cancel_requested",cancel_confirmed=True,open_order_ids=[])
        self.assertEqual(decide(**x)["next"],"plan_close_attributed_position")
    def test_close_request_not_proof(self):
        x=args();x.update(phase="close_requested",open_order_ids=[])
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_partial_fill_remains_not_flat(self):
        x=args();x.update(phase="close_requested",position_qty="0.5",open_order_ids=[],close_confirmed=True)
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_verified_flat_only_after_confirmed_close(self):
        x=args();x.update(phase="close_requested",position_qty="0",open_order_ids=[],close_confirmed=True)
        self.assertEqual(decide(**x)["next"],"verified_flat")
    def test_unowned_order_blocks(self):
        x=args();x["owned_order_ids"]=[]
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_incomplete_snapshot_blocks(self):
        x=args();x["broker_snapshot_complete"]=False
        self.assertEqual(decide(**x)["next"],"halt_and_reconcile")
    def test_unknown_never_retries(self):
        x=args();x["phase"]="unknown"
        self.assertFalse(decide(**x)["retry_close"])
    def test_invalid_quantity_rejected(self):
        x=args();x["position_qty"]="-1"
        with self.assertRaises(ExitProtocolBlocked):decide(**x)

if __name__=="__main__":unittest.main()
