import unittest
from intraday_paper_order_identity_reconciler import inspect,BrokerReconciliationBlocked,PAPER

ORDER={"id":"broker-1","client_order_id":"intraday-one","status":"new"}
def run(**overrides):
    values=dict(get=lambda path:dict(ORDER),broker_base=PAPER,
        account_verified=True,history_complete=True,
        client_order_id="intraday-one",durable_state="unknown",
        durable_broker_id=None,broker_orders=[dict(ORDER)])
    values.update(overrides)
    return inspect(**values)
class PaperOrderReconcilerTests(unittest.TestCase):
    def test_matching_order_still_manual_review(self):
        result=run()
        self.assertTrue(result["individual_order_verified"])
        self.assertTrue(result["manual_review_required"])
        self.assertFalse(result["retry_submission"])
        self.assertEqual(result["broker_writes"],0)
    def test_nonpaper_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(broker_base="https://api.alpaca.markets")
    def test_unverified_account_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(account_verified=False)
    def test_incomplete_history_blocked_before_get(self):
        def forbidden(_):raise AssertionError("should not GET")
        with self.assertRaises(BrokerReconciliationBlocked):run(history_complete=False,get=forbidden)
    def test_missing_individual_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(get=lambda _:None)
    def test_wrong_individual_id_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(get=lambda _:{**ORDER,"id":"different"})
    def test_wrong_individual_client_id_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(get=lambda _:{**ORDER,"client_order_id":"intraday-other"})
    def test_wrong_individual_status_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(get=lambda _:{**ORDER,"status":"filled"})
    def test_duplicate_history_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(broker_orders=[ORDER,ORDER])
    def test_missing_history_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(broker_orders=[])
    def test_durable_id_mismatch_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(durable_broker_id="wrong")
    def test_reserved_state_with_broker_order_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(durable_state="reserved")
    def test_get_error_blocked(self):
        def fail(_):raise TimeoutError()
        with self.assertRaisesRegex(BrokerReconciliationBlocked,"ambiguous"):run(get=fail)
    def test_bad_client_id_blocked(self):
        with self.assertRaises(BrokerReconciliationBlocked):run(client_order_id="intraday-/bad")
    def test_never_certifies_exits(self):
        result=run()
        self.assertFalse(result["protective_exit_verified"])
        self.assertFalse(result["account_exclusive_use_verified"])
        self.assertFalse(result["execution_enabled"])
if __name__=="__main__":unittest.main()
