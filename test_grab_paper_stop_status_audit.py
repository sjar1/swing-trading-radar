import unittest
from grab_paper_stop_status_audit import verify, CLIENT_ID
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked

ENV={"INTRADAY_PAPER_ORDERS":"0","GRAB_STOP_STATUS_AUDIT":"YES",
     "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"intraday","APCA_API_KEY_ID":"fake","APCA_API_SECRET_KEY":"fake"}
ORDER={"client_order_id":CLIENT_ID,"symbol":"GRAB","side":"sell","type":"stop","qty":"139",
       "stop_price":"2.65","time_in_force":"gtc","status":"new"}
def factory(order=ORDER):
    def make(*args):
        def transport(method,url):
            if method!="GET": raise AssertionError("write")
            if "/v2/account" in url: return {"id":"swing"}
            if "/v2/orders:by_client_order_id" in url: return order
            raise AssertionError(url)
        return transport
    return make
class TestStatus(unittest.TestCase):
    def test_valid(self): self.assertEqual(verify(ENV,factory()),"new")
    def test_no_authorization(self):
        with self.assertRaises(PaperReadOnlyBlocked): verify({},factory())
    def test_wrong_order(self):
        with self.assertRaises(PaperReadOnlyBlocked): verify(ENV,factory({**ORDER,"qty":"100"}))
    def test_rejected_status_reported(self):
        self.assertEqual(verify(ENV,factory({**ORDER,"status":"rejected"})),"rejected")
if __name__=="__main__": unittest.main()
