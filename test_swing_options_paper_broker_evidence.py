import unittest
from datetime import datetime,timezone
from swing_options_paper_broker_evidence import fetch_evidence,summarize_account,summarize_inventory
from swing_options_market_data_probe import PAPER
class BrokerEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.account={"options_approved_level":3,"options_trading_level":3,"equity":"10000",
                      "options_buying_power":"8000","buying_power":"9000","status":"ACTIVE",
                      "trading_blocked":False,"account_blocked":False}
        self.config={"max_options_trading_level":3,"suspend_trade":False}
        self.positions=[]
        self.orders=[]
    def summary(self):
        return summarize_account(self.account,self.config)
    def test_valid_level_three(self):
        self.assertTrue(self.summary()["level_3_spreads_supported"])
    def test_level_two(self):
        self.account["options_trading_level"]=2
        self.assertTrue(self.summary()["level_2_buy_calls_puts_supported"])
        self.assertFalse(self.summary()["level_3_spreads_supported"])
    def test_level_one(self):
        self.account["options_trading_level"]=1
        self.assertFalse(self.summary()["level_2_buy_calls_puts_supported"])
    def test_approved_mismatch(self):
        self.account["options_approved_level"]=1
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_maximum_mismatch(self):
        self.config["max_options_trading_level"]=1
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_bool_level(self):
        self.account["options_trading_level"]=True
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_missing_options_bp(self):
        self.account.pop("options_buying_power")
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_negative_equity(self):
        self.account["equity"]="-10"
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_nan_bp(self):
        self.account["options_buying_power"]="NaN"
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_trading_blocked(self):
        self.account["trading_blocked"]=True
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_account_blocked(self):
        self.account["account_blocked"]=True
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_suspended(self):
        self.config["suspend_trade"]=True
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_not_active(self):
        self.account["status"]="INACTIVE"
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_invalid_inventory(self):
        with self.assertRaises(ValueError):
            summarize_inventory(None,[])
    def test_inventory_incomplete_by_design(self):
        self.assertFalse(summarize_inventory([],[])["open_order_inventory_complete_verified"])
    def test_get_only_paths(self):
        paths=[]
        def fetch(url):
            paths.append(url)
            if url.endswith("/account"):return self.account
            if url.endswith("/configurations"):return self.config
            if url.endswith("/positions"):return self.positions
            if "/orders?" in url:return self.orders
            raise ValueError("Unexpected URL")
        s,raw=fetch_evidence(fetch,datetime(2026,12,2,tzinfo=timezone.utc))
        self.assertTrue(s["broker_data_connected"])
        self.assertFalse(s["orders_enabled"])
        self.assertFalse(s["execution_ready"])
        self.assertEqual(len(paths),4)
        self.assertTrue(all(p.startswith(PAPER+"/v2/") for p in paths))
        self.assertTrue(all("/orders?" not in p or "status=open" in p for p in paths))
        self.assertNotIn("account",s)
        self.assertEqual(raw["account"],self.account)
    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            fetch_evidence(lambda _:None,datetime(2026,12,2))

    def test_missing_optional_max_does_not_fake_block(self):
        self.config.pop("max_options_trading_level")
        result=self.summary()
        self.assertTrue(result["account_active_and_unblocked"])
        self.assertTrue(result["effective_options_level_verified"])
        self.assertFalse(result["configuration_max_options_level_verified"])
        self.assertIsNone(result["max_options_trading_level"])
        self.assertTrue(result["paper_account_evidence_valid"])
    def test_missing_max_with_actual_account_block(self):
        self.config.pop("max_options_trading_level")
        self.account["account_blocked"]=True
        result=self.summary()
        self.assertFalse(result["account_active_and_unblocked"])
        self.assertFalse(result["paper_account_evidence_valid"])
    def test_missing_suspend_trade_flag_fails_closed(self):
        self.config.pop("suspend_trade")
        self.assertFalse(self.summary()["account_active_and_unblocked"])
        self.assertFalse(self.summary()["paper_account_evidence_valid"])
    def test_invalid_max_present_blocks_inconsistent_effective_level(self):
        self.config["max_options_trading_level"]=1
        result=self.summary()
        self.assertFalse(result["effective_options_level_verified"])
        self.assertFalse(result["paper_account_evidence_valid"])
    def test_approved_level_missing_keeps_account_block_separate(self):
        self.account.pop("options_approved_level")
        result=self.summary()
        self.assertTrue(result["account_active_and_unblocked"])
        self.assertFalse(result["paper_account_evidence_valid"])
if __name__=="__main__":unittest.main()
