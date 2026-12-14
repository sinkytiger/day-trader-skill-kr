import contextlib
import io
import json
import math
import os
import shutil
import statistics
import tempfile
import unittest

from _load import load
import synth

lab = load("trader-kr-lab", "lab")
COST = {"commission_rate": 0.00015, "sell_tax_rate": 0.002, "slip_ticks": 1, "max_cost_to_risk": 0.3}


def second_symbol():
    ch = synth.make_history(seed=23)
    return dict(ch, symbol="SYN002", bars=ch["bars"])


class Rule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = lab.full_sessions(synth.make_history())

    def test_plan_day_trade(self):
        Dd = self.days["2026-10-28"]
        v = {"or_minutes": 15, "stop": "or_mid", "target_r": 2.0, "vol_x": None, "cost_filter": False}
        t = lab.run_rule(Dd, v, COST)
        self.assertEqual((t["entry"], t["stop"], t["target"], t["slot"]), (30450, 30100, 31150, 14))
        self.assertIn(t["outcome"], ("stop", "gap", "target", "flat"))
        if t["outcome"] == "stop":
            self.assertEqual(t["exit"], 30050)                      # 1칸 밀림
        self.assertLess(t["R_net"], t["R"])

    def test_percent_stop_without_a_target(self):
        Dd = self.days["2026-10-28"]
        v = {"or_minutes": 15, "stop": "pct", "pct": 5.0, "target_r": None, "vol_x": None, "cost_filter": False}
        t = lab.run_rule(Dd, v, COST)
        self.assertEqual(t["stop"], lab.krx.floor_tick(t["entry"] * 0.95))
        self.assertIsNone(t["target"])
        self.assertIn(t["outcome"], ("flat", "stop", "gap"))

    def test_grid_adds_percent_stop_rules_only_when_asked(self):
        self.assertEqual(len(lab.default_grid()), 48)
        g = lab.default_grid(5)
        self.assertEqual(len(g), 80)
        names = [lab.name(v) for v in g]
        self.assertIn("ORB15 5%손절 목표없음", names)
        self.assertIn("ORB30 5%손절 1.5R 거래량1.5x 비용필터", names)
        self.assertEqual(len(set(names)), 80)

    def test_gap_below_the_stop_fills_at_the_open(self):
        Dd = [dict(b) for b in self.days["2026-10-28"]]
        Dd[15] = dict(Dd[15], o=29800, h=29850, l=29700, c=29750)
        v = {"or_minutes": 15, "stop": "or_mid", "target_r": 2.0, "vol_x": None, "cost_filter": False}
        t = lab.run_rule(Dd, v, COST)
        self.assertEqual((t["outcome"], t["exit"]), ("gap", 29750))     # 시가 29,800 에서 1칸 아래

    def test_cost_filter_skips_tight_stops(self):
        Dd = self.days["2026-10-28"]
        tight = dict(COST, max_cost_to_risk=0.1)
        v = {"or_minutes": 15, "stop": "or_mid", "target_r": 2.0, "vol_x": None, "cost_filter": True}
        self.assertIsNone(lab.run_rule(Dd, v, tight))               # 비용 69원 > 위험 350원의 10%
        self.assertIsNotNone(lab.run_rule(Dd, v, COST))


class Stats(unittest.TestCase):
    def test_holm_is_monotone_and_bounded(self):
        adj = lab.holm([0.01, 0.04, 0.03, 0.5])
        self.assertEqual(adj[0], 0.04)
        self.assertTrue(all(0 <= a <= 1 for a in adj))
        order = sorted(range(4), key=lambda i: [0.01, 0.04, 0.03, 0.5][i])
        self.assertEqual([adj[i] for i in order], sorted(adj))

    def test_one_sided_p(self):
        self.assertLess(lab.one_sided_p([1.0, 1.1, 0.9, 1.2, 0.8] * 4), 0.001)
        self.assertGreater(lab.one_sided_p([-1.0, -1.1, -0.9, -1.2] * 4), 0.99)
        self.assertEqual(lab.one_sided_p([1.0]), 1.0)


class Experiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        cls.res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)

    def test_structure(self):
        r = self.res
        self.assertEqual(r["rules"], 48)
        self.assertEqual(len(r["table"]), 48)
        self.assertEqual(r["sessions"], 62)
        self.assertGreaterEqual(len(r["folds"]), 3)
        tested = sum(f["test_trades"] for f in r["folds"])
        self.assertEqual(tested, r["oos"]["trades"])
        for f in r["folds"]:
            self.assertLess(f["train"][1], f["test"][0])            # 시험 기간은 언제나 학습 기간 뒤

    def test_costs_and_verdict_on_random_data(self):
        co = self.res["costs"]
        self.assertLess(co["avg_R_net"], co["avg_R"])
        v = lab.verdict(self.res)
        self.assertIn("고른 규칙의 시험 기간 성적", v)
        self.assertNotIn("보정 뒤에도 남는 규칙이 있습니다", v)       # 무작위 걸음에서 남는 규칙이 나오면 안 된다
        self.assertTrue(any("2. 워크포워드" in x for x in lab.report(self.res)))

    def test_verdict_counts_only_rules_that_traded(self):
        """거래가 한 번도 없던 규칙은 '양수 0개' 의 분모에 넣지 않고 따로 적는다."""
        self.assertTrue(all(r["trades"] for r in self.res["table"]))   # 이 합성 자료에서는 48개 규칙 모두 거래가 난다
        self.assertIn("전 기간 %d개 규칙 중" % self.res["rules"], lab.verdict(self.res))
        self.assertNotIn("거래 없음", lab.verdict(self.res))
        # 거래량 조건 규칙이 한 번도 거래하지 않았다고 치면, 그 규칙들은 분모에서 빠지고 따로 적힌다
        table = [dict(r, trades=0, avg_R=None, avg_R_net=None, win_rate=None, p=1.0, p_holm=1.0) if "거래량" in r["rule"]
                 else r for r in self.res["table"]]
        idle = sum(1 for r in table if not r["trades"])
        self.assertEqual(idle, 24)
        v = lab.verdict(dict(self.res, table=table))
        self.assertIn("전 기간 거래가 난 규칙 %d개 중" % (self.res["rules"] - idle), v)
        self.assertIn("(나머지 %d개는 거래 없음)" % idle, v)

    def test_too_few_sessions(self):
        by = {"SYN001": dict(list(lab.full_sessions(synth.make_history()).items())[:20])}
        with self.assertRaises(lab.LabError):
            lab.experiment(by, lab.default_grid(), COST, train=30, test=10)


