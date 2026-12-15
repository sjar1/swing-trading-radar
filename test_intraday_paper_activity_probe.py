"""Offline tests for bounded manual PAPER history retrieval; no network."""
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
import intraday_paper_activity_probe as probe
from intraday_paper_activity_reader import ActivityHistoryBlocked

ACCOUNT={"id":"uuid-1","account_number":"ABC123","status":"ACTIVE"}

class HistoricalProbeTests(unittest.TestCase):
    def test_seven_day_history_with_actual_fill_shape(self):
        paths=[]
        def fake_api(base,path):
            paths.append(path)
            if path=="/v2/account":return ACCOUNT.copy()
            return [dict(id="event-1",order_id="order-1",symbol="F",side="buy",qty="1")]
        env={"ALPACA_INTRADAY_API_KEY":"fake","ALPACA_INTRADAY_API_SECRET":"fake",
             "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"ABC123",
             "INTRADAY_ACTIVITY_LOOKBACK_DAYS":"7"}
        with patch.dict(os.environ,env),patch.object(probe,"api",side_effect=fake_api):
            result=probe.run()
        self.assertEqual(result["fill_count"],1)
        self.assertEqual(result["lookback_days"],7)
        self.assertFalse(result["account_history_complete"])
        self.assertEqual(result["broker_writes"],0)
        self.assertEqual(len([p for p in paths if "/activities/FILL?" in p]),1)
    def test_bad_lookback_blocks_before_api(self):
        env={"ALPACA_INTRADAY_API_KEY":"fake","ALPACA_INTRADAY_API_SECRET":"fake",
             "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"ABC123",
             "INTRADAY_ACTIVITY_LOOKBACK_DAYS":"365"}
        with patch.dict(os.environ,env),patch.object(probe,"api",return_value=ACCOUNT):
            with self.assertRaisesRegex(ActivityHistoryBlocked,"invalid_lookback_days"):
                probe.run()
    def test_account_mismatch_blocks(self):
        env={"ALPACA_INTRADAY_API_KEY":"fake","ALPACA_INTRADAY_API_SECRET":"fake",
             "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"wrong",
             "INTRADAY_ACTIVITY_LOOKBACK_DAYS":"7"}
        with patch.dict(os.environ,env),patch.object(probe,"api",return_value=ACCOUNT):
            with self.assertRaisesRegex(ActivityHistoryBlocked,"account_identity_mismatch"):
                probe.run()
    def test_unchanged_default_one_day(self):
        env={"ALPACA_INTRADAY_API_KEY":"fake","ALPACA_INTRADAY_API_SECRET":"fake",
             "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID":"uuid-1"}
        with patch.dict(os.environ,env):
            os.environ.pop("INTRADAY_ACTIVITY_LOOKBACK_DAYS",None)
            with patch.object(probe,"api",side_effect=lambda base,path:ACCOUNT if path=="/v2/account" else []):
                result=probe.run()
        self.assertEqual(result["lookback_days"],1)
if __name__=="__main__":unittest.main()
