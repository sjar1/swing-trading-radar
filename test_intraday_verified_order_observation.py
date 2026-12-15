import unittest
from intraday_verified_order_observation import verify,ObservationBlocked

def sample():
    return dict(client_order_id="intraday-test",transport_ack={
        "client_order_id":"intraday-test","broker_order_id":"paper-1"},
        broker_order={"client_order_id":"intraday-test","id":"paper-1",
            "status":"accepted","side":"buy","asset_class":"us_equity",
            "order_class":"bracket","type":"limit","time_in_force":"day",
            "qty":"1","symbol":"AAPL"},account_verified=True)

class ObservationTests(unittest.TestCase):
    def test_matching_read_only_observation(self):
        r=verify(**sample())
        self.assertTrue(r["observation_verified"])
        self.assertEqual(r["broker_writes"],0)
        self.assertFalse(r["execution_enabled"])
    def test_mismatched_broker_id(self):
        x=sample();x["broker_order"]["id"]="different"
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_wrong_account(self):
        x=sample();x["account_verified"]=False
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_live_endpoint_rejected(self):
        x=sample();x["broker_base"]="https://api.alpaca.markets"
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_non_bracket_rejected(self):
        x=sample();x["broker_order"]["order_class"]="simple"
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_unexpected_qty_rejected(self):
        x=sample();x["broker_order"]["qty"]="2"
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_unknown_status_rejected(self):
        x=sample();x["broker_order"]["status"]="pending_replace"
        with self.assertRaises(ObservationBlocked):verify(**x)
    def test_receipt_client_mismatch(self):
        x=sample();x["transport_ack"]["client_order_id"]="intraday-other"
        with self.assertRaises(ObservationBlocked):verify(**x)

if __name__=="__main__":unittest.main()
