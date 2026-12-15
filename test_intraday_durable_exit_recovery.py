import unittest
from intraday_durable_exit_recovery import advance

def a(state="planned",event="cancel_requested",orders=None,qty="1"):
    return dict(state=state,event=event,open_orders=["o1"] if orders is None else orders,
        position_qty=qty,account_verified=True,snapshot_complete=True,owned_orders_verified=True)

class DurableExitRecoveryTests(unittest.TestCase):
    def test_cancel_request_unknown(self):
        self.assertEqual(advance(**a())["state"],"cancel_unknown")
    def test_cancel_observation(self):
        self.assertEqual(advance(**a("cancel_unknown","cancel_observed",[]))["state"],"cancel_confirmed")
    def test_close_request_unknown(self):
        self.assertEqual(advance(**a("cancel_confirmed","close_requested",[]))["state"],"close_unknown")
    def test_flat_observation(self):
        self.assertEqual(advance(**a("close_unknown","flat_observed",[],"0"))["state"],"flat_verified")
    def test_partial_fill_not_flat(self):
        self.assertEqual(advance(**a("close_unknown","flat_observed",[],"0.5"))["state"],"blocked")
    def test_open_order_not_flat(self):
        self.assertEqual(advance(**a("close_unknown","flat_observed",["o1"],"0"))["state"],"blocked")
    def test_cancel_not_confirmed_with_open_order(self):
        self.assertEqual(advance(**a("cancel_unknown","cancel_observed"))["state"],"blocked")
    def test_unknown_response_no_retry(self):
        r=advance(**a("cancel_unknown","uncertain"))
        self.assertEqual(r["state"],"blocked")
        self.assertFalse(r["retry_cancel"])
    def test_incomplete_snapshot(self):
        x=a();x["snapshot_complete"]=False
        self.assertEqual(advance(**x)["state"],"blocked")
    def test_duplicate_orders(self):
        self.assertEqual(advance(**a(orders=["o1","o1"]))["state"],"blocked")
    def test_terminal_flat_no_reentry(self):
        self.assertEqual(advance(**a("flat_verified","close_requested"))["state"],"flat_verified")
    def test_no_broker_writes(self):
        self.assertEqual(advance(**a())["broker_writes"],0)

if __name__=="__main__":unittest.main()
