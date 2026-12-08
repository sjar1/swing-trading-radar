import json
import unittest
from unittest.mock import Mock
from intraday_single_order_transport import PaperPilotBroker, submit_once, TransportBlocked, PAPER

def order():
    return {"symbol":"HIMS","qty":"1","side":"buy","type":"limit",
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

class PaperPilotBrokerTests(unittest.TestCase):
    account = {"id": "bot2", "status": "ACTIVE",
               "trading_blocked": False, "account_blocked": False}
    broker_order_id = "602d33aa-9985-45dc-8ff7-15a9a0895d19"

    def make_broker(self, *responses, allow_writes=True):
        connections = []
        for status, payload in responses:
            connection = Mock()
            connection.getresponse.return_value.status = status
            connection.getresponse.return_value.read.return_value = json.dumps(payload).encode()
            connections.append(connection)
        factory = Mock(side_effect=connections)
        broker = PaperPilotBroker(key="mock-key", secret="mock-secret", bound_account="bot2",
                                  allow_writes=allow_writes, connection_factory=factory)
        return broker, factory, connections

    def test_disabled_writes_do_not_connect(self):
        broker, factory, _ = self.make_broker(allow_writes=False)
        with self.assertRaisesRegex(TransportBlocked, "paper_writes_disabled"):
            broker.post_entry("/v2/orders", order())
        factory.assert_not_called()

    def test_account_mismatch_never_sends_order(self):
        broker, factory, connections = self.make_broker((200, {**self.account, "id": "other"}))
        with self.assertRaisesRegex(TransportBlocked, "account_unverified"):
            broker.post_entry("/v2/orders", order())
        factory.assert_called_once_with("paper-api.alpaca.markets", timeout=15)
        self.assertEqual(connections[0].request.call_args.args, ("GET", "/v2/account"))

    def test_checked_entry_and_cancel_use_exact_paths(self):
        broker, factory, connections = self.make_broker(
            (200, self.account), (201, {"id": self.broker_order_id}), (200, self.account), (204, None)
        )
        broker.post_entry("/v2/orders", order())
        broker.cancel_order(self.broker_order_id)
        self.assertEqual(connections[1].request.call_args.args, ("POST", "/v2/orders"))
        self.assertEqual(connections[3].request.call_args.args,
                         ("DELETE", "/v2/orders/" + self.broker_order_id))
        self.assertEqual(factory.call_count, 4)

    def test_exit_ack_is_checked_without_retry(self):
        exit_order = {"symbol": "HIMS", "qty": "1", "side": "sell", "type": "market",
                      "time_in_force": "day", "client_order_id": "intraday-exit-test"}
        broker, factory, _ = self.make_broker((200, self.account), (200, {"id": "other"}))
        with self.assertRaisesRegex(TransportBlocked, "acknowledgment_unverified"):
            broker.submit_exit(exit_order)
        self.assertEqual(factory.call_count, 2)

    def test_redirect_is_rejected(self):
        broker, factory, _ = self.make_broker((302, None))
        with self.assertRaisesRegex(TransportBlocked, "paper_http_302"):
            broker.get("/v2/account")
        factory.assert_called_once()


if __name__=="__main__":unittest.main()
