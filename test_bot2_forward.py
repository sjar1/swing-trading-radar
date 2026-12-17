import unittest
from unittest.mock import patch
import bot2_forward as f


class Forward(unittest.TestCase):
    def setUp(self):
        self.start=f.datetime(2026,12,18,9,30,tzinfo=f.r.NY)
        self.history=[list(x) for x in f.SEED]

    def test_block(self):
        with patch.dict(f.os.environ,INTRADAY_PAPER_ORDERS="1"):
            with self.assertRaises(ValueError):
                f.run(self.start)

    def test_latency(self):
        self.assertEqual(f.observe(self.start,self.start,"sip",self.history)["status"],"waiting")

    def test_cutoff_and_learning(self):
        t=self.start+f.timedelta(hours=1)
        market=dict(advancing=4,returns={"IWM":.01},breadth=.6,relative=.1,volatility=.001)
        def data(*args):
            return {s:{t:dict(v=1,h=10,l=10,c=10)} for s in ["A",*f.r.PROXIES]}
        def candidates(*args):
            return {t:[dict(symbol="A",entry=10,stop=9.9,target=10.2,qty=10)]}
        with patch.object(f,"bars",side_effect=data) as fetch, patch.object(f.r,"opportunities",side_effect=candidates), patch.object(f.r,"decision_context",return_value=market), patch.object(f.r,"quote_pair",return_value=({"bp":9.99,"ap":10},None,"ok")), patch.object(f.r,"shadow_result",return_value=dict(outcome="target",gross_r=2,net=1.8)):
            f.observe(self.start,t+f.timedelta(minutes=22),"sip",self.history)
            self.assertEqual(fetch.call_args.args[1],t+f.timedelta(minutes=1))
            self.assertEqual(self.history[1][0],60)
            day=f.observe(self.start,t+f.timedelta(hours=7),"sip",self.history)
            self.assertEqual(day["rows"][0]["history_count"],60)
            self.assertEqual(day["rows"][0]["signal"],"qualified")
            self.assertEqual(self.history[1][0],61)

    def test_older_gap_only(self):
        stamp=self.start+f.timedelta(minutes=30)
        def check(skip):
            bars=[dict(t=(self.start+f.timedelta(minutes=i)).isoformat()) for i in range(31) if i not in skip]
            return f.r.coverage_trial("gapped_recent_signal_window",bars,self.start,stamp)
        self.assertTrue(check({18}))
        self.assertFalse(check({28}))
        self.assertFalse(check({18,19}))

    def test_breakout_requires_two_and_close(self):
        checks=dict(level=10,hold=True,volume=True,finish=False)
        self.assertTrue(f.r.breakout_trial_pass(checks,dict(c=10.01)))
        self.assertFalse(f.r.breakout_trial_pass(checks,dict(c=10)))
        self.assertFalse(f.r.breakout_trial_pass(dict(checks,volume=False),dict(c=11)))

    def test_second_confirmation(self):
        prior = dict(h=10,l=9.98,c=10,v=500)
        first = dict(h=10.06,l=10,c=10.05,v=1000)
        wait = dict(h=10.06,l=10,c=10.04,v=400)
        later = dict(h=10.1,l=10.04,c=10.1,v=600)
        signal = dict(price=10.05,stop=9.95)
        check = f.r.second_confirmation
        bars = [prior]*21+[first,wait]
        self.assertIsNone(check(bars,signal,None))
        self.assertIsNone(check(bars,signal,dict(later,v=100)))
        self.assertIsNone(check(bars[:-1]+[dict(wait,l=9.99)],signal,later))
        with patch.object(f.r,"plan",return_value={"qty":5,"stop_loss":{"stop_price":9.95}}):
            self.assertEqual(check(bars,signal,later)["entry"],10.1)

    def test_patterns(self):
        bars=[dict(c=10,h=10.01,l=9.96,v=100,o=9.98) for i in range(22)]
        bars[-1].update(c=10.1,h=10.11,l=10,v=200)
        self.assertEqual(f.setups(bars,10.04,10.05),["vwap_reclaim","opening_range","tight_range"])
        bars[-1]["v"]=90
        self.assertFalse(f.setups(bars,10.04,10.05))
        bars[-1]["v"]=200
        bars[-9]["l"]=9.90
        self.assertEqual(f.setups(bars,9.95,None),["higher_low","tight_range"])

    def test_independent_overlap(self):
        rows={self.start+f.timedelta(minutes=i):dict(t=(self.start+f.timedelta(minutes=i)).isoformat(),
              c=10,h=10.01,l=9.96,v=100,o=9.98) for i in range(23)}
        rows[self.start+f.timedelta(minutes=21)].update(c=10.1,h=10.11,l=10,v=200)
        rows[self.start+f.timedelta(minutes=22)].update(c=10.12,h=10.13,l=10.08)
        batches={}
        counts=f.r.Counter()
        f.independent(self.start,{"A":rows},batches,counts)
        f.independent(self.start,{"A":rows},batches,counts)
        self.assertEqual(counts["overlap"],1)
        self.assertEqual(len(batches[self.start+f.timedelta(minutes=23)]),1)


