"""Offline single-order orchestration ordering and fail-closed tests."""
import unittest
from intraday_single_order_orchestration import execute_test_once,PilotOrchestrationBlocked
from intraday_single_order_transport import TransportBlocked

PAYLOAD={"symbol":"AMD","qty":"1","side":"buy","type":"limit",
"time_in_force":"day","limit_price":"100.00","order_class":"bracket",
"take_profit":{"limit_price":"103.00"},"stop_loss":{"stop_price":"99.00"},
"client_order_id":"intraday-offline-only"}

def call(*,payload=None,mark=None,post=None,**overrides):
    events=[]
    def durable(client):
        events.append("durable")
        return True
    def broker(path,body):
        events.append("post")
        return {"id":"broker-1","client_order_id":body["client_order_id"]}
    args=dict(payload=PAYLOAD if payload is None else payload,
        mark_attempt_unknown=mark or durable,post=post or broker,
        account_isolated=True,flatten_executor_verified=True,
        authorization="SINGLE_PAPER_ORDER")
    args.update(overrides)
    return execute_test_once(**args),events

class OrchestrationTests(unittest.TestCase):
    def test_durable_before_post(self):
        result,events=call()
        self.assertEqual(events,["durable","post"])
        self.assertTrue(result["acknowledged"])
        self.assertFalse(result["retry_submission"])
    def test_no_post_when_durable_fails(self):
        calls=[]
        def bad(client):calls.append("durable");raise OSError("offline")
        def post(*args):calls.append("post")
        with self.assertRaisesRegex(PilotOrchestrationBlocked,"durable_attempt_failed"):
            call(mark=bad,post=post)
        self.assertEqual(calls,["durable"])
    def test_no_post_when_durable_not_confirmed(self):
        calls=[]
        def mark(client):calls.append("durable");return False
        def post(*args):calls.append("post")
        with self.assertRaisesRegex(PilotOrchestrationBlocked,"durable_attempt_unconfirmed"):
            call(mark=mark,post=post)
        self.assertEqual(calls,["durable"])
    def test_exit_unverified_blocks_before_durable(self):
        calls=[]
        with self.assertRaisesRegex(PilotOrchestrationBlocked,"execution_preconditions"):
            call(flatten_executor_verified=False,mark=lambda _:calls.append(1))
        self.assertEqual(calls,[])
    def test_account_not_isolated_blocks(self):
        with self.assertRaises(PilotOrchestrationBlocked):
            call(account_isolated=False)
    def test_authorization_missing_blocks(self):
        with self.assertRaises(PilotOrchestrationBlocked):
            call(authorization=None)
    def test_wrong_endpoint_blocks(self):
        with self.assertRaises(PilotOrchestrationBlocked):
            call(broker_base="https://api.alpaca.markets")
    def test_invalid_order_blocks_before_durable(self):
        calls=[]
        with self.assertRaises(TransportBlocked):
            call(payload={**PAYLOAD,"qty":"2"},mark=lambda _:calls.append(1))
        self.assertEqual(calls,[])
    def test_transport_timeout_no_retry(self):
        calls=[]
        def post(*args):calls.append(1);raise TimeoutError()
        with self.assertRaisesRegex(TransportBlocked,"submission_ambiguous"):
            call(post=post)
        self.assertEqual(len(calls),1)
    def test_ack_mismatch_no_retry(self):
        calls=[]
        def post(*args):calls.append(1);return {"id":"broker-1","client_order_id":"other"}
        with self.assertRaisesRegex(TransportBlocked,"acknowledgement_ambiguous"):
            call(post=post)
        self.assertEqual(len(calls),1)
if __name__=="__main__":unittest.main()
