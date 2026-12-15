import unittest
from intraday_verified_exit_observer import observe_verified,VerifiedExitBlocked

def args():
    return dict(get=lambda p: [{"id":"o1","symbol":"AAPL"}] if "orders?" in p else [{"symbol":"AAPL","side":"long","qty":"1"}],
        broker_base="https://paper-api.alpaca.markets",account_verified=True,
        expected_symbol="AAPL",attributed_qty="1",owned_order_ids=["o1"],phase="initial")

class VerifiedExitObserverTests(unittest.TestCase):
    def test_cancel_plan_is_read_only(self):
        r=observe_verified(**args())
        self.assertEqual(r["next"],"plan_cancel_owned_orders")
        self.assertEqual(r["broker_writes"],0)
    def test_unowned_order_blocks(self):
        x=args();x["owned_order_ids"]=[]
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_other_symbol_blocks(self):
        x=args();x["get"]=lambda p: [{"id":"o1","symbol":"MSFT"}] if "orders?" in p else [{"symbol":"AAPL","side":"long","qty":"1"}]
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_short_blocks(self):
        x=args();x["get"]=lambda p: [{"id":"o1","symbol":"AAPL"}] if "orders?" in p else [{"symbol":"AAPL","side":"short","qty":"1"}]
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_multiple_positions_blocks(self):
        x=args();x["get"]=lambda p: [] if "orders?" in p else [{"symbol":"AAPL","side":"long","qty":"1"},{"symbol":"MSFT","side":"long","qty":"1"}]
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_partial_fill_mismatch_blocks(self):
        x=args();x["attributed_qty"]="0.5"
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_cancel_not_confirmed(self):
        x=args();x["phase"]="cancel_requested"
        self.assertEqual(observe_verified(**x)["next"],"halt_and_reconcile")
    def test_close_not_confirmed(self):
        x=args();x["phase"]="close_requested"
        self.assertEqual(observe_verified(**x)["next"],"halt_and_reconcile")
    def test_live_endpoint_blocks(self):
        x=args();x["broker_base"]="https://api.alpaca.markets"
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)
    def test_read_error_blocks(self):
        x=args();x["get"]=lambda p: (_ for _ in ()).throw(OSError("offline"))
        with self.assertRaises(VerifiedExitBlocked):observe_verified(**x)

if __name__=="__main__":unittest.main()
