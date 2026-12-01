import unittest
from decimal import Decimal
from intraday_alpaca_fill_parser import parse_fill,normalize_fills,FillParseBlocked

def fixture(**changes):
    value={"id":"fill-1","order_id":"order-1","symbol":"F",
      "side":"buy","qty":"1.25000000","price":"10.50",
      "transaction_time":"2026-12-01T15:00:00Z","activity_type":"FILL"}
    value.update(changes)
    return value

class FillParserTests(unittest.TestCase):
    def test_valid_fill(self):
        f=parse_fill(fixture(),"paper-account")
        self.assertEqual(f["quantity"],Decimal("1.25000000"))
        self.assertEqual(f["filled_at"].isoformat(),"2026-12-01T15:00:00+00:00")
    def test_nonfill_rejected(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(activity_type="DIV"),"a")
    def test_missing_order_id(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(order_id=""),"a")
    def test_invalid_side(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(side="hold"),"a")
    def test_zero_quantity(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(qty="0"),"a")
    def test_negative_price(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(price="-2"),"a")
    def test_nonfinite_amount(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(qty="NaN"),"a")
    def test_naive_timestamp(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(transaction_time="2026-12-01T15:00:00"),"a")
    def test_precision_excess(self):
        with self.assertRaises(FillParseBlocked):parse_fill(fixture(qty="0.123456789"),"a")
    def test_duplicate_fill(self):
        with self.assertRaises(FillParseBlocked):normalize_fills([fixture(),fixture()],"a")
    def test_multiple_fills(self):
        records=normalize_fills([fixture(),fixture(id="fill-2",side="sell")],"a")
        self.assertEqual(len(records),2)
    def test_empty_list_not_certification(self):
        self.assertEqual(normalize_fills([],"a"),[])
if __name__=="__main__":unittest.main()
