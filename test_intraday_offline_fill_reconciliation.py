import unittest
from intraday_offline_fill_reconciliation import reconcile,ReconciliationBlocked
F={"fill_id":"f1","order_id":"o1","symbol":"F","side":"buy","quantity":2}
class ReconcileTests(unittest.TestCase):
    def test_matching_snapshots_still_fail_closed(self):
        r=reconcile([F],[F],{"F":2},{"F":2})
        self.assertEqual(r["missing_fill_ids"],[])
        self.assertFalse(r["independent_reconciliation_verified"])
        self.assertFalse(r["execution_enabled"])
    def test_missing_fill(self):
        self.assertEqual(reconcile([F],[],{}, {})["missing_fill_ids"],["f1"])
    def test_unexpected_ledger_fill(self):
        self.assertEqual(reconcile([],[F],{}, {})["unexpected_fill_ids"],["f1"])
    def test_fill_mismatch(self):
        altered=dict(F,quantity=3)
        self.assertEqual(reconcile([F],[altered],{}, {})["mismatched_fill_ids"],["f1"])
    def test_position_mismatch(self):
        self.assertEqual(reconcile([],[],{"F":2},{"F":1})["position_mismatch_symbols"],["F"])
    def test_duplicate_fill_rejected(self):
        with self.assertRaises(ReconciliationBlocked):reconcile([F,F],[],{}, {})
    def test_invalid_quantity_rejected(self):
        with self.assertRaises(ReconciliationBlocked):reconcile([dict(F,quantity=True)],[],{}, {})
    def test_invalid_position_rejected(self):
        with self.assertRaises(ReconciliationBlocked):reconcile([],[],{"F":True},{})
if __name__=="__main__":unittest.main()
