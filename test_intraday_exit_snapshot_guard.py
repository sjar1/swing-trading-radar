import unittest
from intraday_exit_snapshot_guard import verify,SnapshotBlocked

def case():
    return dict(orders=[{"id":"o1","symbol":"AAPL"}],
        positions=[{"symbol":"AAPL","side":"long","qty":"1"}],
        owned_ids=["o1"],expected_symbol="AAPL",expected_qty="1")

class ExitSnapshotGuardTests(unittest.TestCase):
    def test_verified(self):
        self.assertTrue(verify(**case())["verified"])
    def test_nested_order(self):
        x=case();x["orders"][0]["legs"]=[{"id":"child"}]
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_other_symbol_order(self):
        x=case();x["orders"][0]["symbol"]="MSFT"
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_multiple_positions(self):
        x=case();x["positions"].append({"symbol":"MSFT","side":"long","qty":"1"})
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_short_position(self):
        x=case();x["positions"][0]["side"]="short"
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_unowned_order(self):
        x=case();x["owned_ids"]=[]
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_duplicate_order(self):
        x=case();x["orders"].append(dict(x["orders"][0]))
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_quantity_mismatch(self):
        x=case();x["expected_qty"]="2"
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_nonfinite_quantity(self):
        x=case();x["expected_qty"]="NaN"
        with self.assertRaises(SnapshotBlocked):verify(**x)
    def test_flat(self):
        x=case();x.update(positions=[],orders=[],expected_qty="0")
        self.assertEqual(verify(**x)["qty"],"0")

if __name__=="__main__":unittest.main()
