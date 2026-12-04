"""Offline synthetic tests: no market data or broker calls."""
import importlib.util
from pathlib import Path
import unittest
import pandas as pd
spec=importlib.util.spec_from_file_location("monitor",Path(__file__).with_name("catalyst_pre_event.py"))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def bars():
    d=pd.bdate_range("2026-10-26",periods=30)
    return pd.DataFrame({"date":d,"open":[8.]*30,"high":[8.5]*30,
                         "low":[7.5]*30,"close":[8.]*30,"volume":[1000]*30})
class Tests(unittest.TestCase):
    def test_future_rows_cannot_change_asof(self):
        x=bars();date=str(x.iloc[20]["date"].date())
        a=mod.monitor(x,"2026-12-11",date)
        x.loc[21:,["close","high","volume"]]=[10.,11.,100000]
        b=mod.monitor(x,"2026-12-11",date)
        self.assertEqual(a,b)
    def test_volume_baseline_excludes_current(self):
        x=bars();x.loc[20,"volume"]=10000
        a=mod.monitor(x,"2026-12-11",str(x.iloc[20]["date"].date()))
        self.assertEqual(a["volume_vs_prior_20_session_median"],10.)
        self.assertTrue(a["signals"]["volume_expansion"])
    def test_missing_history_does_not_invent_signal(self):
        x=bars().iloc[:3]
        a=mod.monitor(x,"2026-12-11")
        self.assertIsNone(a["signals"]["volume_expansion"])
        self.assertIsNone(a["signals"]["ten_session_high_break"])
    def test_reject_event_day_as_pre_event(self):
        with self.assertRaises(ValueError):mod.monitor(bars(),"2026-12-11","2026-12-11")
    def test_historical_event_not_fabricated(self):
        r=mod.compare_events(bars(),["2026-12-11"])
        self.assertEqual(r["events"][0]["status"],"insufficient_observations")
    def test_reject_duplicate_date(self):
        x=bars();x.loc[1,"date"]=x.loc[0,"date"]
        with self.assertRaises(ValueError):mod.monitor(x,"2026-12-11")
if __name__=="__main__":unittest.main()