class Turnover(unittest.TestCase):
    def sample(self, symbol="A", minute=0, duration=1, **kw):
        stamp=f.datetime(2026,12,17,10,tzinfo=f.r.NY)+f.timedelta(minutes=minute)
        return dict(dict(symbol=symbol,decision=stamp.isoformat(),entry=10,qty=40,stop=9.9,
                         target=10.3,signal="qualified",cost=.02,net=11.2,outcome="target",
                         exit_minute=(stamp+f.timedelta(minutes=duration)).isoformat()),**kw)

    def test_simultaneous(self):
        rows=[self.sample(x) for x in "FEDCBA"]
        x=f.portfolio(dict(rows=rows))
        self.assertEqual(x["slots"],5)
        self.assertEqual(x["peak"],200000)
        self.assertEqual(x["counts"],{"capacity":1})
        self.assertEqual([c["symbol"] for c in x["closed"]],list("ABCDE"))

    def test_recycling(self):
        x=f.portfolio(dict(rows=[self.sample(minute=i) for i in range(60)]))
        self.assertEqual(len(x["closed"]),30)
        self.assertEqual(x["counts"],{"duplicate":30})

    def test_unknown_and_no_fill(self):
        for outcome,count in [("missing_update",0),("missing_bar",0),("pending_or_gap",0),
                              ("ask_outside_limit",1),("open_outside_limit",1)]:
            a=self.sample(outcome=outcome)
            del a["net"],a["exit_minute"]
            self.assertEqual(len(f.portfolio(dict(rows=[a,self.sample(minute=10)]))["closed"]),count)

    def test_limits(self):
        x=f.portfolio(dict(rows=[self.sample(qty=41),self.sample(stop=9),self.sample(net=-95),
                                 self.sample(minute=3)]))
        self.assertEqual(x["counts"],{"size":2,"loss_budget":1})
        self.assertEqual(len(x["closed"]),1)
        with self.assertRaises(ValueError):
            f.portfolio(dict(rows=[self.sample(duration=-1)]))

    def test_trial_priority(self):
        d=dict(rows=[self.sample(x) for x in "BCDEF"],
               trials=[self.sample(trial="higher_low"),self.sample("G",trial="breakout")])
        self.assertEqual(f.portfolio(d)["counts"],{})
        x=f.portfolio(d,f.PATTERNS)
        self.assertEqual(x["counts"],{"capacity":1})
        self.assertEqual(x["closed"],d["rows"])

    def test_past_sessions_only(self):
        days=[]
        for i in range(21):
            day=(f.datetime(2026,1,1)+f.timedelta(days=i)).date().isoformat()
            c=self.sample(symbol="AB"[i%2],trial="higher_low")
            for key in ("decision","exit_minute"):
                c[key]=day+c[key][10:]
            days.append(dict(through=day,rows=[],trials=[c]))
        result=f.prior_only(days[::-1])
        self.assertEqual([x["included"] for x in result],[()]*20+[("higher_low",)])
        days[-1]["trials"][0]["net"]=-15
        self.assertEqual(f.prior_only(days)[-1]["included"],("higher_low",))
        rows=[d["trials"][0] for d in days]
        self.assertFalse(f.supported([dict(c,symbol="A") for c in rows]))
        self.assertFalse(f.supported([dict(c,net=.75) for c in rows]))
        self.assertFalse(f.supported([dict(c,net=-1) for c in rows[:10]]+rows[10:]))

    def test_failed_breakdown(self):
        bars=[dict(c=10,h=10.01,l=9.96,v=100,o=9.98) for i in range(22)]
        bars[-1].update(c=10.1,h=10.11,l=9.93,v=200)
        self.assertEqual(f.setups(bars,10.2,None),["failed_breakdown"])
        bars[-1]["l"]=9.96
        self.assertEqual(f.setups(bars,10.2,None),[])

    def test_retest_window(self):
        start=f.datetime(2026,12,18,9,30,tzinfo=f.r.NY)
        decision=start+f.timedelta(minutes=23)
        original=dict(symbol="A",trial="higher_low",entry=10.1,stop=9.90,target=10.4,
                      qty=30,decision=decision.isoformat())
        for delay in range(2,7):
            rows={}
            for i in range(22+delay):
                ts=start+f.timedelta(minutes=i)
                rows[ts]=dict(o=9.99,l=9.97,h=10.01,c=10,v=100,t=ts.isoformat())
            rows[decision-f.timedelta(minutes=1)].update(c=10.1,h=10.11)
            rows[ts].update(c=10.05,h=10.06)
            def run():
                batch={decision:[original]}
                f.retests(start,{"A":rows},batch,f.r.Counter())
                return [c["delay"] for items in batch.values() for c in items if "delay" in c]
            self.assertEqual(run(),[delay] if delay<=5 else [])
            rows[decision]["l"]=9.90
            self.assertEqual(run(),[])

    def test_time_stop(self):
        c=self.sample(duration=15)
        stamp=f.datetime.fromisoformat(c["decision"])
        rows={stamp+f.timedelta(minutes=i):dict(o=9.7) for i in range(21)}
        f.time_exits(c,rows,stamp)
        self.assertEqual(c["cap_10"]["net"],-12.8)
        self.assertNotIn("cap_20",c)
        rows.pop(stamp)
        d=self.sample(duration=15)
        f.time_exits(d,rows,stamp)
        self.assertNotIn("cap_10",d)

    def test_research_screens(self):
        c=self.sample(market=dict(advancing=4,breadth=.7,relative=.012),ask=10.01,original_limit=10)
        self.assertFalse(f.screens(c)["Ask inside"])
        self.assertFalse(f.screens(c)["Low friction"])
        self.assertTrue(f.screens(c)["Broad strength"])
        self.assertTrue(f.screens(c)["Relative leader"])
        self.assertTrue(f.screens(c)["Payoff cushion"])
        self.assertEqual(f.screens(c),f.screens(dict(c,outcome="stop",net=-20)))
        d=dict(rows=[c,dict(signal="missing_quote")])
        self.assertFalse(f.screened(d,"Ask inside")["closed"])
        self.assertEqual(f.screened(d,"Broad strength")["closed"],[c])
        self.assertEqual(len(d["rows"]),2)

    def test_volume_screen(self):
        prior=[dict(opening_volume={"A":100},rows=[]) for _ in range(14)]
        day=dict(opening_volume={"A":101},rows=[self.sample()])
        self.assertFalse(list(f.in_play(prior)))
        self.assertEqual(list(f.in_play(prior+[day]))[0]["closed"],day["rows"])
        prior[0]["opening_volume"]["A"]=114
        self.assertFalse(list(f.in_play(prior+[day]))[0]["closed"])
        prior[0]["opening_volume"].clear()
        self.assertFalse(list(f.in_play(prior+[day]))[0]["closed"])

    def test_context(self):
        c=self.sample(market=dict(relative=.011))
        key=f.time(9,59)
        def p(v,m):
            return ({"A":v},{"A":{key:m}})
        d=dict(rows=[c])
        f.annotate(d,p(130,.03),[p(100,-.02)]*13)
        self.assertNotIn("context_test",c)
        f.annotate(d,p(130,.03),[p(100,-.02)]*14)
        self.assertEqual(f.comparison([d],"ARV")[0]["closed"],[c])
        f.annotate(d,p(130,.01),[p(100,-.02)]*14)
        self.assertFalse(f.comparison([d],"V")[0]["closed"])
        self.assertEqual(f.comparison([d],"AR")[0]["closed"],[c])

