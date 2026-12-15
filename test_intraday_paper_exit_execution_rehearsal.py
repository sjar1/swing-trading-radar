import unittest
from intraday_paper_exit_execution_rehearsal import rehearse,ExitRehearsalBlocked,PAPER

ORDER={"id":"exit-1","client_order_id":"intraday-exit-1","symbol":"AAPL",
       "order_class":"simple","status":"canceled","qty":"1","filled_qty":"0"}
def get(path):
    if path=="/v2/orders/exit-1":return dict(ORDER)
    if path.startswith("/v2/orders?"):return []
    if path=="/v2/positions":return [{"symbol":"AAPL","qty":"1","side":"long"}]
    raise AssertionError(path)
def run(**kw):
    args=dict(get=get,broker_base=PAPER,account_verified=True,
        expected_symbol="AAPL",attributed_qty="1",
        owned_order_ids=["exit-1"],expected_client_order_ids={"exit-1":"intraday-exit-1"},
        state="cancel_unknown",history_complete=True,
        account_exclusive_use_verified=True,durable_attempt_observed=True)
    args.update(kw)
    return rehearse(**args)
class ExitExecutionRehearsalTests(unittest.TestCase):
    def test_cancel_unknown_never_executes(self):
        r=run()
        self.assertTrue(r["terminal_orders_verified"])
        self.assertFalse(r["execution_enabled"])
        self.assertFalse(r["flat_verified"])
        self.assertEqual(r["broker_writes"],0)
    def test_close_unknown_never_executes(self):
        r=run(state="close_unknown")
        self.assertFalse(r["retry_close"])
        self.assertTrue(r["manual_reconciliation_required"])
    def test_no_durable_attempt(self):
        with self.assertRaisesRegex(ExitRehearsalBlocked,"durable"):run(durable_attempt_observed=False)
    def test_no_account_exclusivity(self):
        with self.assertRaises(ExitRehearsalBlocked):run(account_exclusive_use_verified=False)
    def test_no_history(self):
        with self.assertRaises(ExitRehearsalBlocked):run(history_complete=False)
    def test_unverified_account(self):
        with self.assertRaises(ExitRehearsalBlocked):run(account_verified=False)
    def test_live_base(self):
        with self.assertRaises(ExitRehearsalBlocked):run(broker_base="https://api.alpaca.markets")
    def test_planned_not_authorized(self):
        with self.assertRaises(ExitRehearsalBlocked):run(state="planned")
    def test_cancel_confirmed_not_authorized(self):
        with self.assertRaises(ExitRehearsalBlocked):run(state="cancel_confirmed")
    def test_missing_order(self):
        with self.assertRaises(ExitRehearsalBlocked):run(get=lambda _:None)
    def test_timeout(self):
        def timeout(_):raise TimeoutError()
        with self.assertRaises(ExitRehearsalBlocked):run(get=timeout)
    def test_wrong_order_identity(self):
        with self.assertRaises(ExitRehearsalBlocked):run(expected_client_order_ids={"exit-1":"intraday-wrong"})
    def test_open_order(self):
        def open_order(path):
            if path.startswith("/v2/orders?"):return [{**ORDER,"status":"new"}]
            return get(path)
        with self.assertRaises(ExitRehearsalBlocked):run(get=open_order)
    def test_short_position(self):
        def short(path):
            if path=="/v2/positions":return [{"symbol":"AAPL","qty":"1","side":"short"}]
            return get(path)
        with self.assertRaises(ExitRehearsalBlocked):run(get=short)
    def test_never_certifies_flatten(self):
        self.assertFalse(run()["flatten_executor_verified"])
if __name__=="__main__":unittest.main()
