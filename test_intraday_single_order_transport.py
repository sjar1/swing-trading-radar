import unittest
from intraday_single_order_transport import submit_once,TransportBlocked,PAPER

def order():
    return {"symbol":"AAPL","qty":"1","side":"buy","type":"limit",
            "time_in_force":"day","limit_price":"100.00","order_class":"bracket",
            "take_profit":{"limit_price":"103.00"},
            "stop_loss":{"stop_price":"99.00"},
            "client_order_id":"intraday-test-one"}

class TransportTests(unittest.TestCase):
    def call(self,payload=None,**changes):
        params=dict(payload=order() if payload is None else payload,base=PAPER,
                    account_isolated=True,attempt_persisted=True,
                    flatten_executor_verified=True,authorization="SINGLE_PAPER_ORDER",
                    post=lambda path,data:{"id":"paper-1","client_order_id":data["client_order_id"]})
        params.update(changes)
        return submit_once(**params)
    def test_mock_ack(self):
        self.assertTrue(self.call()["acknowledged"])
    def test_no_account_isolation(self):
        with self.assertRaises(TransportBlocked):self.call(account_isolated=False)
    def test_no_durable_attempt(self):
        with self.assertRaises(TransportBlocked):self.call(attempt_persisted=False)
    def test_no_flatten(self):
        with self.assertRaises(TransportBlocked):self.call(flatten_executor_verified=False)
    def test_live_endpoint(self):
        with self.assertRaises(TransportBlocked):self.call(base="https://api.alpaca.markets")
    def test_no_authorization(self):
        with self.assertRaises(TransportBlocked):self.call(authorization=None)
    def test_reject_oversized_order(self):
        x=order();x["qty"]="2"
        with self.assertRaises(TransportBlocked):self.call(payload=x)
    def test_reject_bad_bracket(self):
        x=order();x["take_profit"]["limit_price"]="101.00"
        with self.assertRaises(TransportBlocked):self.call(payload=x)
    def test_network_error_never_retries(self):
        attempts=[]
        def failing(path,data):
            attempts.append(1)
            raise TimeoutError("ambiguous")
        with self.assertRaisesRegex(TransportBlocked,"never_retry"):
            self.call(post=failing)
        self.assertEqual(len(attempts),1)
    def test_wrong_ack(self):
        with self.assertRaisesRegex(TransportBlocked,"ambiguous"):
            self.call(post=lambda path,data:{"id":"paper-1","client_order_id":"other"})

if __name__=="__main__":unittest.main()
