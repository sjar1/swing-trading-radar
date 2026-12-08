import unittest
from intraday_paper_protective_exit_evidence import review,ProtectiveExitEvidenceBlocked
PAPER="https://paper-api.alpaca.markets"
ORDER={"id":"exit-1","client_order_id":"intraday-exit-1","symbol":"AAPL",
       "order_class":"simple","status":"canceled","qty":"1","filled_qty":"0"}
def get(path):
    if path=="/v2/orders/exit-1":return dict(ORDER)
    if path.startswith("/v2/orders?"):return []
    if path=="/v2/positions":return [{"symbol":"AAPL","qty":"1","side":"long"}]
    raise AssertionError(path)
def run(**kw):
    args=dict(get=get,broker_base=PAPER,account_verified=True,
        expected_symbol="AAPL",attributed_qty="1",owned_order_ids=["exit-1"],
        expected_client_order_ids={"exit-1":"intraday-exit-1"},
        state="cancel_confirmed")
    args.update(kw)
    return review(**args)
class ProtectiveExitEvidenceTests(unittest.TestCase):
    def test_cancel_terminal_but_not_flat(self):
        r=run()
        self.assertTrue(r["cancellation_verified"])
        self.assertFalse(r["position_flat_verified"])
        self.assertFalse(r["executable_flatten_controller_verified"])
        self.assertEqual(r["broker_writes"],0)
    def test_unknown_cancel_remains_manual(self):
        self.assertTrue(run(state="cancel_unknown")["requires_manual_reconciliation"])
    def test_unknown_close_remains_manual(self):
        self.assertFalse(run(state="close_unknown")["position_flat_verified"])
    def test_live_base_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(broker_base="https://api.alpaca.markets")
    def test_unverified_account_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(account_verified=False)
    def test_missing_owned_orders_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(owned_order_ids=[])
    def test_invalid_state_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(state="flat_verified")
    def test_nonterminal_order_blocked(self):
        def pending(path):
            if path=="/v2/orders/exit-1":return {**ORDER,"status":"pending_cancel"}
            return get(path)
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(get=pending)
    def test_filled_not_canceled(self):
        def filled(path):
            if path=="/v2/orders/exit-1":return {**ORDER,"status":"filled","filled_qty":"1"}
            return get(path)
        with self.assertRaisesRegex(ProtectiveExitEvidenceBlocked,"cancellation_not_terminal"):run(get=filled)
    def test_order_identity_mismatch(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(expected_client_order_ids={"exit-1":"intraday-other"})
    def test_still_open_blocked(self):
        def open_order(path):
            if path.startswith("/v2/orders?"):return [{**ORDER,"status":"new"}]
            return get(path)
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(get=open_order)
    def test_broker_timeout_blocked(self):
        def timeout(_):raise TimeoutError()
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(get=timeout)
    def test_zero_snapshot_not_flat_proof(self):
        def empty(path):
            if path=="/v2/positions":return []
            return get(path)
        # A zero snapshot cannot certify fill history or a flatten executor.
        try:
            r=run(get=empty,attributed_qty="0")
        except ProtectiveExitEvidenceBlocked:
            return
        self.assertFalse(r["position_flat_verified"])
    def test_duplicate_ids_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(owned_order_ids=["exit-1","exit-1"])
    def test_missing_client_map_blocked(self):
        with self.assertRaises(ProtectiveExitEvidenceBlocked):run(expected_client_order_ids={})
if __name__=="__main__":unittest.main()