class Command(unittest.TestCase):
    def test_offline_run_writes_lab_json(self):
        tmp = tempfile.mkdtemp()
        old = os.getcwd()
        os.chdir(tmp)
        try:
            for ch in (synth.make_history(), second_symbol()):
                with open(ch["symbol"] + ".json", "w", encoding="utf-8") as fh:
                    json.dump(ch, fh)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = lab.main(["run", "--symbols", "SYN001,SYN002", "--offline", ".", "--sessions", "62",
                                 "--train", "30", "--test", "10", "--min-trades", "10", "--now", "2026-10-29 08:00",
                                 "--write"])
            self.assertEqual(code, 0, out.getvalue())
            with open("trader-kr/lab.json", encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertEqual(doc["symbols"], ["SYN001", "SYN002"])
            self.assertIn("verdict", doc)
            self.assertIn("not financial advice", out.getvalue())
        finally:
            os.chdir(old)
            shutil.rmtree(tmp, ignore_errors=True)


class Forward(unittest.TestCase):
    RULE = "ORB15 중간손절 1R"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.tmp)
        self.charts = {"SYN001": synth.make_history(), "SYN002": second_symbol()}
        for sym, ch in self.charts.items():
            self.save(sym, ch)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def save(self, sym, ch):
        with open(sym + ".json", "w", encoding="utf-8") as fh:
            json.dump(dict(ch, symbol=sym), fh)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lab.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def lock(self, symbols="SYN001,SYN002", rule=RULE, now="2026-10-20 16:00", name="t1"):
        return self.cli("forward", "lock", "--rule", rule, "--symbols", symbols, "--name", name, "--now", now)

    def update(self, name="t1", now="2026-10-29 08:00"):
        code, out, err = self.cli("forward", "update", "--name", name, "--offline", ".", "--now", now, "--json")
        return code, (json.loads(out) if code == 0 else None), err

    def test_lock_refuses_to_overwrite(self):
        code, out, _ = self.lock()
        self.assertEqual(code, 0)
        self.assertIn("forward update --name t1", out)
        self.assertIn("not financial advice", out)
        path = os.path.join("trader-kr", "forward", "t1.lock.json")
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        code, _, err = self.lock(rule="ORB30 저가손절 2R")
        self.assertEqual(code, 1)
        self.assertIn("이미 있습니다", err)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)
        doc = json.loads(before)
        self.assertEqual((doc["after"], doc["first_session"], doc["judge_trades"]), ("2026-10-20", "2026-10-21", 200))

    def test_rule_names_must_match_the_lab(self):
        self.assertEqual(self.lock(rule="ORB99 중간손절 1R")[0], 1)
        code, out, _ = self.lock(rule="ORB30 5%손절 1.5R", name="pct")       # X% 손절은 이름에서 X 를 읽는다
        self.assertEqual(code, 0, out)

    def test_only_sessions_after_the_lock_count(self):
        self.lock()
        code, res, err = self.update()
        self.assertEqual(code, 0, err)
        after_days = [d.isoformat() for d in synth.business_days(synth.PLAN_DAY, 62) if d.isoformat() > "2026-10-20"]
        self.assertEqual(res["sessions"], {"SYN001": len(after_days), "SYN002": len(after_days)})
        self.assertEqual(res["dates"], [after_days[0], after_days[-1]])
        self.assertTrue(all(t["date"] > "2026-10-20" for t in res["trades"]))
        self.assertTrue(os.path.exists(os.path.join("trader-kr", "forward", "t1.json")))

    def test_result_says_synthetic_only_when_every_file_is_marked(self):
        self.lock()
        _, res, _ = self.update()
        self.assertIs(res["synthetic"], True)              # synth.py 가 쓴 파일 둘 다 "source": "synthetic"
        ch = self.charts["SYN002"]
        self.save("SYN002", {k: v for k, v in ch.items() if k != "source"})   # 저장해 둔 실제 시세 파일처럼
        _, res, _ = self.update()
        self.assertIs(res["synthetic"], False)

    def test_trades_equal_the_lab_engine(self):
        self.lock()
        _, res, _ = self.update()
        v = lab.find_rule(self.RULE)
        want = []
        for sym, ch in self.charts.items():
            for d, Dd in lab.full_sessions(dict(ch, symbol=sym)).items():
                t = lab.run_rule(Dd, v, COST) if d > "2026-10-20" else None
                if t:
                    want.append((d, sym, t["exit"], t["outcome"], round(t["R_net"], 6)))
        got = [(t["date"], t["symbol"], t["exit"], t["outcome"], t["R_net"]) for t in res["trades"]]
        self.assertGreater(len(want), 0)
        self.assertEqual(sorted(got), sorted(want))
        self.assertEqual(res["stats"]["trades"], len(want))
        self.assertEqual(res["verdict"], "WAIT")

    def test_missing_symbol_data_stops_the_update(self):
        self.lock(symbols="SYN001,SYN003")
        code, _, err = self.update()
        self.assertEqual(code, 1)
        self.assertIn("SYN003", err)
        self.assertIn("멈춥니다", err)
        self.assertFalse(os.path.exists(os.path.join("trader-kr", "forward", "t1.json")))

    def test_a_symbol_with_no_sessions_after_the_lock_stops_the_update(self):
        cut = lab.krx.ts_of(lab.datetime.datetime(2026, 10, 21, 0, 0))
        ch = self.charts["SYN002"]
        self.save("SYN002", dict(ch, bars=[b for b in ch["bars"] if b["t"] < cut]))
        self.lock()
        code, _, err = self.update()
        self.assertEqual(code, 1)
        self.assertIn("0일", err)

    def test_an_edited_lock_or_engine_stops_the_update(self):
        self.lock()
        path = os.path.join("trader-kr", "forward", "t1.lock.json")
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(dict(doc, symbols=["SYN001"]), fh)
        code, _, err = self.update()
        self.assertEqual(code, 1)
        self.assertIn("바뀌었습니다", err)
        doc2 = dict(doc, engine="0" * 16)                           # 지문까지 다시 맞춰도 체결 계산이 다르면 멈춘다
        doc2["hash"] = lab.lock_hash(doc2)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc2, fh)
        code, _, err = self.update()
        self.assertEqual(code, 1)
        self.assertIn("run_rule", err)

    def test_nothing_to_judge_before_the_first_session_closes(self):
        self.lock(now="2026-10-28 16:00")
        code, res, err = self.update(now="2026-10-29 08:00")
        self.assertEqual(code, 0, err)
        self.assertEqual((res["dates"], res["stats"]["trades"], res["verdict"]), (None, 0, "WAIT"))
        code, out, _ = self.cli("forward", "update", "--offline", ".", "--now", "2026-10-29 08:00")   # 잠금이 하나면 --name 생략
        self.assertEqual(code, 0)
        self.assertIn("아직 잠근 날 뒤에", out)


