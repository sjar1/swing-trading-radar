import unittest
from unittest.mock import patch
from intraday_durable_exit_read_only_review import inspect,DurableExitReviewBlocked,PAPER
OBS={"terminal_orders_verified":True,"cancellation_verified":True,"observed_qty":"1"}
def run(*,row=("cancel_unknown",1),observation=OBS,**overrides):
    calls=[]
    def read(exit_id):
        calls.append(("db",exit_id))
        return row
    def get(path):
        calls.append(("get",path))
        return {}
    args=dict(read_exit=read,get=get,broker_base=PAPER,account_verified=True,
              exit_id="intraday-exit-1",expected_symbol="AAPL",attributed_qty="1",
              owned_order_ids=["order-1"],
              expected_client_order_ids={"order-1":"intraday-child-1"})
    args.update(overrides)
    with patch("intraday_durable_exit_read_only_review.review_exit",return_value=observation):
        return calls,inspect(**args)
class DurableExitReadOnlyTests(unittest.TestCase):
    def test_observed_exit(self):
        calls,r=run()
        self.assertEqual(calls[0][0],"db")
        self.assertEqual(r["durable_version"],1)
    def test_cancel_unknown_no_retry(self):
        _,r=run()
        self.assertFalse(r["retry_cancel"])
    def test_close_unknown_no_retry(self):
        _,r=run(row=("close_unknown",2))
        self.assertFalse(r["retry_close"])
    def test_cancel_confirmed(self):
        _,r=run(row=("cancel_confirmed",3))
        self.assertTrue(r["cancellation_verified"])
    def test_observed_quantity_not_flat(self):
        _,r=run(observation={**OBS,"observed_qty":"0"})
        self.assertFalse(r["position_flat_verified"])
    def test_no_execution(self):
        _,r=run()
        self.assertFalse(r["execution_enabled"])
    def test_no_writes(self):
        _,r=run()
        self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
    def test_not_exclusive(self):
        _,r=run()
        self.assertFalse(r["account_exclusive_use_verified"])
    def test_invalid_broker_base(self):
        with self.assertRaises(DurableExitReviewBlocked):run(broker_base="https://api.alpaca.markets")
    def test_unverified_account(self):
        with self.assertRaises(DurableExitReviewBlocked):run(account_verified=False)
    def test_missing_reader(self):
        with self.assertRaises(DurableExitReviewBlocked):run(read_exit=None)
    def test_invalid_exit_id(self):
        with self.assertRaises(DurableExitReviewBlocked):run(exit_id="wrong")
    def test_missing_record(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=None)
    def test_bad_record(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=("cancel_unknown",))
    def test_planned_state_blocked(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=("planned",0))
    def test_terminal_state_blocked(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=("flat_verified",4))
    def test_negative_version(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=("cancel_unknown",-1))
    def test_boolean_version(self):
        with self.assertRaises(DurableExitReviewBlocked):run(row=("cancel_unknown",True))
    def test_db_timeout(self):
        with self.assertRaisesRegex(DurableExitReviewBlocked,"durable_exit_read_failed"):
            run(read_exit=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_protective_review_failure(self):
        with patch("intraday_durable_exit_read_only_review.review_exit",side_effect=__import__("intraday_paper_protective_exit_evidence").ProtectiveExitEvidenceBlocked("bad")):
            with self.assertRaisesRegex(DurableExitReviewBlocked,"protective_exit_observation_ambiguous"):
                inspect(read_exit=lambda _:("cancel_unknown",0),get=lambda _:None,
                    broker_base=PAPER,account_verified=True,exit_id="intraday-x",
                    expected_symbol="AAPL",attributed_qty="1",owned_order_ids=["o"],
                    expected_client_order_ids={"o":"intraday-c"})
if __name__=="__main__":unittest.main()
