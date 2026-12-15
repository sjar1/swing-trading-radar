import unittest
from intraday_exit_fill_history import reconcile_exit_fills,ExitFillBlocked

def data(**changes):
    d=dict(broker_base="https://paper-api.alpaca.markets",account_verified=True,
      history_complete=True,expected_symbol="AAPL",starting_qty="2",
      observed_qty="1",owned_orders=[dict(id="o1",client_order_id="intraday-exit1",
      symbol="AAPL",side="sell",qty="2",filled_qty="1")],
      fill_events=[dict(event_id="f1",order_id="o1",client_order_id="intraday-exit1",
      symbol="AAPL",side="sell",qty="1")])
    d.update(changes)
    return d

class ExitFillHistoryTests(unittest.TestCase):
    def test_partial_fill_matches(self):
        r=reconcile_exit_fills(**data())
        self.assertTrue(r["exit_fill_consistent"])
        self.assertFalse(r["flat_verified"])
        self.assertEqual(r["broker_writes"],0)
    def test_full_flat_still_not_certified(self):
        r=reconcile_exit_fills(**data(observed_qty="0",
          owned_orders=[dict(id="o1",client_order_id="intraday-exit1",
          symbol="AAPL",side="sell",qty="2",filled_qty="2")],
          fill_events=[dict(event_id="f1",order_id="o1",client_order_id="intraday-exit1",
          symbol="AAPL",side="sell",qty="2")]))
        self.assertFalse(r["flat_verified"])
    def test_incomplete_history_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(history_complete=False))
    def test_live_endpoint_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(broker_base="https://api.alpaca.markets"))
    def test_duplicate_fill_blocks(self):
        f=data()["fill_events"][0]
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(fill_events=[f,f]))
    def test_unowned_fill_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(fill_events=[dict(data()["fill_events"][0],order_id="foreign")]))
    def test_wrong_side_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(fill_events=[dict(data()["fill_events"][0],side="buy")]))
    def test_fill_total_mismatch_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(fill_events=[dict(data()["fill_events"][0],qty="0.5")]))
    def test_position_delta_mismatch_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(observed_qty="2"))
    def test_position_increase_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(observed_qty="3"))
    def test_nan_blocks(self):
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(starting_qty="NaN"))
    def test_duplicate_orders_blocks(self):
        o=data()["owned_orders"][0]
        with self.assertRaises(ExitFillBlocked):reconcile_exit_fills(**data(owned_orders=[o,o]))
if __name__=="__main__":unittest.main()
