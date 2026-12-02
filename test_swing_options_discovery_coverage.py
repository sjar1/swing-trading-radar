import unittest
from datetime import datetime,timezone
from swing_options_discovery_coverage import discovery_coverage_diagnostic as d,audit_time_quality_diagnostic as t

class TestDiscoveryCoverage(unittest.TestCase):
    def c(self,symbol="SPY1"):
        return {"symbol":symbol}
    def test_basic_coverage_never_certified(self):
        r=d([self.c()],1,False,{"SPY1":{}})
        self.assertEqual(r["discovery_requested_symbols_without_snapshot_count"],0)
        self.assertFalse(r["discovery_contract_universe_complete"])
    def test_more_pages_flag(self):
        self.assertTrue(d([self.c()],3,True,{})["discovery_more_pages_indicated"])
    def test_missing_snapshot(self):
        self.assertEqual(d([self.c()],1,False,{})["discovery_requested_symbols_without_snapshot_count"],1)
    def test_unexpected_snapshot(self):
        self.assertEqual(d([],1,False,{"UNKNOWN":{}})["discovery_snapshot_symbols_not_requested_count"],1)
    def test_duplicate_contract(self):
        self.assertEqual(d([self.c(),self.c()],1,False,{})["discovery_duplicate_contract_symbols_count"],1)
    def test_missing_contract_symbol(self):
        self.assertEqual(d([self.c(None)],1,False,{})["discovery_missing_contract_symbols_count"],1)
    def test_blank_contract_symbol(self):
        self.assertEqual(d([self.c("")],1,False,{})["discovery_missing_contract_symbols_count"],1)
    def test_multiple_symbols(self):
        r=d([self.c("A"),self.c("B")],2,True,{"A":{}})
        self.assertEqual(r["discovery_requested_symbols_without_snapshot_count"],1)
    def test_invalid_contract(self):
        with self.assertRaises(ValueError):d([None],1,False,{})
    def test_invalid_pages(self):
        with self.assertRaises(ValueError):d([],0,False,{})
    def test_boolean_pages(self):
        with self.assertRaises(ValueError):d([],True,False,{})
    def test_invalid_more_flag(self):
        with self.assertRaises(ValueError):d([],1,"false",{})
    def test_invalid_snapshots(self):
        with self.assertRaises(ValueError):d([],1,False,None)
    def test_account_time_not_certified(self):
        r=t(datetime(2026,12,2,tzinfo=timezone.utc),{})
        self.assertFalse(r["account_data_freshness_verified"])
    def test_account_creation_is_not_freshness(self):
        r=t(datetime(2026,12,2,tzinfo=timezone.utc),{"created_at":"2026-12-01"})
        self.assertTrue(r["account_creation_timestamp_present"])
        self.assertFalse(r["account_data_freshness_verified"])
    def test_naive_clock(self):
        with self.assertRaises(ValueError):t(datetime(2026,12,2),{})
    def test_bad_account(self):
        with self.assertRaises(ValueError):t(datetime(2026,12,2,tzinfo=timezone.utc),None)

if __name__=="__main__":unittest.main()
