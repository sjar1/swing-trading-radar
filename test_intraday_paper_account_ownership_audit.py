import unittest
from intraday_paper_account_ownership_audit import audit,OwnershipAuditBlocked,PAPER
ACCOUNT={"id":"paper-1","status":"ACTIVE","trading_blocked":False,"account_blocked":False}
ORDER={"id":"order-1","client_order_id":"intraday-1","symbol":"AAPL"}
POSITION={"symbol":"AAPL","qty":"1","side":"long"}
def run(*,orders=None,positions=None,account=None,**overrides):
    calls=[]
    def get(path):
        calls.append(path)
        return {"/v2/account":ACCOUNT if account is None else account,
                "/v2/orders?status=open&limit=500&nested=true": [] if orders is None else orders,
                "/v2/positions":[] if positions is None else positions}[path]
    args=dict(get=get,broker_base=PAPER,expected_account_id="paper-1",
              owned_client_order_ids=["intraday-1"],owned_order_ids=["order-1"],
              owned_symbols=["AAPL"])
    args.update(overrides)
    return calls,audit(**args)
class OwnershipAuditTests(unittest.TestCase):
    def test_empty_snapshot_not_certified(self):
        _,r=run()
        self.assertEqual(r["status"],"SNAPSHOT_NO_VISIBLE_CONFLICT")
        self.assertFalse(r["account_exclusive_use_verified"])
        self.assertFalse(r["safe_to_trade"])
    def test_owned_order_not_certified(self):
        _,r=run(orders=[ORDER],positions=[POSITION])
        self.assertFalse(r["position_attribution_certified"])
    def test_foreign_order_detected(self):
        _,r=run(orders=[{**ORDER,"id":"foreign"}])
        self.assertEqual(r["foreign_open_order_ids"],["foreign"])
    def test_foreign_client_id_detected(self):
        _,r=run(orders=[{**ORDER,"client_order_id":"swing-1"}])
        self.assertEqual(r["status"],"OWNERSHIP_CONFLICT_DETECTED")
    def test_other_symbol_position_detected(self):
        _,r=run(positions=[{"symbol":"MSFT"}])
        self.assertEqual(r["unmatched_position_symbols"],["MSFT"])
    def test_matching_symbol_position_not_attributed(self):
        _,r=run(positions=[POSITION])
        self.assertFalse(r["position_attribution_certified"])
    def test_live_endpoint_blocked(self):
        with self.assertRaises(OwnershipAuditBlocked):run(broker_base="https://api.alpaca.markets")
    def test_wrong_account_blocked(self):
        with self.assertRaises(OwnershipAuditBlocked):run(expected_account_id="other")
    def test_blocked_account_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(account={**ACCOUNT,"trading_blocked":True})
    def test_missing_account_flags_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(account={"id":"paper-1","status":"ACTIVE"})
    def test_duplicate_order_id_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(orders=[ORDER,ORDER])
    def test_duplicate_client_id_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(orders=[ORDER,{**ORDER,"id":"order-2"}])
    def test_missing_order_identity_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(orders=[{"id":"x"}])
    def test_duplicate_position_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(positions=[POSITION,POSITION])
    def test_unverified_manifest_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(owned_client_order_ids=["swing-1"])
    def test_no_broker_writes(self):
        calls,r=run(orders=[ORDER])
        self.assertEqual(len(calls),3)
        self.assertTrue(all(x.startswith("/v2/") for x in calls))
        self.assertEqual(r["broker_writes"],0)
    def test_broker_read_failure(self):
        def fail(_):raise TimeoutError()
        with self.assertRaises(OwnershipAuditBlocked):run(get=fail)
    def test_snapshot_limit_rejected(self):
        with self.assertRaises(OwnershipAuditBlocked):run(orders=[{**ORDER,"id":str(i),"client_order_id":str(i)} for i in range(500)])
if __name__=="__main__":unittest.main()
