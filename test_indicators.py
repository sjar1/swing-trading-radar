import unittest
from intraday_turnover_replay import stocks_in_play, datetime, timedelta, NY

class OpeningTests(unittest.TestCase):
    def test_point_in_time(self):
        start = datetime(2026,12,15,9,30,tzinfo=NY)
        days = [start.date()-timedelta(days=i) for i in range(15,-1,-1)]
        rows = {'X':{d:dict(h=11,l=10,c=11,v=1000000) for d in days}}
        volumes = {d:{'X':100} for d in days}
        volumes[days[-1]]['X'] = 999999
        bars = {start+timedelta(minutes=i):dict(o=10,c=11,v=40) for i in range(6)}
        def run():
            return stocks_in_play(start, {'X':bars}, (days,rows,volumes))
        metrics, active, strict = run()
        self.assertEqual((metrics['X']['rvol'],metrics['X']['atr'],active,strict),
                         (2,1,['X'],['X']))
        bars[start+timedelta(minutes=4)]['c']=9
        self.assertEqual(run()[1:], (['X'],[]))
        del volumes[days[1]]
        self.assertEqual(run(), ({},[],[]))

    def test_breakout_need_only_cross_once(self):
        from intraday_turnover_replay import follow_through
        signal = dict(price=20, stop=19.8, strategy="opening_range_breakout")
        bars = [dict(c=20.1, l=20, v=100)]
        self.assertEqual(follow_through((30, signal), 31, bars)["price"], 20.1)
        self.assertEqual(signal["price"], 20)
        self.assertIsNone(follow_through((30, signal), 32, bars))
        for change in (dict(c=20), dict(l=19.7), dict(v=0), dict(c=21)):
            self.assertIsNone(follow_through((30, signal), 31, [dict(bars[0], **change)]))

    def test_noise_and_gap(self):
        from intraday_turnover_replay import above_noise
        bars = [dict(c=20, h=20.05, l=19.95) for _ in range(15)]
        self.assertFalse(above_noise(dict(price=20, stop=19.95), bars))
        self.assertTrue(above_noise(dict(price=20, stop=19.85), bars))
        bars[0] = dict(c=18)
        self.assertFalse(above_noise(dict(price=20, stop=19.85), bars))

    def test_confirmation_and_cache(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        start = datetime(2026,12,15,9,30,tzinfo=NY)
        market = {'X':{start+timedelta(minutes=i):dict(t=(start+timedelta(minutes=i)).isoformat(),
                  o=10,l=9 if i==17 else 9.99,h=10.02,c=10.01 if i==16 else 10,v=100)
                  for i in (15,16,17)}}
        cache = {}
        def signal(rows, n):
            if len(rows)==1:
                return dict(price=10,stop=9.90,strategy='opening_range_breakout')
        with patch.object(r,'completed_session_bars',side_effect=lambda p,*a:(p['bars'],'usable')), patch.object(r,'pullback',side_effect=signal):
            r.simulate(start,market,True,cache=cache)
            result = r.simulate(start,market,True,confirm=True,cache=cache)
            self.assertEqual(result,r.simulate(start,market,True,confirm=True))
            self.assertEqual(result['entries'],1)
            self.assertEqual(result['trade_attribution'][0]['exit_reason'],'stop')

    def test_open_exit_precedes_later_extremes(self):
        from intraday_turnover_replay import exit_on_bar
        self.assertEqual(exit_on_bar(10,8,12,9,11,True,False),("time_limit",10))
        self.assertEqual(exit_on_bar(10,8,12,9,11,False,True),("session_flatten",10))
        self.assertEqual(exit_on_bar(8,8,12,9,11,True,False),("stop",8))
        self.assertEqual(exit_on_bar(12,8,12,9,11,True,False),("target",11))
        self.assertEqual(exit_on_bar(10,8,12,9,11,False,False),("stop",9))

    def test_momentum_and_breadth_use_only_completed_minutes(self):
        from intraday_turnover_replay import strong_break, breadth_ok
        now = datetime(2026, 12, 15, 10, tzinfo=NY)
        rows = {now - timedelta(minutes=i): dict(h=10, c=10, v=100) for i in range(1, 6)}
        rows[now] = dict(h=11, l=10, c=10.8, v=150)
        rows[now + timedelta(minutes=1)] = dict(h=100, c=1, v=10000)
        self.assertTrue(strong_break(rows, now))
        rows[now]["v"] = 149
        self.assertFalse(strong_break(rows, now))
        market = {i: dict(rows) for i in range(5)}
        for i in (0, 1):
            market[i][now] = dict(c=9)
        self.assertTrue(breadth_ok(market, now))
        del market[2][now]
        self.assertFalse(breadth_ok(market, now))
        del rows[now - timedelta(minutes=1)]
        self.assertFalse(strong_break(rows, now))

    def test_quick_target_and_timeout_are_replay_only(self):
        import intraday_turnover_replay as r
        start = datetime(2026, 12, 15, 9, 30, tzinfo=NY)
        bars = {start + timedelta(minutes=i): dict(o=10, h=10.05, l=9.99)
                for i in range(15, 22)}
        cache = {("X", i, True): ("usable", None) for i in range(15, 22)}
        cache["X", 15, True] = ("usable", dict(price=10, stop=9.91, strategy="test"))

        def run(quick):
            return r.simulate(start, {"X": bars}, True, quick=quick, cache=cache)
        self.assertEqual(run(True)["trade_attribution"][0]["holding_minutes"], 5)
        bars[start + timedelta(minutes=17)]["h"] = 10.20
        self.assertEqual(run(True)["trade_attribution"][0]["exit_price"], 10.16)
        self.assertEqual(run(False)["unclosed"], ["X"])

    def test_entry_audit_is_observational_and_limit_is_enforced(self):
        import intraday_turnover_replay as r
        start = datetime(2026, 12, 15, 9, 30, tzinfo=NY)
        bars = {start + timedelta(minutes=i): dict(o=10.01, h=10.02, l=9.80, c=10, v=100)
                for i in range(17)}
        cache = {("X", 15, True): ("usable", dict(price=10, stop=9.91, strategy="test")),
                 ("X", 16, True): ("usable", None)}

        def run(**kwargs):
            return r.simulate(start, {"X": bars}, True, cache=cache, **kwargs)
        self.assertEqual(run(no_chase=True)["entries"], 0)
        bars[start + timedelta(minutes=16)]["o"] = 10
        original = run()
        audited = run(audit=True)
        self.assertEqual(original["modeled_net_pnl"], audited["modeled_net_pnl"])
        row = audited["entry_quality"]["all"]
        self.assertEqual(row["stops_first_5_bars"], 1)
        self.assertEqual(row["net_at_open"], run(no_chase=True)["modeled_net_pnl"])
        self.assertEqual(r.entry_report([]), {})

    def test_history_threshold_and_stale_groups(self):
        from intraday_turnover_replay import eligible_groups
        history = [{"X": [1, 1, 1], "Y": [-1], "unknown": [1]*4} for _ in range(4)]
        self.assertFalse(eligible_groups(history[:3]))
        self.assertEqual(eligible_groups(history), {"X"})
        self.assertFalse(eligible_groups(history + [{}]*5))
        self.assertFalse(eligible_groups(history + [{"X": [-20]}]))

    def test_leadership_never_uses_future_bars(self):
        from intraday_turnover_replay import cohort
        now = datetime(2026, 12, 15, 10, tzinfo=NY)
        market = {i: {now-timedelta(minutes=5): dict(c=10), now: dict(c=10+i),
                      now+timedelta(minutes=1): dict(c=20-i)} for i in range(5)}
        self.assertEqual(cohort("X", market, now, 4), "X/leader")
        self.assertEqual(cohort("X", market, now, 2), "X/laggard")
        del market[0][now]
        self.assertEqual(cohort("X", market, now, 4), "unknown")

    def test_walk_forward_does_not_learn_from_same_day(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        def simulated(start, market, *args, **kw):
            return dict(trade_attribution=[dict(cohort="A", modeled_net_pnl=1)]*2)
        with patch.object(r, "trial_market", side_effect=lambda day:(day, {"X":{1:1}})), patch.object(r, "simulate", side_effect=simulated):
            days = list(r.walk_forward()["days"].values())
        self.assertEqual(len(days), 20)
        self.assertTrue(days[4]["warmup"])
        self.assertEqual(days[5]["allowed"], [])
        self.assertEqual(days[6]["allowed"], ["A"])

    def test_price_patterns(self):
        import intraday_turnover_replay as r
        base = [dict(o=20,h=20.2,l=19.9,c=20,v=100) for _ in range(16)]
        last = dict(o=20.2,h=20.30,l=20.18,c=20.29,v=130)
        quiet = dict(o=20.15,h=20.19,l=20.10,c=20.16,v=65)
        cases = {
            "compression": [quiet]*5,
            "reversal": [quiet]*4+[dict(quiet,l=19.85)],
            "retest": [dict(last,v=155)]+[dict(quiet,h=20.24,c=20.21)]*4,
        }
        for name, recent in cases.items():
            bars = base + recent + [last]
            signal = r.pattern_signal(bars, name)
            self.assertEqual(r.common_risk(signal, bars)["strategy"], name)
            for change in [dict(v=100),dict(c=20.19),dict(c=20.21)]:
                self.assertIsNone(r.pattern_signal(bars[:-1]+[dict(last, **change)], name))
            for other in cases.keys()-{name}:
                self.assertIsNone(r.pattern_signal(bars, other))
        self.assertIsNone(r.common_risk(dict(price=20.11), [quiet]*3))

    def test_signal_trial_isolation(self):
        import intraday_turnover_replay as r
        from unittest.mock import patch
        start = datetime(2026,10,1,9,30,tzinfo=NY)
        bars = {start+timedelta(minutes=i):dict(o=20,l=19.90,h=20.1,c=20,v=100)
                for i in range(23)}
        cache = {("X", i, True): ("usable", None) for i in range(15,23)}
        with patch.object(r,"pattern_signal",side_effect=lambda rows,style:
                          dict(price=20,strategy=style) if len(rows)==22 else None):
            def trial(style):
                return r.simulate(start,{"X":bars},True,cache=cache,style=style)
            self.assertEqual(trial("reversal")["entries"],1)
            self.assertEqual(trial("matched")["entries"],0)
            self.assertEqual(trial("original")["entries"],0)

    def test_compression_filters(self):
        from intraday_turnover_replay import compression_pass
        bars = [dict(h=20,l=19,c=19.8,v=100) for _ in range(5)] + [dict(c=20,v=200)]
        def check(rule):
            return compression_pass(rule, bars, dict(take_profit=dict(limit_price="20.50")))
        self.assertTrue(check("pressure"))
        self.assertTrue(check("volume"))
        self.assertTrue(check("room"))
        self.assertFalse(check("price"))
        bars[0]["h"] = 20.3
        bars[-1]["v"] = 199
        bars[1]["c"] = 19
        bars[2]["c"] = 19
        self.assertFalse(check("room"))
        self.assertFalse(check("volume"))
        self.assertFalse(check("pressure"))
        bars[-1]["c"] = 40
        self.assertTrue(check("price"))

    def test_compression_windows(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        with patch.object(r, "trial_market", side_effect=lambda day:(day, {"X":{1:1}})), patch.object(r, "simulate",return_value={}):
            days = r.compression_trial()["days"]
        self.assertEqual(len(days),60)
        self.assertNotIn("2026-09-07",days)
        self.assertEqual(sum(d.startswith("2026-08") for d in days),20)
        self.assertNotIn("2026-07-03", days)
        self.assertEqual(sum(d.startswith("2026-07") for d in days), 20)

    def test_delays_and_intervening_stop(self):
        from intraday_turnover_replay import follow_through
        origin = (30, dict(price=20, stop=19.9))
        bars = [dict(c=20.1, l=20, v=100) for _ in range(5)]
        for delay in range(1,6):
            self.assertTrue(follow_through(origin, 30+delay, bars, delay))
            self.assertIsNone(follow_through(origin, 31+delay, bars, delay))
        bars[2]["l"] = 19.9
        self.assertIsNone(follow_through(origin, 35, bars, 5))

    def test_pressure_precedes_confirmation(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        start = datetime(2026,9,1,9,30,tzinfo=NY)
        bars = {start+timedelta(minutes=i):dict(o=20,h=20.1,l=19.9,c=20.08 if i<21 else 20,v=100)
                for i in range(28)}
        bars[start+timedelta(minutes=26)]["c"] = 20.05
        cache = {("X", i, True): ("usable", None) for i in range(15,28)}
        cache["X",21,True] = ("usable",dict(price=20,stop=19.85,strategy="compression"))
        def run():
            return r.simulate(start,{"X":bars},True,cache=cache,confirm=True,
                              delay=5,pressure_at_signal=True)["entries"]
        self.assertEqual(run(),1)
        for i in range(16,21):
            bars[start+timedelta(minutes=i)]["c"] = 19.92
        self.assertEqual(run(),0)

    def test_exit_targets_and_ratchet(self):
        import intraday_turnover_replay as r
        bars = [dict(h=20.02,l=19.98,c=20)]*15
        self.assertEqual(r.exit_target(20,19.90,20.38,bars,"legacy"),20.38)
        self.assertEqual(r.exit_target(20,19.90,20.38,bars,"aligned"),20.30)
        self.assertEqual(r.exit_target(20,19.90,20.38,bars,"volatility"),20.16)
        self.assertEqual(r.next_stop(20,19.9,19.9,20.05,20.2),19.9)
        self.assertEqual(r.next_stop(20,19.9,19.9,20.12,20.2),20.05)
        self.assertEqual(r.next_stop(20,19.9,20.05,20.08,20.2),20.05)

    def test_trail_activates_next_bar_and_honors_gap(self):
        import intraday_turnover_replay as r
        from unittest.mock import patch
        start = datetime(2026,9,1,9,30,tzinfo=NY)
        bars = {start+timedelta(minutes=i):dict(o=20,h=20.2,l=19.95,c=20.15,v=100)
                for i in range(24)}
        bars[start+timedelta(minutes=21)]["l"] = 19.90
        bars[start+timedelta(minutes=23)] = dict(o=19.97,h=20.4,l=19.95,c=20,v=100)
        cache = {("X",i,True):("usable",None) for i in range(24)}
        with patch.object(r,"pattern_signal",side_effect=lambda rows,style:
                          dict(price=20,strategy=style) if len(rows)==22 else None):
            result = r.simulate(start,{"X":bars},True,cache=cache,style="compression",
                                no_chase=True,exit_mode="trail")
        trade = result["trade_attribution"][0]
        self.assertEqual((trade["holding_minutes"],trade["exit_price"]),(1,19.97))
        self.assertGreater(trade["final_stop"],trade["initial_stop"])

    def test_benchmark_context_and_missing_data(self):
        import intraday_turnover_replay as r
        now = datetime(2026,3,2,10,tzinfo=NY)
        rows = {now-timedelta(minutes=i):dict(c=100-i*.01) for i in range(16)}
        peers = {str(i):dict(rows) for i in range(9)}
        peers["0"][now] = dict(c=101)
        indexes = {s:dict(rows) for s in r.PROXIES}
        ctx = r.decision_context(now,"0",peers,indexes)
        self.assertEqual((ctx["peers"],ctx["advancing"],r.exposure("strict",ctx)),(8,4,1))
        indexes["SPY"][now+timedelta(minutes=1)] = dict(c=1)
        self.assertEqual(ctx,r.decision_context(now,"0",peers,indexes))
        self.assertEqual(r.exposure("scaled",dict(ctx,volatility=.01)),.5)
        self.assertEqual(r.exposure("scaled",dict(ctx,advancing=1)),0)
        del indexes["SPY"][now-timedelta(minutes=7)]
        self.assertIsNone(r.decision_context(now,"0",peers,indexes))
        self.assertEqual(r.exposure("control",None),1)
        self.assertEqual(r.exposure("trend",None),0)

    def test_regime_windows(self):
        import intraday_turnover_replay as r
        from unittest.mock import patch
        def trial(day, extra):
            return day, {s:{1:1} for s in (*extra,"X")}
        with patch.object(r,"trial_market",side_effect=trial), patch.object(r,"simulate",return_value={}) as run:
            days = r.regime_trial()["days"]
        self.assertEqual(len(days),140)
        self.assertNotIn("2026-04-03",days)
        self.assertEqual(list(run.call_args.args[1]),["X"])

    def test_history_rate_limits(self):
        import intraday_turnover_replay as r
        from unittest.mock import patch
        error = r.HTTPError("data",429,"limited",{"Retry-After":"65"},None)
        with patch.object(r,"sleep") as pause, patch.object(r,"api",side_effect=[error,{"bars":{"A":[]}}]):
            self.assertEqual(r.history_batch(["A"],"1Min",datetime.now(),datetime.now()),{"A":[]})
            pause.assert_called_with(65)
        with patch.object(r,"sleep"), patch.object(r,"api",side_effect=error) as request:
            with self.assertRaises(r.HTTPError):
                r.history_batch(["A"],"1Min",datetime.now(),datetime.now())
            self.assertEqual(request.call_count,5)

    def test_breakout_checks_and_reversal_labels(self):
        import intraday_turnover_replay as r
        rows = [dict(h=10)]*20 + [dict(h=10.1,v=200),dict(h=10.3,c=10.25,l=10,v=100)]
        checks = r.breakout_checks(rows)
        self.assertTrue(checks["combined"])
        for key, change in [("hold",dict(l=9.99)),("volume",dict(v=99)),("finish",dict(c=10.1))]:
            result = r.breakout_checks(rows[:-1]+[dict(rows[-1],**change)])
            self.assertFalse(result[key])
            self.assertFalse(result["combined"])
        start = datetime(2026,1,5,10,tzinfo=NY)
        trade = dict(entry_time=start.isoformat(),breakout_checks=checks)
        bars = {start+timedelta(minutes=i):dict(c=10) for i in range(5)}
        bars[start+timedelta(minutes=5)] = dict(c=9)
        self.assertIs(r.label_reversal(trade,bars),False)
        bars[start+timedelta(minutes=4)] = dict(c=9)
        self.assertIs(r.label_reversal(trade,bars),True)
        del bars[start]
        self.assertIsNone(r.label_reversal(trade,bars))

    def test_breakout_windows(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        with patch.object(r,"trial_market",side_effect=lambda day:(day,{"X":{1:1}})), patch.object(r,"simulate",return_value={"trade_attribution":[]}):
            days = r.breakout_trial()["days"]
        self.assertEqual(len(days),179)
        self.assertNotIn("2026-02-16", days)
        self.assertNotIn("2026-01-19", days)

    def test_spread_score_and_timing(self):
        import intraday_turnover_replay as r
        stamp = datetime(2026,4,1,10,tzinfo=NY)
        def quote(sec, ask):
            return {"t":(stamp+timedelta(seconds=sec)).isoformat(),"ap":ask,"bp":19.98,"as":1,"bs":1}
        prior,post,status = r.split_quotes([quote(-1,20.01),quote(0,25),quote(1,20.02)],stamp)
        self.assertEqual((prior["ap"],post["ap"],status),(20.01,20.02,"ok"))
        self.assertIsNone(r.split_quotes([quote(-6,20),quote(1,20)],stamp)[0])
        history = [((True,True),1)]*30
        def score(q):
            return r.score_entry(20,19.9,20.3,10,q,history)
        self.assertEqual(score(prior)["midpoint_limit"],19.99)
        self.assertGreater(score(prior)["expected_net"],0)
        self.assertLess(score(quote(-1,20.12))["expected_net"],0)
        self.assertEqual(r.score_entry(20,19.9,20.3,10,prior,[])["samples"],0)

    def test_rank_before_selection(self):
        import intraday_turnover_replay as r
        history = [((True,True,True),.5)]*30
        item = dict(symbol="X",decision="09:55",entry=20,stop=19.8,target=20.5,
                    qty=10,bid=19.99,ask=20)
        batch = [dict(item,symbol="A",ask=20.13),dict(item)]
        r.rank_batch(batch,history)
        self.assertEqual(batch[0]["symbol"],"X")
        self.assertEqual(batch[0]["rank"],1)
        self.assertTrue(batch[0]["positive"])
        self.assertFalse(batch[1]["positive"])
        self.assertFalse(r.rank_entry(item,history[:19])["positive"])
        with self.assertRaises(ValueError):
            r.rank_batch([item,dict(item,decision="09:56")],history)

    def test_learning_waits_for_close_and_includes_skipped(self):
        import intraday_turnover_replay as r
        from unittest.mock import patch
        start = datetime(2026,1,5,9,30,tzinfo=NY)
        times = [start+timedelta(minutes=i) for i in (30,60)]
        batches = {t:[dict(symbol="A",decision=t.isoformat(),entry=20,stop=19.9,target=20.25,qty=5)] for t in times}
        market = {"A":{t:dict(o=20,h=21,l=19.8) for t in times}}
        with patch.object(r,"opportunities",return_value=batches),patch.object(r,"quote_pair",return_value=({"bp":19.99,"ap":20},{"ap":20},"ok")):
            day, updates = r.learning_day(start,market,[])
        self.assertEqual(len(updates),2)
        for item in day["candidates"]:
            self.assertEqual(item["samples"],0)
            self.assertFalse(item["positive"])
            self.assertEqual(item["outcome"],"stop")
        self.assertEqual(r.shadow_result(item,{},times[0],None)["outcome"],"missing_update")
        self.assertEqual(r.shadow_result(item,{},times[0],{"ap":21})["outcome"],"ask_outside_limit")

    def test_penny_trial_caps(self):
        import intraday_turnover_replay as r
        c = dict(entry=20,stop=19.9,target=20.25,qty=11,bid=20,ask=20.01)
        trial = r.penny_trial(c,[])
        self.assertEqual((trial["qty"],trial["entry"]),(10,20.01))
        for change in [dict(qty=1),dict(ask=20.02),dict(bid=20.005),dict(target=20.01)]:
            self.assertIsNone(r.penny_trial(dict(c,**change),[]))
        self.assertEqual(c["entry"],20)