class Overfitting(unittest.TestCase):
    """과최적화 확률 (CSCV). 작은 자료로 손으로 셀 수 있는 경우를 본다."""
    @staticmethod
    def days(n):
        return ["2026-08-%02d" % (i + 1) for i in range(n)]

    @staticmethod
    def rules(dates, *fns):
        return [[{"date": d, "R_net": f(i)} for i, d in enumerate(dates)] for f in fns]

    def test_a_rule_that_stays_best_is_never_overfit(self):
        d = self.days(16)                                    # 16일 -> 4일씩 4조각, 반쪽 고르는 조합 6가지
        pb = lab.pbo_cscv(self.rules(d, lambda i: 1.0, lambda i: 0.0), d)
        self.assertEqual((pb["blocks"], pb["block_sessions"], pb["combinations"], pb["counted"]), (4, 4, 6, 6))
        self.assertEqual((pb["pbo"], pb["loss_share"]), (0.0, 0.0))
        self.assertEqual(pb["rank_hist"][6], 6)              # 2개 중 1등: w = 2/3
        self.assertEqual(pb["dropped_oldest"], 0)

    def test_a_rule_that_flips_is_overfit_every_time(self):
        """규칙 0 은 앞 8일 +1, 뒤 8일 -1. 규칙 1 은 늘 0.
        앞 두 조각이 고르는 반쪽이면 규칙 0 을 골라 뒤에서 꼴찌 (손실), 뒤 두 조각이면 규칙 1 을 골라 꼴찌 (손실 아님),
        섞인 4가지는 고르는 반쪽에서 동점 -> 앞 규칙 (0) 을 골라 나머지 반쪽에서도 동점 -> 평균 순위 1.5, w = 0.5."""
        d = self.days(16)
        pb = lab.pbo_cscv(self.rules(d, lambda i: 1.0 if i < 8 else -1.0, lambda i: 0.0), d)
        self.assertEqual(pb["pbo"], 1.0)
        self.assertEqual(pb["loss_share"], round(1 / 6.0, 4))
        self.assertEqual(pb["rank_hist"][3], 2)              # w = 1/3
        self.assertEqual(pb["rank_hist"][4], 4)              # w = 0.5 는 중간 이하 칸
        self.assertEqual(pb["median_logit"], 0.0)

    def test_min_trades_and_skips(self):
        d = self.days(16)
        trades = self.rules(d, lambda i: 1.0, lambda i: 0.0)
        pb = lab.pbo_cscv(trades, d, min_trades=999)         # 고를 규칙이 없다
        self.assertIsNone(pb["pbo"])
        self.assertEqual((pb["skipped_no_pick"], pb["counted"]), (6, 0))
        self.assertIn("셀 수 있는 조합이 없었습니다", " ".join(lab.pbo_lines(pb)))
        # 규칙 0 이 앞 8일에만 거래하면, 앞 두 조각이 고르는 반쪽인 조합에서 나머지 반쪽 거래가 없다
        only_early = [[x for x in trades[0] if x["date"] < d[8]], trades[1]]
        pb = lab.pbo_cscv(only_early, d)
        self.assertEqual(pb["skipped_no_test_trades"], 1)
        self.assertEqual(pb["counted"] + pb["skipped_no_test_trades"] + pb["skipped_no_pick"], pb["combinations"])

    def test_sizes(self):
        d = self.days(18)                                    # 18일 -> 4일씩 4조각, 가장 오래된 2일은 뺀다
        pb = lab.pbo_cscv(self.rules(d, lambda i: 1.0, lambda i: 0.0), d)
        self.assertEqual((pb["blocks"], pb["dropped_oldest"], pb["first_used"]), (4, 2, d[2]))
        d = self.days(15)                                    # 조각 4개를 못 만든다
        self.assertIsNone(lab.pbo_cscv(self.rules(d, lambda i: 1.0, lambda i: 0.0), d))
        self.assertIn("계산하지 않았습니다", lab.pbo_lines(None)[0])
        d = self.days(200)                                   # 조각은 16개까지
        self.assertEqual(lab.pbo_cscv(self.rules(d, lambda i: 1.0, lambda i: 0.0), d)["blocks"], 16)
        self.assertIsNone(lab.pbo_cscv(self.rules(d, lambda i: 1.0), d))   # 규칙 하나면 순위가 없다

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        pb = res["pbo"]
        self.assertEqual((pb["blocks"], pb["block_sessions"], pb["combinations"], pb["dropped_oldest"]), (14, 4, 3432, 6))
        self.assertEqual(sum(pb["rank_hist"]), pb["counted"])
        self.assertEqual(sum(pb["rank_hist"][:5]), round(pb["pbo"] * pb["counted"]))
        self.assertTrue(0 <= pb["pbo"] <= 1)
        text = lab.report(res)
        self.assertTrue(any(x.startswith("4. 과최적화 확률 (PBO, CSCV)") for x in text))
        self.assertLess(next(i for i, x in enumerate(text) if x.startswith("4.")),
                        next(i for i, x in enumerate(text) if x.startswith("고른 규칙의 시험 기간 성적")))


