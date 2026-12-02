import unittest
from datetime import datetime,timezone
from swing_options_batch_safeguards import order_remaining_diagnostic,option_contract_diagnostic,risk_gate_summary

class TestBatchSafeguards(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
    def test_partial_fill(self):
        self.assertEqual(order_remaining_diagnostic([{"qty":"10","filled_qty":"3"}])["open_orders_partially_filled_count"],1)
    def test_invalid_overfill(self):
        self.assertEqual(order_remaining_diagnostic([{"qty":"10","filled_qty":"11"}])["open_orders_invalid_remaining_quantity_count"],1)
    def test_invalid_negative_fill(self):
        self.assertEqual(order_remaining_diagnostic([{"qty":"10","filled_qty":"-1"}])["open_orders_invalid_remaining_quantity_count"],1)
    def test_invalid_nan(self):
        self.assertEqual(order_remaining_diagnostic([{"qty":"NaN"}])["open_orders_invalid_remaining_quantity_count"],1)
    def test_fully_filled_open_order(self):
        self.assertEqual(order_remaining_diagnostic([{"qty":"10","filled_qty":"10"}])["open_orders_zero_remaining_quantity_count"],1)
    def test_empty_orders_not_certified(self):
        self.assertFalse(order_remaining_diagnostic([])["pending_order_reservations_verified"])
    def test_bad_order_payload(self):
        with self.assertRaises(ValueError):order_remaining_diagnostic([None])
    def test_valid_contract_still_unverified(self):
        r=option_contract_diagnostic([{"type":"call","expiration_date":"2027-01-15","underlying_symbol":"SPY","size":"100"}],"SPY",self.now)
        self.assertEqual(r["contracts_invalid_option_type_count"],0)
        self.assertFalse(r["contract_eligibility_verified"])
    def test_wrong_underlying(self):
        r=option_contract_diagnostic([{"type":"put","expiration_date":"2027-01-15","underlying_symbol":"AAPL","size":"100"}],"SPY",self.now)
        self.assertEqual(r["contracts_underlying_unverified_count"],1)
    def test_missing_multiplier(self):
        r=option_contract_diagnostic([{"type":"put","expiration_date":"2027-01-15","underlying_symbol":"SPY"}],"SPY",self.now)
        self.assertEqual(r["contracts_standard_multiplier_unverified_count"],1)
    def test_bad_expiry(self):
        r=option_contract_diagnostic([{"type":"put","expiration_date":"bad"}],"SPY",self.now)
        self.assertEqual(r["contracts_invalid_expiry_count"],1)
    def test_dte_outside_window(self):
        r=option_contract_diagnostic([{"type":"call","expiration_date":"2027-03-01"}],"SPY",self.now)
        self.assertEqual(r["contracts_outside_30_60_dte_count"],1)
    def test_invalid_type(self):
        r=option_contract_diagnostic([{"type":"straddle","expiration_date":"2027-01-15"}],"SPY",self.now)
        self.assertEqual(r["contracts_invalid_option_type_count"],1)
    def test_bad_contract_payload(self):
        with self.assertRaises(ValueError):option_contract_diagnostic([None],"SPY",self.now)
    def test_all_missing_gates_blocked(self):
        r=risk_gate_summary({})
        self.assertEqual(r["readiness_blocker_count"],8)
        self.assertFalse(r["execution_ready"])
    def test_all_true_still_no_execution(self):
        keys=risk_gate_summary({})["readiness_blocker_categories"]
        r=risk_gate_summary({k:True for k in keys})
        self.assertEqual(r["readiness_blocker_count"],0)
        self.assertFalse(r["orders_enabled"])
        self.assertFalse(r["execution_ready"])
    def test_nonboolean_gate_blocked(self):
        self.assertEqual(risk_gate_summary({"portfolio_risk_verified":"true"})["readiness_blocker_count"],8)
    def test_bad_summary_payload(self):
        with self.assertRaises(ValueError):risk_gate_summary(None)

if __name__=="__main__":unittest.main()