class Coverage(unittest.TestCase):
    def test_recover(self):
        start=f.datetime(2026,12,17,9,30,tzinfo=f.r.NY)
        times=[start+f.timedelta(minutes=i) for i in range(25)]
        def bar(t):
            return dict(t=t.isoformat(),o=1,h=2,l=1,c=2,v=10)
        original={t:bar(t) for t in times[:22]}
        data={"A":dict(original),"B":{},**{s:dict(original) for s in f.r.PROXIES}}
        retry={s:{} for s in data}
        retry["A"]={times[0]:dict(bar(times[0]),v=5),times[22]:bar(times[22]),
                    times[23]:dict(bar(times[23]),v=0),times[24]:bar(times[24])}
        with patch.object(f,"NAMES",["A","B"]),patch.object(f,"bars",return_value=retry) as fetch:
            c=f.coverage(data,start,times[23],"iex")
            self.assertEqual(fetch.call_args.args[2],"iex")
            self.assertEqual(c["absent"],["B"])
            self.assertEqual(c["recovered"],{"A":[times[22].isoformat()]})
            self.assertEqual(data["A"][times[0]]["v"],10)
            self.assertEqual(c["after"]["current"],0)

    def test_recovery_requires_context_and_existing_qualification(self):
        ctx=dict(R=True,volume_ratio=1.01,move=0)
        c=dict(signal="qualified",context_test=ctx)
        self.assertTrue(f.recovering(c))
        for change in (dict(signal="market_filter"),dict(context_test=None),dict(trial="retest"),
                       dict(context_test=dict(ctx,R=False)),dict(context_test=dict(ctx,move=.01)),
                       dict(context_test=dict(ctx,volume_ratio=1))):
            self.assertFalse(f.recovering(dict(c,**change)))

    def test_matched_cutoff(self):
        start=f.datetime(2026,12,17,9,30,tzinfo=f.r.NY)
        times=[start+f.timedelta(minutes=i) for i in range(25)]
        series={t:dict(t=t.isoformat()) for t in times}
        with patch.object(f,"NAMES",["A"]):
            self.assertEqual(f.usable_at({"A":series},start,times[22]),["A"])
            del series[times[22]]
            self.assertFalse(f.usable_at({"A":series},start,times[22]))

    def test_two_feed_dashboard(self):
        day=dict(shared_cutoff="2026-12-17T11:00:00-05:00",shared_usable=["A","B"],
                 status="partial",rows=[],trials=[])
        report=f.dashboard(dict(window="test",as_of="now",days={"17 IEX":day,
                                "17 SIP":dict(day,shared_usable=["B","C","D"])}))
        self.assertIn("1 only on IEX and 2 only on delayed SIP",report)
        self.assertEqual(report.count("Recovery watch"),1)

