import unittest
from intraday_production_read_only_reconciliation import review,ProductionReconciliationBlocked
from intraday_paper_durable_order_evidence import PAPER
ORDER={"id":"broker-1","client_order_id":"intraday-one","status":"new"}
def run(*,record=("unknown",None),order=ORDER,**kwargs):
    calls=[]
    def read(client):
        calls.append(("db",client))
        return record
    def get(path):
        calls.append(("get",path))
        return order
    args=dict(read_intent=read,get=get,broker_base=PAPER,
              account_verified=True,client_order_id="intraday-one")
    args.update(kwargs)
    return calls,review(**args)
class ProductionReadOnlyReconciliationTests(unittest.TestCase):
    def test_unknown_observed(self):
        calls,r=run()
        self.assertEqual([c[0] for c in calls],["db","get"])
        self.assertFalse(r["retry_submission"])
    def test_accepted_match(self):
        _,r=run(record=("accepted","broker-1"))
        self.assertTrue(r["broker_id_consistent"])
    def test_filled_never_flat(self):
        _,r=run(record=("filled","broker-1"),order={**ORDER,"status":"filled"})
        self.assertFalse(r["protective_exit_verified"])
    def test_reserved_blocked_before_broker(self):
        calls=[]
        def read(client):
            calls.append("db")
            return ("reserved",None)
        with self.assertRaises(ProductionReconciliationBlocked):
            run(read_intent=read)
        self.assertEqual(calls,["db"])
    def test_missing_record(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(record=None)
    def test_invalid_record(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(record=("unknown",))
    def test_durable_mismatch(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(record=("accepted","different"))
    def test_missing_durable_broker_id(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(record=("accepted",None))
    def test_wrong_broker_client(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(order={**ORDER,"client_order_id":"other"})
    def test_broker_status_unknown(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(order={**ORDER,"status":"unrecognized"})
    def test_live_base_blocked(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(broker_base="https://api.alpaca.markets")
    def test_unverified_account_blocked(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(account_verified=False)
    def test_invalid_client(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(client_order_id="intraday-x&bad=1")
    def test_missing_adapter(self):
        with self.assertRaises(ProductionReconciliationBlocked):run(read_intent=None)
    def test_db_timeout(self):
        with self.assertRaisesRegex(ProductionReconciliationBlocked,"durable_intent_read_failed"):
            run(read_intent=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_broker_timeout(self):
        with self.assertRaisesRegex(ProductionReconciliationBlocked,"broker_reconciliation_ambiguous_no_retry"):
            run(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_no_database_writes(self):
        _,r=run()
        self.assertEqual(r["database_writes"],0)
    def test_no_broker_writes(self):
        _,r=run()
        self.assertEqual(r["broker_writes"],0)
        self.assertFalse(r["execution_enabled"])
    def test_no_account_exclusivity(self):
        _,r=run()
        self.assertFalse(r["account_exclusive_use_verified"])
    def test_pending_cancel_manual(self):
        _,r=run(order={**ORDER,"status":"pending_cancel"})
        self.assertTrue(r["manual_reconciliation_required"])
if __name__=="__main__":unittest.main()
