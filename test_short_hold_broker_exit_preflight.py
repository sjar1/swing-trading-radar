import unittest
from short_hold_broker_exit_preflight import preflight

class BrokerExitPreflightTests(unittest.TestCase):
    def position(self):
        return {"symbol": "TEST", "qty": "10"}

    def orders(self, linked=True):
        return [
            {"symbol":"TEST","side":"sell","id":"stop-1","type":"stop",
             "status":"new","qty":"10","filled_qty":"0",
             "parent_order_id":"bracket-1" if linked else None},
            {"symbol":"TEST","side":"sell","id":"target-1","type":"limit",
             "status":"new","qty":"10","filled_qty":"0",
             "parent_order_id":"bracket-1" if linked else None},
        ]

    def metadata(self):
        return {"TEST":{"status":"filled","entry_filled_at":"2026-12-01T15:00:00+00:00"}}

    def test_linked_complete_bracket_is_review_only(self):
        result=preflight(self.position(),self.orders(),self.metadata())
        self.assertTrue(result["preflight_passed"])
        self.assertFalse(result["automatic_exit_enabled"])
        self.assertEqual(result["orders_submitted"],0)

    def test_unlinked_bracket_fails_closed(self):
        result=preflight(self.position(),self.orders(False),self.metadata())
        self.assertIn("bracket_relationship_not_broker_verified",result["reasons"])

    def test_partial_fill_blocks(self):
        orders=self.orders()
        orders[0]["filled_qty"]="2"
        result=preflight(self.position(),orders,self.metadata())
        self.assertIn("exit_quantity_or_partial_fill_mismatch",result["reasons"])

    def test_partial_entry_blocks(self):
        result=preflight(self.position(),self.orders(),
                         {"TEST":{"status":"partially_filled","entry_filled_at":None}})
        self.assertIn("unconfirmed_or_partial_entry_fill",result["reasons"])

    def test_missing_stop_blocks(self):
        result=preflight(self.position(),self.orders()[1:],self.metadata())
        self.assertIn("bracket_exit_pair_not_uniquely_visible",result["reasons"])

if __name__=="__main__":
    unittest.main()
