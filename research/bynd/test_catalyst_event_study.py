"""Offline synthetic tests for BYND catalyst event study."""
import importlib.util
from pathlib import Path
import unittest
import pandas as pd

spec=importlib.util.spec_from_file_location("catalyst",Path(__file__).with_name("catalyst_event_study.py"))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def sample():
    dates=pd.bdate_range("2026-11-09",periods=25)
    return pd.DataFrame({"date":dates,"open":[8.0]*25,"high":[8.5]*25,
                         "low":[7.5]*25,"close":[8.0]*25,"volume":[1000]*25})
class CatalystTests(unittest.TestCase):
    def test_no_future_event_data(self):
        x=sample()
        result=mod.study(x,"2026-12-14")
        self.assertEqual(result["status"],"not_evaluable")
    def test_neutral_completed_event(self):
        x=sample();event=x.iloc[-1]["date"]
        result=mod.study(x,str(event.date()))
        self.assertEqual(result["status"],"descriptive_scenarios_only")
        self.assertFalse(any(result["scenarios"].values()))
        self.assertEqual(result["observations"][-1]["offset_sessions"],0)
    def test_event_spike(self):
        x=sample();x.loc[24,["open","high","low","close","volume"]]=[8.0,9.5,8.0,9.0,5000]
        result=mod.study(x,str(x.iloc[-1]["date"].date()))
        self.assertTrue(result["scenarios"]["event_day_acceleration_observed"])
    def test_reject_invalid_bar(self):
        x=sample();x.loc[0,"high"]=7
        with self.assertRaises(ValueError):mod.study(x,str(x.iloc[-1]["date"].date()))
if __name__=="__main__":unittest.main()
