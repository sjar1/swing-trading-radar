import unittest
from intraday_exit_readiness import assess,ExitReadinessBlocked

def args():
    return dict(positions=[],open_orders=[],intents=[],fills=[],
                account_verified=True,fills_complete=True,broker_snapshot_complete=True)

class ExitTests(unittest.TestCase):
    def test_flat_complete_snapshot_is_read_only(self):
        result=assess(**args())
        self.assertTrue(result["read_only_certified"])
        self.assertFalse(result["flatten_executor_verified"])
        self.assertEqual(result["close_requests_sent"],0)
    def test_incomplete_history_blocked(self):
        x=args();x["fills_complete"]=False
        with self.assertRaises(ExitReadinessBlocked):assess(**x)
    def test_account_not_verified(self):
        x=args();x["account_verified"]=False
        with self.assertRaises(ExitReadinessBlocked):assess(**x)
    def test_unknown_open_order_blocked(self):
        x=args();x["open_orders"]=[{"id":"unknown","client_order_id":"intraday-x","symbol":"AAPL"}]
        with self.assertRaises(ExitReadinessBlocked):assess(**x)
    def test_unattributed_position_blocked(self):
        x=args();x["positions"]=[{"symbol":"AAPL","side":"long","qty":"1"}]
        with self.assertRaises(ExitReadinessBlocked):assess(**x)
    def test_attributed_position_is_still_not_executor(self):
        x=args();x["intents"]=[{"client_order_id":"intraday-1","broker_order_id":"b1","symbol":"AAPL"}]
        x["fills"]=[{"event_id":"f1","client_order_id":"intraday-1","symbol":"AAPL","side":"buy","qty":"1"}]
        x["positions"]=[{"symbol":"AAPL","side":"long","qty":"1"}]
        result=assess(**x)
        self.assertEqual(result["position_quantities"],{"AAPL":"1"})
        self.assertFalse(result["flatten_executor_verified"])

if __name__=="__main__":unittest.main()
