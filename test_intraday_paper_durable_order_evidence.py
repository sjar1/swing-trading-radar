import unittest
from intraday_paper_durable_order_evidence import inspect,DurableEvidenceBlocked,PAPER
ORDER={"id":"broker-1","client_order_id":"intraday-one","status":"new"}
def run(*,order=ORDER,**overrides):
    calls=[]
    def get(path):
        calls.append(path)
        return order
    args=dict(get=get,broker_base=PAPER,account_verified=True,
              client_order_id="intraday-one",durable_state="unknown",
              durable_broker_id=None)
    args.update(overrides)
    return calls,inspect(**args)
class DurableOrderEvidenceTests(unittest.TestCase):
    def test_unknown_observed_no_retry(self):
        calls,r=run()
        self.assertEqual(len(calls),1)
        self.assertFalse(r["retry_submission"])
        self.assertFalse(r["execution_enabled"])
    def test_persisted_identity_match(self):
        _,r=run(durable_state="accepted",durable_broker_id="broker-1")
        self.assertTrue(r["durable_id_consistent"])
    def test_unknown_does_not_certify_history(self):
        _,r=run()
        self.assertFalse(r["account_history_complete"])
        self.assertFalse(r["protective_exit_verified"])
    def test_filled_not_flat(self):
        _,r=run(order={**ORDER,"status":"filled"})
        self.assertFalse(r["position_attribution_certified"])
    def test_live_base_rejected(self):
        with self.assertRaises(DurableEvidenceBlocked):run(broker_base="https://api.alpaca.markets")
    def test_account_unverified(self):
        with self.assertRaises(DurableEvidenceBlocked):run(account_verified=False)
    def test_bad_client_id(self):
        with self.assertRaises(DurableEvidenceBlocked):run(client_order_id="intraday-a&x=1")
    def test_wrong_client_id(self):
        with self.assertRaises(DurableEvidenceBlocked):run(order={**ORDER,"client_order_id":"other"})
    def test_missing_broker_id(self):
        with self.assertRaises(DurableEvidenceBlocked):run(order={**ORDER,"id":""})
    def test_broker_id_mismatch(self):
        with self.assertRaises(DurableEvidenceBlocked):run(durable_state="accepted",durable_broker_id="other")
    def test_missing_persisted_id(self):
        with self.assertRaises(DurableEvidenceBlocked):run(durable_state="accepted")
    def test_invalid_durable_state(self):
        with self.assertRaises(DurableEvidenceBlocked):run(durable_state="reserved")
    def test_unknown_broker_status(self):
        with self.assertRaises(DurableEvidenceBlocked):run(order={**ORDER,"status":"mystery"})
    def test_read_timeout_blocks(self):
        with self.assertRaisesRegex(DurableEvidenceBlocked,"broker_lookup_ambiguous_no_retry"):
            run(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_no_broker_writes(self):
        calls,r=run()
        self.assertTrue(all(x.startswith("/v2/orders:by_client_order_id?") for x in calls))
        self.assertEqual(r["broker_writes"],0)
    def test_no_database_writes(self):
        _,r=run()
        self.assertEqual(r["database_writes"],0)
    def test_pending_cancel_not_confirmed(self):
        _,r=run(order={**ORDER,"status":"pending_cancel"})
        self.assertTrue(r["manual_reconciliation_required"])
    def test_terminal_status_not_flat(self):
        _,r=run(order={**ORDER,"status":"canceled"})
        self.assertFalse(r["protective_exit_verified"])
if __name__=="__main__":unittest.main()
