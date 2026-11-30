import unittest
from intraday_paper_exit_observer import observe,ExitObservationBlocked,PAPER

def args():
    return dict(get=lambda path: [{"id":"o1"}] if path.startswith("/v2/orders") else [{"symbol":"AAPL","qty":"1"}],
        account_verified=True,broker_base=PAPER,phase="initial",
        position_qty="1",owned_order_ids=["o1"])

class PaperExitObserverTests(unittest.TestCase):
    def test_read_only_cancel_plan(self):
        x=args();paths=[]
        original_get=x["get"]
        def get(path):
            paths.append(path)
            return original_get(path)
        x["get"]=get
        result=observe(**x)
        self.assertEqual(result["next"],"plan_cancel_owned_orders")
        self.assertEqual(result["broker_writes"],0)
        self.assertEqual(len(paths),2)
        self.assertTrue(all(p.startswith("/v2/") for p in paths))
    def test_live_endpoint_blocked_before_network(self):
        x=args();x["broker_base"]="https://api.alpaca.markets"
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_unverified_account_blocked(self):
        x=args();x["account_verified"]=False
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_broker_read_error_blocks(self):
        x=args();x["get"]=lambda path: (_ for _ in ()).throw(OSError("offline"))
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_missing_snapshot_blocks(self):
        x=args();x["get"]=lambda path: None
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_unowned_order_blocks(self):
        x=args();x["owned_order_ids"]=[]
        self.assertEqual(observe(**x)["next"],"halt_and_reconcile")
    def test_position_disagreement_blocks(self):
        x=args();x["position_qty"]="2"
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_unverified_pagination_blocks(self):
        x=args();x["get"]=lambda path: [{"id":str(i)} for i in range(500)] if "orders?" in path else []
        with self.assertRaises(ExitObservationBlocked):observe(**x)
    def test_cancel_not_confirmed_blocks(self):
        x=args();x["phase"]="cancel_requested"
        self.assertEqual(observe(**x)["next"],"halt_and_reconcile")
    def test_partial_close_not_flat(self):
        x=args();x["phase"]="close_requested";x["close_confirmed"]=True
        self.assertEqual(observe(**x)["next"],"halt_and_reconcile")

if __name__=="__main__":unittest.main()
