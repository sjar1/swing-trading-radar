import copy,unittest
from datetime import datetime,timedelta,timezone
from bot2_joint_timing_repair import calibrate,capture_provider,replay,provider_window,WAVES

UTC=timezone.utc
def ts(s):return datetime.fromisoformat(s).replace(tzinfo=UTC)
def fixtures():
    s=ts("2026-12-31T18:04:56"); rows=[]
    for k in range(2):
        for p,waves in WAVES.items():
            a=s+timedelta(minutes=15*k)
            for wave in waves:
                for i in wave:
                    rows.append(dict(name=("iex" if p=="iex" else "mm")+f"_{k}_{i}",provider="alpaca" if p=="iex" else "moomoo",
                      status="received",requested_at=a.isoformat(),received_at=(a+timedelta(seconds=.05 if p=="iex" else .95)).isoformat()))
                a+=timedelta(seconds=.05 if p=="iex" else .95)
    j=dict(version="bot2_joint_context_pilot_v1",status="completed_diagnostic_only",session="2026-12-31",
           finished_at="2026-12-31T18:40:01+00:00",snapshot_id="x",orders_submitted=0,admitted_for_execution=False,
           subscriptions_created=0,request_counts={"moomoo":8,"alpaca":26},requests=rows)
    p=dict(version="priority_parallel_snapshot_3_2_1_v1",status="complete_transport_snapshot",session="2026-12-31",
           snapshot_id="x",started="2026-12-31T16:26:26+00:00",completed="2026-12-31T16:26:26.709000+00:00",
           orders_submitted=0,execution_admitted=False,retries=0,attempted_requests=6,all_received_before_deadline=True)
    return j,p
def plan(j=None,p=None,**kw):
    x,y=fixtures()
    args=dict(evaluation_session="2027-01-04",locked_at="2026-12-31T19:15:00+00:00",joint_sha256="a"*64,parallel_sha256="b"*64);args.update(kw)
    return calibrate(j or x,p or y,**args)
class TimingTest(unittest.TestCase):
    def test_calibration(self):
        p=plan();self.assertEqual(p["leads_seconds"],{"iex":1.0,"moomoo":2.25})
        self.assertIsNone(replay(p)["iex"]["predicted_fresh_symbols"]);self.assertEqual(replay(p)["iex"]["before_deadline"],3)
    def test_future_and_same_session(self):
        for kw in [dict(evaluation_session="2026-12-31"),dict(locked_at="2026-12-31T17:00:00+00:00"),dict(locked_at="2027-01-04T12:00:00+00:00")]:
            with self.assertRaises(ValueError):plan(**kw)
    def test_missing_or_duplicate(self):
        for mutate in [lambda r:r.pop(),lambda r:r.append(copy.copy(r[0]))]:
            j,p=fixtures();mutate(j["requests"])
            with self.assertRaises(ValueError):plan(j,p)
    def test_wrong_source(self):
        j,p=fixtures();j["requests"][0]["provider"]="moomoo"
        with self.assertRaises(ValueError):plan(j,p)
    def test_reversed_time(self):
        j,p=fixtures();j["requests"][0]["received_at"]="2026-12-31T18:00:00+00:00"
        with self.assertRaises(ValueError):plan(j,p)
    def test_wrong_roster(self):
        j,p=fixtures();p["snapshot_id"]="wrong"
        with self.assertRaises(ValueError):plan(j,p)
    def test_tampered_plan(self):
        p=plan();p["leads_seconds"]["iex"]=.25
        with self.assertRaises(ValueError):provider_window(p,"iex",ts("2027-01-04T18:20:00"))
    def test_wrong_day(self):
        with self.assertRaises(ValueError):provider_window(plan(),"iex",ts("2026-12-31T19:20:00"))
    def exercise(self,provider,delta,fail=None):
        p=plan();d=ts("2027-01-04T18:20:00");now=[d-timedelta(seconds=5)];calls=[]
        def wait(t):now[0]=max(t,now[0])
        def read(i):
            calls.append(i)
            if i==fail:raise RuntimeError("failed")
            now[0]+=timedelta(seconds=delta)
            return {"ok":True}
        result=capture_provider(p,provider,d,clock=lambda:now[0],wait_until=wait,read=read,
                         run_wave=lambda wave,f:[f(i) for i in wave])
        return result,calls
    def test_bounded_iex(self):
        r,c=self.exercise("iex",.05);self.assertEqual(c,list(range(6)));self.assertEqual(r["missing_batches"],0)
    def test_bounded_moomoo(self):
        r,c=self.exercise("moomoo",.9);self.assertEqual(c,[0,1]);self.assertEqual(r["missing_batches"],0)
    def test_failed_wave_no_next_wave(self):
        r,c=self.exercise("iex",.05,fail=1);self.assertEqual(c,[0,1,2]);self.assertEqual(r["missing_batches"],4)
    def test_cutoff_equality_never_fresh(self):
        r,c=self.exercise("moomoo",2.25);self.assertEqual(c,[0]);self.assertEqual(r["missing_batches"],2)
    def test_late_no_retry(self):
        r,c=self.exercise("iex",1.2);self.assertEqual(c,[0]);self.assertEqual(r["missing_batches"],6)
if __name__=="__main__":unittest.main()