class DeflatedSharpe(unittest.TestCase):
    """여러 번 고른 것을 감안한 샤프 (Bailey, López de Prado 2014)."""
    days, rules = staticmethod(Overfitting.days), staticmethod(Overfitting.rules)

    def test_the_papers_worked_example(self):
        """논문 10쪽: N=100, V=1/(2*250), T=1250, SR=2.5/sqrt(250), 왜도 -3, 첨도 10 -> SR0 0.1132, DSR 0.9004.
        N=46 이면 0.9505, 정규분포 (0, 3) 에 N=88 이면 0.9505."""
        sr, var = 2.5 / math.sqrt(250), 1 / (2 * 250.0)
        sr0 = lab.expected_max_sharpe(var, 100)
        self.assertEqual(round(sr0, 4), 0.1132)
        self.assertEqual(round(lab.prob_sharpe(sr, sr0, 1250, -3, 10), 4), 0.9004)
        self.assertEqual(round(lab.prob_sharpe(sr, lab.expected_max_sharpe(var, 46), 1250, -3, 10), 4), 0.9505)
        self.assertEqual(round(lab.prob_sharpe(sr, lab.expected_max_sharpe(var, 88), 1250, 0, 3), 4), 0.9505)

    def test_more_tries_raise_the_bar(self):
        bars = [lab.expected_max_sharpe(0.01, n) for n in (2, 10, 48, 1000)]
        self.assertEqual(bars, sorted(bars))
        self.assertEqual((lab.expected_max_sharpe(0.01, 1), lab.expected_max_sharpe(0.0, 48)), (0.0, 0.0))
        self.assertIsNone(lab.prob_sharpe(1.0, 0.0, 100, 10, 3))   # 분모 1 - 10 + 0.5 < 0
        self.assertIsNone(lab.prob_sharpe(0.1, 0.0, 1, 0, 3))

    def test_hand_counted_case(self):
        """규칙 0: 40일 중 짝수 날 +1, 홀수 날 -0.5. 규칙 1: 같은 줄. 규칙 2: 거래 없음 (뺌).
        규칙 3: 하루 두 번 거래해 반씩 (거래일별로 더하면 규칙 0 과 같다).
        평균 0.25, 표본 표준편차 0.75 sqrt(40/39), 왜도 0, 첨도 1. 샤프가 모두 같아 분산 0 -> SR0 0,
        상관 1 -> 독립 시도 1. DSR = Z(SR sqrt(39) / sqrt(1 + 0 SR^2))."""
        d = self.days(40)
        trades = self.rules(d, lambda i: 1.0 if i % 2 == 0 else -0.5, lambda i: 1.0 if i % 2 == 0 else -0.5)
        trades.append([])
        trades.append([{"date": x, "R_net": (0.5 if i % 2 == 0 else -0.25)} for i, x in enumerate(d) for _ in (0, 1)])
        ds = lab.deflated_sharpe(trades, d, ["a", "b", "c", "d"])
        sr = 0.25 / (0.75 * math.sqrt(40 / 39.0))
        self.assertEqual((ds["rules"], ds["rules_with_sharpe"], ds["best_rule"], ds["best_trades"]), (4, 3, "a", 40))
        self.assertEqual(ds["best_sharpe"], round(sr, 4))
        self.assertEqual([x["rule"] for x in ds["sharpes"]], ["a", "b", "d"])
        self.assertEqual({x["sharpe"] for x in ds["sharpes"]}, {round(sr, 4)})
        self.assertEqual((ds["skew"], ds["kurt"], ds["sr0"], ds["avg_corr"], ds["implied_trials"]), (0.0, 1.0, 0.0, 1.0, 1.0))
        self.assertEqual(ds["dsr"], round(statistics.NormalDist().cdf(sr * math.sqrt(39)), 4))
        self.assertEqual(ds["best_sharpe_year"], round(sr * math.sqrt(250), 3))
        self.assertTrue(ds["corr_unstable"] is False)            # 40일 >= 3 x 2 / 2
        self.assertIn("규칙 3개를 그대로 쓴 위의 값이 같거나 더 보수적입니다", " ".join(lab.dsr_lines(ds)))

    def test_texts(self):
        d = self.days(60)
        strong = self.rules(d, lambda i: 1.0 if i % 4 else -0.5, lambda i: ((i * 7) % 5 - 2) * 0.1,
                            lambda i: ((i * 3) % 7 - 3) * 0.1)
        ds = lab.deflated_sharpe(strong, d, ["a", "b", "c"])
        self.assertEqual(ds["best_rule"], "a")
        self.assertGreaterEqual(ds["dsr"], 0.95)
        self.assertIn("기준 95% 를 넘습니다", " ".join(lab.dsr_lines(ds)))
        losing = self.rules(d, lambda i: -1.0 if i % 4 else 0.5, lambda i: -0.5 if i % 3 else 0.2)
        ds = lab.deflated_sharpe(losing, d, ["a", "b"])
        self.assertLess(ds["best_sharpe"], 0)
        self.assertIn("이미 남는 규칙이 없습니다", " ".join(lab.dsr_lines(ds)))

    def test_not_computed(self):
        d = self.days(9)
        self.assertIsNone(lab.deflated_sharpe(self.rules(d, lambda i: i % 2, lambda i: i % 3), d, ["a", "b"]))
        d = self.days(30)
        self.assertIsNone(lab.deflated_sharpe(self.rules(d, lambda i: i % 2, lambda i: 0.0), d, ["a", "b"]))  # 샤프 1개
        self.assertIn("계산하지 않았습니다", lab.dsr_lines(None)[0])

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        ds = res["dsr"]
        self.assertEqual((ds["sessions"], ds["rules"]), (res["sessions"], 48))
        self.assertEqual(ds["rules_with_sharpe"], len(ds["sharpes"]))
        self.assertEqual(ds["rules_with_sharpe"], sum(1 for r in res["table"] if r["trades"]))
        self.assertEqual(ds["best_sharpe"], max(x["sharpe"] for x in ds["sharpes"]))
        self.assertEqual(next(x["trades"] for x in ds["sharpes"] if x["rule"] == ds["best_rule"]),
                         next(r["trades"] for r in res["table"] if r["rule"] == ds["best_rule"]))
        self.assertTrue(0 <= ds["dsr"] <= ds["dsr_implied"] <= 1)    # 시도 수 M 을 쓴 쪽이 더 보수적
        self.assertLessEqual(ds["implied_trials"], ds["rules_with_sharpe"])
        self.assertIs(ds["corr_unstable"], ds["sessions"] < ds["rules_with_sharpe"] * (ds["rules_with_sharpe"] - 1) / 2.0)
        text = lab.report(res)
        five = next(i for i, x in enumerate(text) if x.startswith("5. 여러 번 고른 것을 감안한 샤프 (DSR"))
        self.assertLess(next(i for i, x in enumerate(text) if x.startswith("4.")), five)
        self.assertLess(five, next(i for i, x in enumerate(text) if x.startswith("고른 규칙의 시험 기간 성적")))
        self.assertNotIn("과최적화", lab.verdict(res))       # 판정 문장은 그대로


class Verdict(unittest.TestCase):
    @staticmethod
    def trades(nets):
        return [{"R": x, "R_net": x, "date": "2026-11-%02d" % (1 + i // 10)} for i, x in enumerate(nets)]

    def judge(self, nets, judge=200):
        st = lab.forward_stats(self.trades(nets), judge)
        return lab.forward_verdict(st, judge)[0], st

    def test_thresholds(self):
        self.assertEqual(self.judge([0.5] * 199)[0], "WAIT")                     # 199건: 구간이 0보다 커도 아직
        code, st = self.judge([0.4, 0.6] * 100)
        self.assertEqual(code, "PASS")
        self.assertEqual((st["judged"]["trades"], st["judged"]["through"]), (200, "2026-11-20"))
        self.assertEqual(self.judge([-1.0, 1.0] * 100)[0], "FAIL")                 # 평균 0: 구간 아래쪽이 0 아래

    def test_only_the_first_judge_trades_decide(self):
        code, st = self.judge([-0.2] * 200 + [5.0] * 100)                          # 뒤에 좋아져도 판정은 처음 200건
        self.assertEqual(code, "FAIL")
        self.assertGreater(st["avg_R_net"], 0)


if __name__ == "__main__":
    unittest.main()