class NewYear(unittest.TestCase):
    def test_dates(self):
        with patch.dict(f.os.environ,INTRADAY_PAPER_ORDERS="0"), patch.object(f,"warm",return_value=[]), patch.object(f,"observe",return_value={}):
            days=f.run(f.datetime(2027,1,4,11,tzinfo=f.r.NY))["days"]
            self.assertEqual(len(days),11)
            self.assertIn("2027-01-04 SIP",days)
            self.assertNotIn("2027-01-01 SIP",days)
            self.assertEqual(len(set(f.WINDOW)),19)

    def test_rebuild_and_abstention(self):
        days={}
        for i in range(21):
            date=(f.datetime(2026,10,1)+f.timedelta(days=i)).date().isoformat()
            c=dict(symbol="AB"[i%2],decision=date+"T10:00:00-04:00",exit_minute=date+"T10:03:00-04:00",
                   net=2,entry=20,stop=19.9,target=20.3,qty=10,cost=.02,signal="qualified",
                   context_test=dict(R=True,move=-.01,volume_ratio=2))
            days[date+" SIP"]=dict(rows=[c],through=date,status="closed",activity_rank=[])
        days["other IEX"]=days[date+" SIP"]
        days["other SIP"]=dict(days[date+" SIP"],status="partial")
        result=f.recovery_learning(days)
        self.assertEqual(result["selected"],1)
        self.assertEqual(result["arms"]["0"]["n"],21)
        self.assertEqual(result,f.recovery_learning(days))
        c["net"]=-100
        result=f.recovery_learning(days)
        self.assertEqual(result["choices"][date],0)
        self.assertIsNone(result["next_exit"])

    def test_cost_comparison(self):
        c=dict(symbol="A",decision="2026-12-17T10:00:00-05:00",exit_minute="2026-12-17T10:05:00-05:00",
               net=2,entry=20,original_limit=19.99,bid=19.99,ask=20,stop=19.9,target=20.3,
               qty=10,cost=.02,signal="qualified",context_test=dict(R=True,move=-.01,volume_ratio=2))
        d=dict(rows=[c],through="2026-12-17",status="closed",activity_rank=[])
        report=f.cost_comparison({"1 SIP":d,"1 IEX":d,"2 SIP":dict(d,status="partial")})
        self.assertEqual(report["All recoveries"]["stress"],180)
        self.assertEqual(report["One-cent spread"]["floor"],0)
        self.assertEqual(report["No limit increase"]["closed"],0)
        self.assertEqual(report["Cost within 15% of risk"]["closed"],0)
