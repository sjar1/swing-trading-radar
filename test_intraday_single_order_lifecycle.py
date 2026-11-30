import unittest
from intraday_single_order_lifecycle import execute_one,LifecycleBlocked,recovery_action

def payload():
    return {"symbol":"AAPL","qty":"1","side":"buy","type":"limit",
            "time_in_force":"day","limit_price":"100.00","order_class":"bracket",
            "take_profit":{"limit_price":"103.00"},
            "stop_loss":{"stop_price":"99.00"},"client_order_id":"intraday-test-once"}

class LifecycleTests(unittest.TestCase):
    def setup(self):
        events=[]
        def read(client):
            events.append("read")
            return ("reserved",None)
        def mark(client):
            events.append("commit_unknown")
            return True
        def post(path,data):
            events.append("post")
            return {"id":"paper-1","client_order_id":data["client_order_id"]}
        def ack(client,response):
            events.append("commit_ack")
            return True
        args=dict(payload=payload(),account_isolated=True,flatten_executor_verified=True,
                  session_authorized=True,read_intent=read,mark_unknown=mark,
                  post=post,record_ack=ack)
        return events,args
    def test_commit_before_post_then_ack(self):
        events,args=self.setup()
        self.assertTrue(execute_one(**args)["ack_durable"])
        self.assertEqual(events,["read","commit_unknown","post","commit_ack"])
    def test_no_flatten_no_post(self):
        events,args=self.setup();args["flatten_executor_verified"]=False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_no_session_no_post(self):
        events,args=self.setup();args["session_authorized"]=False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_existing_unknown_no_post(self):
        events,args=self.setup();args["read_intent"]=lambda client:("unknown",None)
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertEqual(events,[])
    def test_failed_commit_no_post(self):
        events,args=self.setup();args["mark_unknown"]=lambda client:False
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertNotIn("post",events)
    def test_commit_exception_no_post(self):
        events,args=self.setup()
        def fail(client):raise RuntimeError("database")
        args["mark_unknown"]=fail
        with self.assertRaises(LifecycleBlocked):execute_one(**args)
        self.assertNotIn("post",events)
    def test_network_timeout_never_retries(self):
        events,args=self.setup()
        def timeout(path,data):
            events.append("post")
            raise TimeoutError("ambiguous")
        args["post"]=timeout
        with self.assertRaisesRegex(LifecycleBlocked,"never_retry"):execute_one(**args)
        self.assertEqual(events,["read","commit_unknown","post"])
    def test_ack_commit_failure_never_reposts(self):
        events,args=self.setup();args["record_ack"]=lambda client,ack:False
        with self.assertRaisesRegex(LifecycleBlocked,"no_retry"):execute_one(**args)
        self.assertEqual(events,["read","commit_unknown","post"])
    def test_unknown_recovery_is_manual(self):
        self.assertEqual(recovery_action("unknown",None),"manual_broker_reconciliation_no_retry")

if __name__=="__main__":unittest.main()
