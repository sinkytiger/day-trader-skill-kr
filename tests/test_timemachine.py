import contextlib
import datetime
import io
import json
import os
import shutil
import tempfile
import unittest

from _load import load
import synth

tm = load("trader-kr-timemachine", "timemachine")
PLAN = {"symbol": "SYN001", "side": "buy", "date": "2026-10-28", "setup": "orb", "entry": 30450,
        "entry_time": "10:15", "entry_bar": 14, "stop": 30100, "target": 31150, "interval": "5m",
        "opening_range": {"high": 30300, "low": 29900, "minutes": 15}, "stop_rule": "or_mid",
        "commission_rate": 0.00015, "sell_tax_rate": 0.002}
NOW = datetime.datetime(2026, 10, 28, 10, 16)
FOLDERS = []


def setUpModule():
    """빈 폴더에서 돈다: 쓰는 사람의 trader-kr/cache/calendar.json 을 읽지 않게."""
    FOLDERS[:] = [os.getcwd(), tempfile.mkdtemp()]
    os.chdir(FOLDERS[1])


def tearDownModule():
    os.chdir(FOLDERS[0])
    shutil.rmtree(FOLDERS[1], ignore_errors=True)


class Run(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = synth.make_history()
        cls.plan = tm.normalize_plan(dict(PLAN))
        cls.doc = tm.time_machine(cls.chart, cls.plan, NOW, replays=2000)

    def test_pool_is_the_61_full_sessions_before_the_plan_day(self):
        m = self.doc["mc"]
        self.assertEqual(m["pool_sessions"], 61)
        self.assertEqual(m["bars_left"], 75 - 14)          # 10:15 ~ 15:20
        self.assertEqual(m["until"], "15:20")
        self.assertEqual(self.doc["data"]["short_sessions_left_out"], [])

    def test_outcomes_add_up_and_the_seed_repeats(self):
        m = self.doc["mc"]
        self.assertAlmostEqual(m["p_target"] + m["p_stop"] + m["p_neither"], 1.0, places=6)
        again = tm.time_machine(self.chart, self.plan, NOW, replays=2000)
        self.assertEqual(again["mc"]["p_target"], m["p_target"])
        self.assertEqual(again["mc"]["avg_R"], m["avg_R"])
        other = tm.time_machine(self.chart, self.plan, NOW, replays=2000, seed=7)
        self.assertNotEqual(other["mc"]["sample_paths"][0], m["sample_paths"][0])

    def test_costs_lower_the_average_r(self):
        self.assertLess(self.doc["mc"]["avg_R_net"], self.doc["mc"]["avg_R"])

    def test_limits_come_from_the_previous_close(self):
        m = self.doc["mc"]
        self.assertIsNotNone(m["limits"])
        self.assertIn("전일 종가", m["limits_source"])

    def test_history_replays_the_same_rule(self):
        h = self.doc["history"]
        self.assertEqual(h["rule"]["stop_rule"], "or_mid")
        self.assertEqual(h["sessions"], 61)
        self.assertEqual(h["triggered"], h["target"] + h["stop"] + h["close"])
        for t in h["trades"]:
            self.assertLess(t["stop"], t["entry"])
            self.assertGreater(t["target"], t["entry"])

    def test_the_future_of_the_plan_day_is_not_used(self):
        cut = tm.time_machine(dict(self.chart), self.plan, NOW, replays=500)
        later = tm.time_machine(dict(self.chart), self.plan, NOW + datetime.timedelta(hours=4), replays=500)
        self.assertEqual(cut["mc"]["p_target"], later["mc"]["p_target"])   # 재료는 계획일 전 거래일뿐

    def test_refusals(self):
        short = dict(self.chart, bars=[b for b in self.chart["bars"]
                                       if b["t"] >= self.chart["bars"][-1]["t"] - 15 * 86400])
        with self.assertRaises(tm.TMError):
            tm.time_machine(short, self.plan, NOW, replays=100)
        with self.assertRaises(tm.TMError):
            tm.time_machine(self.chart, self.plan, NOW, replays=100, until="15:25")
        with self.assertRaises(tm.TMError):
            tm.time_machine(self.chart, self.plan, datetime.datetime(2026, 10, 28, 10, 12), replays=100)
        with self.assertRaises(tm.TMError):
            tm.normalize_plan(dict(PLAN, entry_time="10:17", entry_bar=None))
        with self.assertRaises(tm.TMError):
            tm.normalize_plan(dict(PLAN, session={"open": "10:00", "auction": "15:20"}))

    def test_clamp_holds_prices_inside_the_limits(self):
        pool = tm.build_pool(tm.full_sessions(tm.day_slots(self.chart), "2026-10-28")[0])
        m = tm.simulate(pool, 30450, 30100, 31150, 14, 75, replays=300, limits=(30200, 30700))
        for path in m["sample_paths"]:
            self.assertTrue(all(30200 - 1e-6 <= x <= 30700 + 1e-6 for x in path[1:]))
        self.assertEqual(m["p_target"], 0.0)               # 목표가가 상한 밖이라 닿을 수 없다

    def test_block_replay_is_reported_and_repeatable(self):
        b = self.doc["blocks"]
        self.assertEqual(b["block"], 6)
        self.assertAlmostEqual(b["p_target"] + b["p_stop"] + b["p_neither"], 1.0, places=6)
        again = tm.time_machine(self.chart, self.plan, NOW, replays=2000)["blocks"]
        self.assertEqual(again, b)
        self.assertIsNone(tm.time_machine(self.chart, self.plan, NOW, replays=200, block=0)["blocks"])
        self.assertTrue(any("30분 묶음 재생" in x for x in tm.report(self.doc)))

    def test_history_has_intervals_and_its_own_window(self):
        h = self.doc["history"]
        lo, hi = h["target_share_ci"]
        self.assertLessEqual(lo, h["target_share"])
        self.assertGreaterEqual(hi, h["target_share"])
        self.assertAlmostEqual(h["break_even_share"], 1 / 3.0, places=3)
        self.assertLessEqual(h["avg_R_ci"][0], h["avg_R"])
        self.assertGreaterEqual(h["avg_R_ci"][1], h["avg_R"])
        split = tm.time_machine(self.chart, self.plan, NOW, replays=200, pool_n=30, history_n=61)
        self.assertEqual(split["mc"]["pool_sessions"], 30)
        self.assertEqual(split["history"]["sessions"], 61)

    def test_interval_helpers(self):
        lo, hi = tm.wilson(13, 28)
        self.assertTrue(lo < 13 / 28.0 < hi)
        self.assertIsNone(tm.wilson(0, 0))
        self.assertIsNone(tm.bootstrap_mean([1.0]))
        self.assertEqual(tm.bootstrap_mean([2.0, 2.0, 2.0]), (2.0, 2.0))

    def test_report_and_chart_render(self):
        lines = tm.report(self.doc)
        self.assertTrue(any("목표 먼저" in x for x in lines))
        self.assertTrue(any("비용 뺀 평균 R" in x for x in lines))
        art = tm.render_chart(self.doc)
        self.assertTrue(any(x.endswith("target") for x in art))


class SameBarReplays(unittest.TestCase):
    """몬테카를로 재생: 한 5분봉에서 손절과 목표가 다 닿으면 손절로 세고, 그 수를 따로 적는다."""
    def pool(self, h, l):
        return [[(1.0, h, l, 1.0)]] * tm.SESSION_BARS

    def test_counted_as_stop_and_reported(self):
        m = tm.simulate(self.pool(1.03, 0.97), 30450, 30100, 31150, 14, 75, replays=50)   # 첫 봉이 둘 다 닿는다
        self.assertEqual((m["p_stop"], m["same_bar_stop"], m["p_same_bar"]), (1.0, 50, 1.0))
        m = tm.simulate(self.pool(1.001, 0.97), 30450, 30100, 31150, 14, 75, replays=50)  # 손절만 닿는다
        self.assertEqual((m["p_stop"], m["same_bar_stop"]), (1.0, 0))
        b = tm.simulate_blocks([("2026-10-01", [{"h": 103.0, "l": 97.0, "c": 100.0}] * tm.SESSION_BARS)],
                               30450, 30100, 31150, 14, 75, replays=20)
        self.assertEqual((b["p_stop"], b["same_bar_stop"], b["p_same_bar"]), (1.0, 20, 1.0))

    def test_note_when_counting_them_as_targets_would_change_the_verdict(self):
        mc = {"p_target": 0.20, "p_stop": 0.40, "p_neither": 0.40, "r_at_target": 2.0, "until": "15:20",
              "avg_R": -0.1, "avg_R_net": -0.2, "p_same_bar": 0.15, "same_bar_stop": 150}
        notes = tm.verdict_notes(mc)                       # 지금 본전 (1/3), 목표로 치면 0.35 / 0.60
        self.assertTrue(any("판정이 '목표 쪽으로 강하게 기웁니다' 로 바뀝니다" in x for x in notes), notes)
        self.assertFalse(any("손절로 센 재생" in x for x in tm.verdict_notes(dict(mc, p_same_bar=0.01))))
        self.assertFalse(any("손절로 센 재생" in x for x in tm.verdict_notes(dict(mc, p_same_bar=0.0))))

    def test_demo_report_says_none(self):
        chart = synth.make_history()
        doc = tm.time_machine(chart, tm.normalize_plan(PLAN), NOW, replays=300)
        self.assertEqual(doc["mc"]["same_bar_stop"], 0)
        self.assertIn("  한 5분봉에서 손절과 목표가 다 닿은 재생은 없었습니다 (있으면 손절로 셉니다).", tm.report(doc))


class SameBar(unittest.TestCase):
    """지난 거래일 재적용: 한 5분봉에서 손절과 목표가 다 닿으면 1분봉으로 먼저 닿은 쪽을 가린다."""
    RULE = {"setup": "orb", "or_minutes": 15, "stop_rule": "or_mid", "target_r": 2.0}

    def day(self):
        # 시가 범위 29,900 ~ 30,300 (봉 0~2), 봉 3 이 30,450 에 끝나 돌파 -> 진입 30,450, 손절 30,100, 목표 31,150.
        # 봉 4 하나가 30,050 ~ 31,200 으로 손절과 목표에 다 닿는다. 나머지는 30,450 에 멈춰 있다.
        rows = [(30000, 30300, 29900, 30200), (30200, 30250, 30000, 30100), (30100, 30200, 30000, 30150),
                (30150, 30450, 30150, 30450), (30450, 31200, 30050, 30450)]
        rows += [(30450, 30450, 30450, 30450)] * (tm.SESSION_BARS - len(rows))
        return [{"slot": i, "o": o, "h": h, "l": l, "c": c, "v": 1000} for i, (o, h, l, c) in enumerate(rows)]

    def one(self, minutes):
        sessions = [("2026-09-01", self.day())]
        h = tm.history_replay(sessions, self.RULE, tm.SESSION_BARS - 1, 0.00015, 0.002, minutes)
        self.assertEqual(h["triggered"], 1)
        t = h["trades"][0]
        self.assertEqual((t["entry"], t["stop"], t["target"]), (30450, 30100, 31150))
        return h, t

    def m1(self, *hl):
        return {"2026-09-01": {4: [{"t": i, "o": 30450, "h": hi, "l": lo, "c": 30450, "v": 1}
                                   for i, (hi, lo) in enumerate(hl)]}}

    def test_target_first_in_the_minutes(self):
        h, t = self.one(self.m1((31200, 30400), (30450, 30050)))
        self.assertEqual((t["outcome"], t["same_bar"]), ("target", "target"))
        self.assertEqual(t["R"], 2.0)
        self.assertEqual(h["same_bar"], {"bars": 1, "target": 1, "stop": 0, "unresolved": 0, "minutes": True})

    def test_stop_first_in_the_minutes(self):
        h, t = self.one(self.m1((30450, 30050), (31200, 30400)))
        self.assertEqual((t["outcome"], t["same_bar"], t["R"]), ("stop", "stop", -1.0))
        self.assertEqual(h["same_bar"]["stop"], 1)

    def test_both_in_one_minute_or_no_minutes_counts_as_stop(self):
        for minutes in (self.m1((31200, 30050)), {}, None):
            h, t = self.one(minutes)
            self.assertEqual((t["outcome"], t["same_bar"]), ("stop", "unresolved"), minutes)
            self.assertEqual(h["same_bar"]["unresolved"], 1)

    def test_minute_slots_match_the_five_minute_slots(self):
        chart = synth.make_history()
        five = tm.day_slots(chart)["2026-10-27"]
        ones = tm.minute_slots(chart)["2026-10-27"]
        for k, b in five.items():
            g = ones[k]
            self.assertEqual(len(g), 5)
            self.assertEqual((max(x["h"] for x in g), min(x["l"] for x in g), g[-1]["c"]), (b["h"], b["l"], b["c"]))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.tmp)
        os.makedirs("trader-kr")
        with open("trader-kr/plan.json", "w", encoding="utf-8") as fh:
            json.dump(PLAN, fh)
        with open("SYN001.json", "w", encoding="utf-8") as fh:
            json.dump(synth.make_history(), fh)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_run_writes_the_result_and_sessions_trim(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = tm.main(["run", "--offline", "SYN001.json", "--now", "2026-10-28 10:16", "--replays", "500",
                            "--sessions", "30", "--history-sessions", "40", "--write"])
        self.assertEqual(code, 0, out.getvalue())
        with open("trader-kr/timemachine.json", encoding="utf-8") as fh:
            doc = json.load(fh)
        self.assertEqual(doc["mc"]["pool_sessions"], 30)
        self.assertEqual(doc["history"]["sessions"], 40)
        self.assertIn("95% 구간", out.getvalue())
        self.assertIn("다시 돌리려면 --seed 19", out.getvalue())


if __name__ == "__main__":
    unittest.main()
