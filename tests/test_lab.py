import contextlib
import io
import json
import math
import os
import shutil
import statistics
import sys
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
        text = lab.report(self.res)                                  # 끝은 한눈에 보기 표, 판정, 주의 순서
        i = text.index(lab.glance.TITLE[0])
        self.assertEqual(text[i + 1:-3], lab.glance.lines(self.res))
        self.assertEqual(text[-3:], ["", lab.verdict(self.res), lab.NOTE])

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

    def test_ties_are_ties_in_any_unit(self):
        """0.1 단위 성적을 정수로 정확히 센 답과 같다. 소수의 끝자리 오차가 동점과 0 을 가르면 파이썬 버전마다 답이 다르다."""
        import itertools
        import random
        r, d = random.Random(3), ["%03d" % i for i in range(40)]
        ints = [[r.randint(-3, 3) for _ in d] for _ in range(5)]
        part = [[sum(xs[b * 4:b * 4 + 4]) for xs in ints] for b in range(10)]
        lossy = overfit = tied = combos = 0
        for c in itertools.combinations(range(10), 5):
            ins = [sum(part[b][n] for b in c) for n in range(5)]
            out = [sum(part[b][n] for b in range(10) if b not in c) for n in range(5)]
            x = out[ins.index(max(ins))]
            combos += 1
            lossy += x < 0
            tied += x == 0 or out.count(x) > 1
            overfit += 1 + sum(v < x for v in out) + 0.5 * (out.count(x) - 1) <= 3
        self.assertGreater(tied, 20)
        for unit in (0.1, 1e-7, 1e9):
            pb = lab.pbo_cscv([[{"date": a, "R_net": v * unit} for a, v in zip(d, xs)] for xs in ints], d)
            self.assertEqual((pb["blocks"], pb["counted"]), (10, combos))
            self.assertEqual((pb["pbo"], pb["loss_share"]), (round(overfit / combos, 4), round(lossy / combos, 4)), unit)

    def test_ties_with_different_trade_counts(self):
        """하루 3건인 규칙과 1건인 규칙의 거래당 평균이 같으면 동점이다 (0.3 / 3 은 소수로 0.1 이 아니다)."""
        d = self.days(16)
        for r in (1.0, 0.1, 0.7, 1e-7):
            thrice = [{"date": x, "R_net": r} for x in d for _ in range(3)]
            once = [{"date": x, "R_net": r} for x in d]
            for trades in ([thrice, once], [once, thrice]):
                pb = lab.pbo_cscv(trades, d)
                self.assertEqual((pb["pbo"], pb["loss_share"], pb["rank_hist"][4]), (1.0, 0.0, 6), r)   # 늘 동점: w = 0.5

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


class MinTrackRecord(unittest.TestCase):
    """최소 기록 길이 (Bailey, López de Prado, "The Sharpe Ratio Efficient Frontier", Journal of Risk 2012)."""
    days, rules = staticmethod(Overfitting.days), staticmethod(Overfitting.rules)

    def test_the_papers_code_example(self):
        """부록 코드: 월 평균 2, 표준편차 sqrt(12), 왜도 -0.72, 첨도 5.78, 기준 샤프 1/sqrt(12), 95%
        -> MinTRL 59.895 개월 (약 4.99년), 그 길이에서 PSR 0.95."""
        sr, ref = 2 / math.sqrt(12), 1 / math.sqrt(12)
        n = lab.min_track_record(sr, ref, -0.72, 5.78)
        self.assertEqual(round(n, 3), 59.895)
        self.assertEqual(round(n / 12, 2), 4.99)
        self.assertEqual(round(lab.prob_sharpe(sr, ref, n, -0.72, 5.78), 6), 0.95)

    def test_the_papers_numerical_examples(self):
        """5절: 1년 샤프 2 가 1 보다 크다고 95% 로 말하는 데 정규분포 일별 2.73년, 주별 2.83년, 월별 3.24년."""
        for per_year, years in ((252, 2.73), (52, 2.83), (12, 3.24)):
            n = lab.min_track_record(2 / math.sqrt(per_year), 1 / math.sqrt(per_year), 0, 3)
            self.assertEqual(round(n / per_year, 2), years, per_year)

    def test_never_enough(self):
        self.assertIsNone(lab.min_track_record(0.1, 0.1, 0, 3))      # 샤프가 기준과 같으면 닿지 않는다
        self.assertIsNone(lab.min_track_record(-0.2, 0.0, 0, 3))
        self.assertIsNone(lab.min_track_record(1.0, 0.0, 10, 3))     # 분모 1 - 10 + 0.5 < 0

    def test_in_the_dsr_result(self):
        d = self.days(60)
        strong = self.rules(d, lambda i: 1.0 if i % 4 else -0.5, lambda i: ((i * 7) % 5 - 2) * 0.1,
                            lambda i: ((i * 3) % 7 - 3) * 0.1)
        ds = lab.deflated_sharpe(strong, d, ["a", "b", "c"])
        sr = statistics.mean(lab.session_series(strong[0], d)) / statistics.stdev(lab.session_series(strong[0], d))
        sk, ku = lab.skew_kurt(lab.session_series(strong[0], d))
        self.assertEqual(ds["mintrl_zero"], math.ceil(lab.min_track_record(sr, 0, sk, ku)))
        self.assertEqual(ds["mintrl_sr0"], math.ceil(lab.min_track_record(sr, lab.expected_max_sharpe(
            statistics.variance([lab.sharpe(lab.session_series(r, d)) for r in strong]), 3), sk, ku)))
        self.assertLess(ds["mintrl_zero"], ds["mintrl_sr0"])             # SR0 를 넘는 데 더 오래 걸린다
        line = lab.mintrl_line(ds)
        self.assertIn("거래일 %d일 (1년 250거래일로 약 %s년) 이 필요합니다 (지금 60일)" % (
            ds["mintrl_zero"], lab.years(ds["mintrl_zero"])), line)
        self.assertIn(line.strip(), [x.strip() for x in lab.dsr_lines(ds)])
        losing = self.rules(d, lambda i: -1.0 if i % 4 else 0.5, lambda i: -0.5 if i % 3 else 0.2)
        ds = lab.deflated_sharpe(losing, d, ["a", "b"])
        self.assertEqual((ds["mintrl_zero"], ds["mintrl_sr0"]), (None, None))
        self.assertIn("거래일을 늘려도 이 샤프로는", lab.mintrl_line(ds))

    def test_short_records_get_the_papers_caution(self):
        ds = {"sessions": 25, "mintrl_zero": 20, "mintrl_sr0": None}
        self.assertIn("관측 30개를 넘어야", lab.mintrl_line(ds))
        self.assertIn("SR0 를 넘는다고 (DSR 95%) 말하는 데는 거래일을 늘려도 닿지 않습니다", lab.mintrl_line(ds))
        self.assertNotIn("관측 30개를 넘어야", lab.mintrl_line({"sessions": 250, "mintrl_zero": 400, "mintrl_sr0": 900}))


class RomanoWolf(unittest.TestCase):
    """여러 규칙 동시 검정 (Romano, Wolf 2005 표준화 단계 검정, 2016 조정 p)."""
    days = staticmethod(Overfitting.days)

    @staticmethod
    def make(T=120, means=(0.6, 0.45, 0.35, 0, 0, 0, 0, 0), seed=5, common=0.7):
        """규칙마다 거래일의 60% 에 거래 한 건. 같은 날 규칙끼리는 공통 몫 (common) 으로 닮는다."""
        import random
        rng = random.Random(seed)
        dates = ["d%03d" % i for i in range(T)]
        trades = [[] for _ in means]
        for d in dates:
            c = rng.gauss(0, 1)
            for k, mu in enumerate(means):
                if rng.random() < 0.6:
                    trades[k].append({"date": d, "R_net": mu + common * c + rng.gauss(0, 1)})
        return trades, dates

    @staticmethod
    def kernel_var(xs, q=0.25):
        """Hansen (2005) 372쪽의 ω² 를 따로 짠 것."""
        n = len(xs)
        m = sum(xs) / float(n)
        c = [x - m for x in xs]

        def g(i):
            return sum(map(float.__mul__, c, c[i:])) / n
        return g(0) + 2 * sum(((n - i) / float(n) * (1 - q) ** i + i / float(n) * (1 - q) ** (n - i)) * g(i) for i in range(1, n))

    @staticmethod
    def fixed_level(trades, dates, names, seed=19, boot=299, level=0.05, min_days=10, q=0.25):
        """2005 논문 Algorithm 4.1·4.2 와 부록 B.4 (정상 부트스트랩) 를 따로 짠 것: 단계마다 아직 남은 규칙들의 최댓값
        분위수 d_j 로 거른다. 표준오차는 커널 분산이고, 다시 뽑은 쪽은 뽑은 자료로 다시 낸다 (4.1절, 각주 22).
        (통과한 규칙들, 첫 단계 문턱)."""
        import random
        T = len(dates)
        cols = [lab.session_series(rs, dates) for rs in trades]
        keep = [i for i, rs in enumerate(trades) if len({x["date"] for x in rs}) >= min_days and statistics.stdev(cols[i]) > 0]
        se = {i: math.sqrt(RomanoWolf.kernel_var(cols[i], q) / T) for i in keep}
        w = {i: sum(cols[i]) / T for i in keep}
        t = {i: w[i] / se[i] for i in keep}
        rng = random.Random(seed)
        stars = []
        for _ in range(boot):
            idx = [rng.randrange(T)]         # 부록 B.4: 시작은 무작위, 확률 q 로 새 덩어리, 아니면 다음 날 (끝 다음은 처음)
            while len(idx) < T:
                idx.append(rng.randrange(T) if rng.random() < q else (idx[-1] + 1) % T)
            star = {}
            for i in keep:
                ys = [cols[i][k] for k in idx]
                star[i] = (sum(ys) / float(T) - w[i]) / math.sqrt(RomanoWolf.kernel_var(ys, q) / T)
            stars.append(star)
        rejected, active, first = set(), set(keep), None
        while active:
            mx = sorted(max(r[i] for i in active) for r in stars)
            d = mx[int(math.ceil((1 - level) * boot)) - 1]
            first = d if first is None else first
            new = {i for i in active if t[i] > d}
            if not new:
                break
            rejected |= new
            active -= new
        return {names[i] for i in rejected}, first

    NAMES = ["s1", "s2", "s3", "n1", "n2", "n3", "n4", "n5"]

    def test_finds_planted_rules_like_the_fixed_level_procedure(self):
        for seed, want in ((5, {"s1", "s2", "s3"}), (6, {"s1", "s2"})):    # 6: 가장 약하게 심은 s3 은 조정 p 0.06
            trades, dates = self.make(seed=seed)
            rw = lab.romano_wolf(trades, dates, self.NAMES)
            got = {r["rule"] for r in rw["rows"] if r["reject"]}
            self.assertEqual(got, want, seed)
            short = lab.romano_wolf(trades, dates, self.NAMES, boot=299)      # 따로 짠 것은 느려서 299번으로 견준다
            hand, first = self.fixed_level(trades, dates, self.NAMES)
            self.assertEqual({r["rule"] for r in short["rows"] if r["reject"]}, hand, seed)
            self.assertEqual(short["d1"], round(first, 3))
            self.assertEqual(rw["rejected"], len(want))
            self.assertEqual((rw["tested"], rw["sessions"], rw["boot"], rw["level"]), (8, 120, 1000, 0.05))
            top = rw["rows"][0]                                       # 초록 선 (첫 단계 문턱) 을 넘는 것과 통과가 같다
            self.assertEqual(top["reject"], top["t"] > rw["d1"])

    def test_order_and_adjusted_p(self):
        trades, dates = self.make(seed=7)
        rw = lab.romano_wolf(trades, dates, self.NAMES)
        ts = [r["t"] for r in rw["rows"]]
        ps = [r["p_adj"] for r in rw["rows"]]
        self.assertEqual(ts, sorted(ts, reverse=True))               # t 가 큰 규칙부터
        self.assertEqual(ps, sorted(ps))                             # 조정 p 는 내려가지 않는다 (2016 논문 2(b))
        self.assertTrue(all(1 / 1001.0 <= p <= 1 for p in ps))
        self.assertEqual(lab.romano_wolf(trades, dates, self.NAMES), rw)   # 시드 고정: 같은 답
        s1 = statistics.mean(lab.session_series(trades[0], dates))
        row = next(r for r in rw["rows"] if r["rule"] == "s1")
        self.assertEqual(row["mean"], round(s1, 4))
        self.assertEqual(row["t"], round(s1 / math.sqrt(self.kernel_var(lab.session_series(trades[0], dates)) / 120), 3))

    def test_same_t_as_spa_and_runs_widen_the_error(self):
        """t 는 7번 SPA 와 같고, 성적이 며칠씩 이어지면 (양의 자기상관) 표준오차가 커져 독립 가정의 t 보다 작다."""
        import random
        trades, dates = self.make(seed=7)
        rw, sp = lab.romano_wolf(trades, dates, self.NAMES), lab.spa(trades, dates, self.NAMES)
        self.assertEqual(sorted((r["rule"], r["t"]) for r in rw["rows"]), sorted((r["rule"], r["t"]) for r in sp["rows"]))
        self.assertEqual(rw["q"], lab.SPA_Q)
        rng, x, rows = random.Random(3), 0.0, []
        dates = ["d%03d" % i for i in range(200)]
        for d in dates:
            x = 0.7 * x + rng.gauss(0, 1)
            rows.append({"date": d, "R_net": 0.3 + x})
        xs = [r["R_net"] for r in rows]
        iid_t = statistics.mean(xs) / (statistics.stdev(xs) / math.sqrt(200))
        t = lab.romano_wolf([rows], dates, ["ar"])["rows"][0]["t"]
        self.assertLess(abs(t), 0.75 * abs(iid_t))
        self.assertEqual(t > 0, iid_t > 0)

    def test_redrawn_t_when_the_redraw_does_not_move(self):
        """뽑힌 날의 성적이 모두 같으면 표준오차가 0 이다: 차이의 부호대로 무한대 (문턱을 낮추지 않는다)."""
        self.assertEqual(lab.redrawn_t(0.2, 0.0, 60), float("inf"))
        self.assertEqual(lab.redrawn_t(-0.2, 0.0, 60), float("-inf"))
        self.assertEqual(lab.redrawn_t(0.0, 0.0, 60), 0.0)
        self.assertAlmostEqual(lab.redrawn_t(0.2, 1.5, 60), 0.2 / math.sqrt(1.5 / 60))

    def test_copies_of_a_rule_do_not_raise_its_bar(self):
        """같은 규칙을 네 번 더 넣어도 그 규칙의 조정 p 와 첫 단계 문턱은 그대로다 (닮은 정도를 쓴다). 홀름은 커진다."""
        trades, dates = self.make(seed=5, means=(0.25, 0, 0, 0))
        a = lab.romano_wolf(trades, dates, ["s1", "n1", "n2", "n3"])
        b = lab.romano_wolf([trades[0]] * 5 + trades[1:], dates, ["s1", "c1", "c2", "c3", "c4", "n1", "n2", "n3"])
        self.assertEqual(next(r["p_adj"] for r in a["rows"] if r["rule"] == "s1"),
                         next(r["p_adj"] for r in b["rows"] if r["rule"] == "s1"))
        self.assertEqual(a["d1"], b["d1"])
        h1 = lab.holm([lab.one_sided_p([x["R_net"] for x in rs]) for rs in trades])[0]
        h2 = lab.holm([lab.one_sided_p([x["R_net"] for x in rs]) for rs in [trades[0]] * 5 + trades[1:]])[0]
        self.assertGreater(h2, h1)

    def test_skips_and_not_computed(self):
        trades, dates = self.make(seed=5)
        few = [{"date": d, "R_net": 1.0} for d in dates[:9]]          # 거래가 난 날 9일
        rw = lab.romano_wolf(trades + [few, []], dates, self.NAMES + ["few", "none"])
        self.assertEqual((rw["rules"], rw["tested"], rw["skipped_few_days"], rw["skipped_no_trades"]), (10, 8, 1, 1))
        self.assertNotIn("few", [r["rule"] for r in rw["rows"]])
        self.assertIn("검정했습니다 (거래가 난 거래일이 10일보다 적은 1개, 거래가 없는 1개는 뺌).", lab.rw_lines(rw)[0])
        self.assertIsNone(lab.romano_wolf(trades, dates[:9], self.NAMES))           # 거래일 9일
        self.assertIsNone(lab.romano_wolf([[], few], dates, ["none", "few"]))        # 검정할 규칙 없음
        self.assertIn("계산하지 않았습니다", lab.rw_lines(None)[0])

    def test_texts(self):
        trades, dates = self.make(seed=5)
        text = " ".join(lab.rw_lines(lab.romano_wolf(trades, dates, self.NAMES)))
        self.assertIn("평균이 0 보다 크다고 말할 수 있는 규칙 3개: s1 (t +3.82, 조정 p 0.002)", text)
        self.assertIn("거래일을 덩어리째 1,000번 다시 뽑아 (정상 부트스트랩, 덩어리 평균 길이 4일)", text)
        self.assertIn("덩어리 평균 길이를 4일로 고정했습니다", text)
        self.assertIn("다시 뽑을 때마다 그 자료로 다시 냅니다", text)
        self.assertNotIn("독립이고 같은 분포", text)
        self.assertIn("미래 검증으로 다시 확인하세요", text)
        trades, dates = self.make(seed=5, means=(0,) * 4)
        rw = lab.romano_wolf(trades, dates, ["n1", "n2", "n3", "n4"])
        text = " ".join(lab.rw_lines(rw))
        self.assertEqual(rw["rejected"], 0)
        self.assertIn("평균이 0 보다 크다고 말할 수 있는 규칙이 없습니다. t 값이 가장 큰 규칙은 %s" % rw["rows"][0]["rule"], text)
        self.assertIn("첫 단계 문턱은 t %+.2f 입니다" % rw["d1"], text)

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        rw = res["rw"]
        self.assertEqual(rw["rules"], 48)
        self.assertEqual(rw["tested"] + rw["skipped_few_days"] + rw["skipped_flat"] + rw["skipped_no_trades"], 48)
        self.assertEqual(rw["skipped_no_trades"], sum(1 for r in res["table"] if not r["trades"]))
        self.assertEqual(rw["rejected"], 0)                            # 무작위 걸음: 남는 규칙이 없어야 맞다
        self.assertEqual(rw["rows"][0]["t"], max(r["t"] for r in rw["rows"]))
        text = lab.report(res)
        six = next(i for i, x in enumerate(text) if x.startswith("6. 여러 규칙 동시 검정 (Romano-Wolf"))
        self.assertLess(next(i for i, x in enumerate(text) if x.startswith("5.")), six)
        self.assertLess(six, next(i for i, x in enumerate(text) if x.startswith("고른 규칙의 시험 기간 성적")))
        self.assertNotIn("Romano", lab.verdict(res))                   # 판정 문장은 그대로


class SuperiorAbility(unittest.TestCase):
    """가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen 2005 SPA)."""
    make = staticmethod(RomanoWolf.make)

    def test_kernel_variance(self):
        """372쪽 식: q = 1 이면 κ 가 모두 0 이라 γ0 (나눗셈 n) 만 남는다. 작은 예는 손으로 푼 값과 같다."""
        xs = [1.0, -2.0, 0.5, 3.0, -1.5]
        self.assertAlmostEqual(lab.spa_omega2(xs, 1.0), statistics.pvariance(xs), places=12)
        n, q, m = 5, 0.25, statistics.mean(xs)
        c = [x - m for x in xs]
        want = sum(v * v for v in c) / n
        for i in range(1, n):
            kap = (n - i) / n * (1 - q) ** i + i / n * (1 - q) ** (n - i)
            want += 2 * kap * sum(c[j] * c[j + i] for j in range(n - i)) / n
        self.assertAlmostEqual(lab.spa_omega2(xs, q), want, places=12)

    def test_kernel_is_the_bootstrap_variance(self):
        """논문은 ω² 로 '부트스트랩의 모집단 값' 을 쓴다: 정상 부트스트랩으로 직접 다시 뽑은 평균의 분산과 맞는다."""
        import random
        rng0, xs, prev = random.Random(3), [], 0.0
        for _ in range(30):
            prev = 0.6 * prev + rng0.gauss(0, 1)
            xs.append(prev)
        rng = random.Random(11)
        means = [sum(xs[i] for i in lab.stationary_indices(30, 0.25, rng)) / 30 for _ in range(40000)]
        self.assertAlmostEqual(30 * statistics.pvariance(means) / lab.spa_omega2(xs, 0.25), 1.0, delta=0.03)

    def test_stationary_indices(self):
        import random
        rng = random.Random(1)
        idx = lab.stationary_indices(50, 1e-9, rng)                   # 새 덩어리를 거의 안 연다: 이어진 거래일, 끝 다음은 처음
        self.assertEqual(idx, [(idx[0] + j) % 50 for j in range(50)])
        runs = []
        for _ in range(400):
            idx = lab.stationary_indices(60, 0.25, rng)
            runs.append(1 + sum(1 for a, b in zip(idx, idx[1:]) if b != (a + 1) % 60))
        self.assertAlmostEqual(statistics.mean(runs), 1 + 59 * 0.25 * 59 / 60.0, delta=0.6)   # 새로 연 횟수 ≈ (n-1)q

    def test_finds_a_better_rule(self):
        trades, dates = self.make(seed=5, means=(0.45, 0, 0, 0, -0.5, -1.0))
        names = ["s1", "n1", "n2", "n3", "p1", "p2"]
        sp = lab.spa(trades, dates, names)
        self.assertTrue(sp["reject"])
        self.assertLessEqual(sp["p"]["consistent"], 0.05)
        self.assertEqual(sp["rows"][0]["rule"], "s1")
        self.assertEqual((sp["tested"], sp["sessions"], sp["boot"], sp["q"]), (6, 120, 1000, 0.25))
        self.assertGreaterEqual(sp["stat"], sp["crit"]["consistent"])  # 초록 선 이상이면 통과
        self.assertEqual(lab.spa(trades, dates, names), sp)              # 시드 고정: 같은 답
        s1 = lab.session_series(trades[0], dates)
        self.assertEqual(sp["rows"][0]["t"], round(math.sqrt(120) * statistics.mean(s1) / math.sqrt(lab.spa_omega2(s1, 0.25)), 3))
        self.assertAlmostEqual(sp["stat"], sp["rows"][0]["t"], places=3)

    def test_order_of_the_three_p_values(self):
        """p 값은 하한 ≤ 일관 ≤ 상한 (371쪽: μ̂^l 의 p 는 너그러운 검정. 표 6: .571 / .741 / .903).
        같은 다시 뽑기에서는 g_l ≥ g_c ≥ g_u 라 늘 그렇다."""
        for seed in range(5, 11):
            trades, dates = self.make(seed=seed, means=(0.2, 0.1, 0, -0.3, -0.8, -1.5))
            sp = lab.spa(trades, dates, ["a", "b", "c", "d", "e", "f"])
            p, c = sp["p"], sp["crit"]
            self.assertTrue(p["lower"] <= p["consistent"] <= p["upper"], seed)
            self.assertTrue(c["lower"] <= c["consistent"] <= c["upper"], seed)
            self.assertEqual(sp["reject"], sp["stat"] > 0 and sp["stat"] >= c["consistent"], seed)

    def test_poor_rules_do_not_raise_the_bar(self):
        """논문의 요점: 아주 나쁜 규칙을 더 넣어도 SPA_c 의 p 와 문턱은 그대로이고, 모두 평균 0 으로 둔 상한은 올라간다."""
        trades, dates = self.make(seed=6, means=(0.3, 0, 0))
        a = lab.spa(trades, dates, ["s1", "n1", "n2"])
        bad, _ = self.make(seed=7, means=(-2.0,) * 6)
        b = lab.spa(trades + bad, dates, ["s1", "n1", "n2"] + ["p%d" % i for i in range(6)])
        self.assertEqual(b["poor"], 6)
        self.assertTrue(all(r["poor"] for r in b["rows"] if r["rule"].startswith("p")))
        self.assertEqual(a["p"]["consistent"], b["p"]["consistent"])
        self.assertEqual(a["crit"]["consistent"], b["crit"]["consistent"])
        self.assertGreater(b["crit"]["upper"], a["crit"]["upper"])
        self.assertGreaterEqual(b["p"]["upper"], a["p"]["upper"])

    def test_no_rule_above_zero(self):
        """2.2절: 모든 평균이 0 이하면 통계량 0, 기각하지 않는다 (p 1). 문턱 숫자는 글에 적지 않는다."""
        trades, dates = self.make(seed=5, means=(-0.4, -0.6, -0.8))
        sp = lab.spa(trades, dates, ["a", "b", "c"])
        self.assertEqual(sp["stat"], 0)
        self.assertEqual(sp["p"], {"lower": 1.0, "consistent": 1.0, "upper": 1.0})
        self.assertFalse(sp["reject"])
        text = " ".join(lab.spa_lines(sp))
        self.assertIn("평균이 0 보다 큰 규칙이 하나도 없어 통계량이 0 입니다. 논문 (2.2절) 은 이때 기각하지 않는다고 적었고, "
                      "실험실은 p 를 1 로 적습니다.", text)
        self.assertFalse(sp["above_zero"])
        self.assertNotIn("5% 문턱", text)

    def test_texts(self):
        trades, dates = self.make(seed=5, means=(0.45, 0, 0, 0, -0.5, -1.0))
        sp = lab.spa(trades, dates, ["s1", "n1", "n2", "n3", "p1", "p2"])
        text = " ".join(lab.spa_lines(sp))
        self.assertIn("매매 안 함보다 나은 규칙이 있다고 5%% 수준에서 말할 수 있습니다 (p %.3f). t 가 가장 큰 규칙은 s1"
                      % sp["p"]["consistent"], text)
        self.assertIn("어느 규칙인지는 말하지 않습니다", text)
        self.assertIn("덩어리 평균 길이를 논문 실증처럼 4일로 고정했습니다", text)
        tiny = dict(sp, stat=0.0, above_zero=True)                    # 반올림해 0 이어도 0 보다 컸으면 '0' 이라 쓰지 않는다
        self.assertNotIn("통계량이 0 입니다", " ".join(lab.spa_lines(tiny)))
        self.assertIn("이번 자료의 5%% 문턱은 t %+.2f 이고, 모든 규칙의 평균을 0 으로 두면 %+.2f 입니다." % (
            sp["crit"]["consistent"], sp["crit"]["upper"]), text)
        trades, dates = self.make(seed=8, means=(0.02, 0, 0, 0))
        sp = lab.spa(trades, dates, ["n1", "n2", "n3", "n4"])
        self.assertGreater(sp["stat"], 0)
        self.assertFalse(sp["reject"])
        self.assertIn("매매 안 함보다 낫다고 말할 수 있는 규칙이 없습니다. t 가 가장 큰 규칙은 %s" % sp["rows"][0]["rule"],
                      " ".join(lab.spa_lines(sp)))

    def test_skips_and_not_computed(self):
        trades, dates = self.make(seed=5)
        few = [{"date": d, "R_net": 1.0} for d in dates[:9]]
        sp = lab.spa(trades + [few, []], dates, RomanoWolf.NAMES + ["few", "none"])
        self.assertEqual((sp["rules"], sp["tested"], sp["skipped_few_days"], sp["skipped_no_trades"]), (10, 8, 1, 1))
        self.assertIn("(거래일 120일, 거래가 난 거래일이 10일보다 적은 1개, 거래가 없는 1개는 뺌)", lab.spa_lines(sp)[0])
        self.assertIsNone(lab.spa(trades, dates[:9], RomanoWolf.NAMES))
        self.assertIsNone(lab.spa([[], few], dates, ["none", "few"]))
        self.assertIn("계산하지 않았습니다", lab.spa_lines(None)[0])

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        sp, rw = res["spa"], res["rw"]
        self.assertEqual({r["rule"] for r in sp["rows"]}, {r["rule"] for r in rw["rows"]})   # 6번과 같은 규칙
        self.assertFalse(sp["reject"])                                  # 무작위 걸음: 나은 규칙이 없어야 맞다
        text = lab.report(res)
        seven = next(i for i, x in enumerate(text) if x.startswith("7. 가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen"))
        self.assertLess(next(i for i, x in enumerate(text) if x.startswith("6.")), seven)
        self.assertLess(seven, next(i for i, x in enumerate(text) if x.startswith("고른 규칙의 시험 기간 성적")))
        self.assertNotIn("Hansen", lab.verdict(res))                    # 판정 문장은 그대로


class ModelConfidenceSet(unittest.TestCase):
    """가장 좋은 것과 구별되지 않는 묶음 (Hansen, Lunde, Nason 2011)."""
    make = staticmethod(RomanoWolf.make)
    NAMES = RomanoWolf.NAMES

    @staticmethod
    def by_hand(trades, dates, names, seed=19, boot=1000, q=0.25, min_days=10):
        """논문 별도 부록 1절 (1(b), 2, 3(a)-(e)) 을 따로 짠 것. p 는 다시 뽑은 T_max 가 원래 T_max 보다 큰 비율
        (부록에 인쇄된 부등호는 거꾸로다). 정상 부트스트랩 번호는 모든 단계에 같이 쓴다."""
        import random
        T = len(dates)
        cols = [lab.session_series(rs, dates) for rs in trades]
        keep = [i for i, rs in enumerate(trades) if len({x["date"] for x in rs}) >= min_days and statistics.stdev(cols[i]) > 0]
        order = ["매매 안 함"] + [names[i] for i in keep]
        L = dict([("매매 안 함", [0.0] * T)] + [(names[i], [-v for v in cols[i]]) for i in keep])
        lbar = {k: sum(v) / T for k, v in L.items()}
        rng = random.Random(seed)
        zeta = []
        for _ in range(boot):
            idx = [rng.randrange(T)]
            while len(idx) < T:
                idx.append(rng.randrange(T) if rng.random() < q else (idx[-1] + 1) % T)
            zeta.append({k: sum(L[k][j] for j in idx) / float(T) - lbar[k] for k in order})
        M, got, run = list(order), {}, 0.0
        while len(M) > 1:
            zb = [sum(z[k] for k in M) / len(M) for z in zeta]
            sd = {k: math.sqrt(sum((z[k] - c) ** 2 for z, c in zip(zeta, zb)) / boot) for k in M}
            avg = sum(lbar[k] for k in M) / len(M)
            tt = {k: (lbar[k] - avg) / sd[k] for k in M}
            tmax = max(tt.values())
            p = sum(1 for z, c in zip(zeta, zb) if max((z[k] - c) / sd[k] for k in M) > tmax) / float(boot)
            run = max(run, p)
            e = next(k for k in M if tt[k] == tmax)
            got[e] = run
            M.remove(e)
        got[M[0]] = 1.0
        return got

    def test_matches_the_appendix_by_hand(self):
        for seed, means in ((5, (0.6, 0.45, 0.35, 0, 0, 0, 0, 0)), (7, (0.6, 0, -0.6, -0.6))):
            names = self.NAMES[:len(means)]
            trades, dates = self.make(seed=seed, means=means)
            mc = lab.mcs(trades, dates, names)
            want = self.by_hand(trades, dates, names)
            self.assertEqual({r["rule"]: r["mcs_p"] for r in mc["rows"]}, {k: round(v, 4) for k, v in want.items()}, seed)

    def test_theorem_3_and_order(self):
        trades, dates = self.make(seed=5)
        mc = lab.mcs(trades, dates, self.NAMES)
        ps = [r["mcs_p"] for r in mc["rows"]]
        self.assertEqual(ps, sorted(ps, reverse=True))                # 마지막까지 남은 것부터: MCS p 는 내려간다 (정의 4)
        self.assertEqual(ps[0], 1.0)
        self.assertEqual(sorted(r["out_step"] for r in mc["rows"]), list(range(1, 10)))
        for r in mc["rows"]:
            self.assertEqual(r["in_set"], r["mcs_p"] >= mc["level"])  # 정리 3
        self.assertEqual(mc["size"], sum(1 for r in mc["rows"] if r["in_set"]))
        self.assertEqual((mc["tested"], mc["level"], mc["boot"], mc["q"]), (8, 0.10, 1000, lab.SPA_Q))
        self.assertEqual(lab.mcs(trades, dates, self.NAMES), mc)       # 시드 고정: 같은 답

    def test_a_clearly_better_rule_pushes_out_not_trading(self):
        trades, dates = self.make(seed=5, means=(0.8, -0.5, -0.5, -0.5))
        mc = lab.mcs(trades, dates, ["good", "bad1", "bad2", "bad3"])
        self.assertEqual([r["rule"] for r in mc["rows"] if r["in_set"]], ["good"])
        self.assertFalse(mc["no_trade_in"])
        text = " ".join(lab.mcs_lines(mc))
        self.assertIn("묶음에 남은 것 1개: good (MCS p 1.000).", text)
        self.assertIn("묶음에는 규칙 하나 (good) 만 남았습니다.", text)
        self.assertNotIn("가운데 어느 것이 가장 좋은지는 가리지 못했습니다", text)
        self.assertIn("매매 안 함은 묶음 밖입니다 (MCS p %.3f)" % mc["no_trade_p"], text)
        self.assertIn("미래 검증으로 다시 확인하세요", text)

    def test_no_skill_keeps_not_trading(self):
        trades, dates = self.make(seed=5, means=(0,) * 4)
        mc = lab.mcs(trades, dates, ["n1", "n2", "n3", "n4"])
        self.assertTrue(mc["no_trade_in"])
        text = " ".join(lab.mcs_lines(mc))
        self.assertIn("매매 안 함이 묶음 안에 있습니다. 매매 안 함이 가장 좋은 것보다 못하다고 말할 수 없다는 뜻입니다.", text)
        self.assertIn("MCS p 는 그것이 가장 좋을 확률이 아닙니다 (논문 2.3절)", text)
        self.assertIn("90% 묶음", text)

    def test_skips_and_not_computed(self):
        trades, dates = self.make(seed=5)
        few = [{"date": d, "R_net": 1.0} for d in dates[:9]]
        mc = lab.mcs(trades + [few, []], dates, self.NAMES + ["few", "none"])
        self.assertEqual((mc["rules"], mc["tested"], mc["skipped_few_days"], mc["skipped_no_trades"]), (10, 8, 1, 1))
        self.assertEqual(len(mc["rows"]), 9)
        self.assertIn("(거래일 120일, 거래가 난 거래일이 10일보다 적은 1개, 거래가 없는 1개는 뺌)", lab.mcs_lines(mc)[0])
        self.assertIsNone(lab.mcs(trades, dates[:9], self.NAMES))
        self.assertIsNone(lab.mcs([[], few], dates, ["none", "few"]))
        self.assertIn("계산하지 않았습니다", lab.mcs_lines(None)[0])

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        mc, rw = res["mcs"], res["rw"]
        self.assertEqual(mc["tested"], rw["tested"])                    # 6, 7번과 같은 규칙 + 매매 안 함
        self.assertEqual(len(mc["rows"]), mc["tested"] + 1)
        self.assertEqual(mc["size"], mc["rules_in"] + (1 if mc["no_trade_in"] else 0))
        text = lab.report(res)
        eight = next(i for i, x in enumerate(text) if x.startswith("8. 가장 좋은 것과 구별되지 않는 묶음"))
        self.assertLess(next(i for i, x in enumerate(text) if x.startswith("7.")), eight)
        self.assertLess(eight, next(i for i, x in enumerate(text) if x.startswith("9.")))
        self.assertNotIn("MCS", lab.verdict(res))


class BlockLengths(unittest.TestCase):
    """6~8번을 덩어리 평균 길이 2·4·8일로 다시 낸 요약 (block_check)."""
    make = staticmethod(RomanoWolf.make)
    NAMES = RomanoWolf.NAMES

    def checked(self, seed=5, means=(0.6, 0.45, 0.35, 0, 0, 0, 0, 0)):
        trades, dates = self.make(seed=seed, means=means)
        names = self.NAMES[:len(means)]
        rw, sp, mc = lab.block_check(trades, dates, names, lab.romano_wolf(trades, dates, names),
                                     lab.spa(trades, dates, names), lab.mcs(trades, dates, names))
        return trades, dates, names, rw, sp, mc

    def test_lengths_and_the_main_result(self):
        trades, dates, names, rw, sp, mc = self.checked()
        for res, fn, brief in ((rw, lab.romano_wolf, lab.rw_brief), (sp, lab.spa, lab.spa_brief), (mc, lab.mcs, lab.mcs_brief)):
            bb = res["by_block"]
            self.assertEqual([r["block"] for r in bb], [2, 4, 8])
            self.assertEqual([r["q"] for r in bb], [0.5, 0.25, 0.125])
            main = dict(res)
            del main["by_block"]
            self.assertEqual(bb[1], brief(main, 4))                          # 4일은 본 계산을 그대로 옮긴다
            self.assertEqual(bb[0], brief(fn(trades, dates, names, q=0.5), 2))   # 시드·횟수는 본 계산과 같다
            self.assertEqual(bb[2], brief(fn(trades, dates, names, q=0.125), 8))

    def test_eight_day_blocks_by_hand(self):
        """8일 덩어리 (q = 1/8): 통과한 규칙은 따로 짠 단계 검정, t 는 따로 짠 커널 분산, MCS p 는 따로 짠 부록 절차와 같다."""
        trades, dates, names, rw, sp, mc = self.checked(seed=6)
        b8 = rw["by_block"][2]
        short = lab.romano_wolf(trades, dates, names, boot=299, q=0.125)
        hand, first = RomanoWolf.fixed_level(trades, dates, names, q=0.125)
        self.assertEqual(({r["rule"] for r in short["rows"] if r["reject"]}, short["d1"]), (hand, round(first, 3)))
        self.assertEqual(set(b8["passed"]), hand)
        top = trades[names.index(b8["top"])]
        xs = lab.session_series(top, dates)
        self.assertEqual(b8["top_t"], round(statistics.mean(xs) / math.sqrt(RomanoWolf.kernel_var(xs, 0.125) / len(dates)), 3))
        self.assertEqual(sp["by_block"][2]["top_t"], b8["top_t"])          # SPA 의 t 도 같은 길이의 커널 분산
        want = ModelConfidenceSet.by_hand(trades, dates, names, q=0.125)
        m8 = mc["by_block"][2]
        self.assertEqual(m8["no_trade_p"], round(want["매매 안 함"], 4))
        self.assertEqual(m8["size"], sum(1 for v in want.values() if round(v, 4) >= 0.10))

    def test_lines_on_planted_and_null_rules(self):
        rw, sp, mc = self.checked()[3:]
        text = " ".join(lab.rw_lines(rw))
        self.assertIn("덩어리 평균 길이를 2·4·8일로 바꿔 보면 (4일이 위 계산, 표준오차도 그 길이로 다시 냄): 첫 단계 문턱 t "
                      "%s, 가장 큰 t %s, 통과한 규칙 %s개." % (
                          " / ".join("%+.2f" % r["d1"] for r in rw["by_block"]),
                          " / ".join("%+.2f" % r["top_t"] for r in rw["by_block"]),
                          " / ".join(str(r["rejected"]) for r in rw["by_block"])), text)
        self.assertIn("세 길이에서 통과한 규칙이 같습니다.", text)            # 심어 둔 세 규칙은 길이와 상관없이 남는다
        self.assertIn("알고리즘 7.1", text)
        self.assertIn("나은 규칙이 있다고 말할 수 있는지는 세 길이에서 같습니다.", " ".join(lab.spa_lines(sp)))
        self.assertIn("매매 안 함은 세 길이 모두 묶음 밖입니다.", " ".join(lab.mcs_lines(mc)))
        rw, sp, mc = self.checked(means=(0,) * 4)[3:]
        self.assertIn("세 길이 모두 통과한 규칙이 없습니다.", " ".join(lab.rw_lines(rw)))
        self.assertIn("각주 14", " ".join(lab.mcs_lines(mc)))

    def test_lines_when_the_answer_moves(self):
        rw = {"q": 0.25, "by_block": [
            {"block": 2, "d1": 2.4, "top": "a", "top_t": 2.6, "rejected": 1, "passed": ["a"]},
            {"block": 4, "d1": 2.5, "top": "a", "top_t": 2.55, "rejected": 1, "passed": ["a"]},
            {"block": 8, "d1": 2.6, "top": "b", "top_t": 2.5, "rejected": 0, "passed": []}]}
        line = lab.rw_block_line(rw)
        self.assertIn("통과한 규칙 1 / 1 / 0개. t 가 가장 큰 규칙은 길이에 따라 다릅니다. 통과한 규칙이 길이에 따라 다르니, "
                      "이 결과는 덩어리 길이에 기대고 있습니다.", line)
        rw["by_block"][2] = {"block": 8}                                     # 계산하지 못한 길이는 - 로, 결론 문장은 빼고
        line = lab.rw_block_line(rw)
        self.assertIn("첫 단계 문턱 t +2.40 / +2.50 / -", line)
        self.assertNotIn("길이에 따라", line)
        self.assertNotIn("길이 모두", line)
        sp = {"q": 0.25, "level": 0.05, "by_block": [
            {"block": n, "above_zero": True, "p": p, "crit": 1.7, "top_t": 2.0, "reject": p <= 0.05}
            for n, p in ((2, 0.03), (4, 0.04), (8, 0.08))]}
        line = lab.spa_block_line(sp)
        self.assertIn("p 0.030 / 0.040 / 0.080, 5% 문턱 t +1.70 / +1.70 / +1.70", line)
        self.assertIn("나은 규칙이 있다고 말할 수 있는지가 길이에 따라 다르니", line)
        mc = {"q": 0.25, "by_block": [{"block": n, "size": s, "no_trade_p": p, "no_trade_in": p >= 0.1}
                                      for n, s, p in ((2, 3, 0.2), (4, 2, 0.05), (8, 2, 0.04))]}
        self.assertIn("매매 안 함이 묶음 안인지가 길이에 따라 다르니", lab.mcs_block_line(mc))
        for f in (lab.rw_block_line, lab.spa_block_line, lab.mcs_block_line):
            self.assertIsNone(f({"q": 0.25}))                                # by_block 이 없는 예전 결과

    def test_skips_missing_results(self):
        trades, dates = self.make(seed=5)
        rw = lab.romano_wolf(trades, dates, self.NAMES)
        out = lab.block_check(trades, dates, self.NAMES, rw, None, None, lengths=(3, 6))
        self.assertEqual(out[1:], (None, None))
        self.assertEqual([r["block"] for r in rw["by_block"]], [3, 6])       # 본 계산 길이가 없으면 둘 다 다시 낸다
        self.assertEqual(rw["by_block"][0], lab.rw_brief(lab.romano_wolf(trades, dates, self.NAMES, q=1 / 3.0), 3))
        self.assertIn("덩어리 평균 길이를 3·6일로 바꿔 보면 (4일이 위 계산", lab.rw_block_line(rw))
        self.assertIn("두 길이", lab.rw_block_line(rw))

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        for k in ("rw", "spa", "mcs"):
            bb = res[k]["by_block"]
            self.assertEqual([r["block"] for r in bb], [2, 4, 8])
            self.assertEqual(bb[1]["tested"], res[k]["tested"])
        self.assertEqual(res["rw"]["by_block"][1]["d1"], res["rw"]["d1"])
        self.assertEqual(res["mcs"]["by_block"][1]["size"], res["mcs"]["size"])
        text = "\n".join(lab.report(res))
        self.assertEqual(text.count("덩어리 평균 길이를 2·4·8일로 바꿔 보면"), 3)
        self.assertNotIn("덩어리", lab.verdict(res))                       # 판정 문장은 그대로


class PlantedEdge(unittest.TestCase):
    """심은 우위 잡아내기 (planted_edge): 답을 아는 자료로 6번 검정과 워크포워드를 시험한다."""

    @classmethod
    def setUpClass(cls):
        cls.by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        cls.grid = lab.default_grid()
        cls.dates = sorted({d for days in cls.by.values() for d in days})
        cls.trades = [[dict(t, date=d) for days in cls.by.values() for d, Dd in days.items()
                       for t in [lab.run_rule(Dd, v, COST)] if t] for v in cls.grid]

    def run_it(self, **kw):
        kw = dict(dict(reps=24, boot=60, lengths=[62]), **kw)
        return lab.planted_edge(self.trades, self.dates, self.grid, 30, 10, 10, **kw)

    def test_fast_kernel_is_the_same_number(self):
        import random
        for n in (5, 40, 62, 250):
            xs = [random.Random(n).gauss(0.1, 1) for _ in range(n)]
            for q in (0.125, 0.25, 0.5, 1.0):
                self.assertAlmostEqual(lab.omega2_fast(xs, q), lab.spa_omega2(xs, q), places=10)

    def test_block_spans(self):
        import random
        rng = random.Random(4)
        lens = []
        for q in (0.25, 1.0):
            for _ in range(300):
                a, b = lab.block_spans(50, 80, q, rng)
                self.assertEqual(sum(y - x for x, y in zip(a, b)), 80)
                self.assertTrue(all(0 <= x < 50 and y > x for x, y in zip(a, b)))
                if q < 1:
                    lens += [y - x for x, y in zip(a, b)][:-1]               # 마지막 덩어리는 잘린다
                else:
                    self.assertEqual(len(a), 80)                             # 하루씩
        self.assertAlmostEqual(statistics.mean(lens), 4, delta=0.2)
        self.assertAlmostEqual(lens.count(1) / len(lens), 0.25, delta=0.03)  # 기하분포: 한 날짜리가 1/4

    def test_pack_sums_every_column_at_once(self):
        import random
        rng = random.Random(8)
        cols = [[rng.gauss(0, 3) for _ in range(30)] for _ in range(7)]
        idx = [rng.randrange(30) for _ in range(90)]
        days = lab.pack(cols)
        got = lab.unpack_means(sum(days[i] for i in idx), 7, 90)
        for c, g in zip(cols, got):
            self.assertAlmostEqual(g, sum(c[i] for i in idx) / 90, places=6)

    @staticmethod
    def passed_by_adjusted_p(ts, stars, level=0.05):
        """Romano·Wolf 2016 의 조정 p 로 통과한 규칙 번호."""
        order, out, p = sorted(range(len(ts)), key=lambda i: -ts[i]), set(), 0.0
        for a, k in enumerate(order):
            over = sum(1 for top in zip(*[stars[j] for j in order[a:]]) if max(top) >= ts[k])
            p = max(p, (over + 1) / (len(stars[0]) + 1.0))
            if p > level:
                break
            out.add(k)
        return out

    def test_kernel_range(self):
        """커널 분산 / 보통 분산은 lo ~ hi 안이고, 양 끝은 사인파 (느린 물결과 하루걸러 뒤집히는 것) 에서 닿는다."""
        import random
        for n, q in ((20, 0.25), (62, 0.25), (63, 0.5), (40, 1.0)):
            lo, hi = lab.kernel_range(n, q)
            self.assertGreater(lo, 0)
            for seed in range(40):
                rng, x, xs = random.Random(seed), 0.0, []
                for _ in range(n):
                    x = (seed % 5 - 2) * 0.45 * x + rng.gauss(0, 1)
                    xs.append(x)
                ratio = lab.spa_omega2(xs, q) / statistics.pvariance(xs)
                self.assertTrue(lo - 1e-9 <= ratio <= hi + 1e-9, (n, q, seed))
        lo, hi = lab.kernel_range(62, 0.25)
        for f, want in ((1, hi), (31, lo)):
            xs = [math.cos(2 * math.pi * f * i / 62) for i in range(62)]
            self.assertAlmostEqual(lab.spa_omega2(xs, 0.25) / statistics.pvariance(xs), want, places=9)

    def test_skipping_does_not_change_the_answer(self):
        """Redraws.passed 는 커널 분산을 거의 내지 않고도, 다시 뽑은 t 를 모두 내고 조정 p 로 거른 것과 같은 규칙을 통과시킨다."""
        import random
        sizes, used, full, below = set(), 0, 0, 0
        for seed in range(40):
            rng = random.Random(seed)
            T, q = rng.choice((30, 45, 62)), rng.choice((0.25, 0.5))
            shared = [rng.gauss(0, 1) for _ in range(T)]
            up = rng.choice((-0.6, 0.0, 0.5, 1.2))
            cols = [[(c + rng.gauss(rng.choice((0, up)), 1)) * (rng.random() < 0.6) for c in shared] for _ in range(6)]
            spans = [lab.block_spans(T, T, q, rng) for _ in range(99)]
            R = lab.Redraws(T, q, spans, lab.kernel_range(T, q))
            ts = {k: R.add(k, xs) for k, xs in enumerate(cols)}
            ranked, stars = [], [[] for _ in cols]
            for a, b in spans:
                idx = [i % T for x, y in zip(a, b) for i in range(x, y)]
                row = []
                for k, xs in enumerate(cols):
                    ys = [xs[i] for i in idx]
                    m, m0 = sum(ys) / T, sum(xs) / T
                    stars[k].append((m - m0) / math.sqrt(RomanoWolf.kernel_var(ys, q) / T))
                    row.append((R.screen(k, m, sum(y * y for y in ys) / T), k))
                ranked.append((sorted(row[:3], reverse=True), sorted(row[3:], reverse=True)))
            got = R.passed(ts, ranked, 4)                                   # 99번 중 4번까지: (4 + 1) / 100 = 5%
            used, full = used + sum(len(R.kept[k][2]) for k in ts), full + 6 * 99
            self.assertEqual(got, self.passed_by_adjusted_p([ts[k] for k in range(6)], stars), seed)
            self.assertAlmostEqual(R.star(2, 7), stars[2][7], places=9)
            sizes.add(len(got))
            below += max(ts.values()) <= 0
        self.assertGreater(len(sizes), 3)
        self.assertGreater(below, 0)                                        # 가장 큰 t 가 음수인 자료도 있었다
        self.assertLess(used, 0.5 * full)

    def test_every_sample_by_hand(self):
        """코드가 쓴 뽑기를 가로채, 거래 목록에서 정의대로 다시 센 횟수와 맞춘다."""
        calls, real = [], lab.block_spans

        def spy(n, size, q, rng):
            calls.append((q, real(n, size, q, rng)))
            return calls[-1][1]
        lab.block_spans = spy
        try:
            res = self.run_it(reps=12, boot=39, lengths=[50], edges=(0.0, 0.4))
        finally:
            lab.block_spans = real
        self.assertEqual(len(calls), 12 * 40)
        T, n, day = 50, len(self.dates), []
        for rs in self.trades:
            m = statistics.mean(x["R_net"] for x in rs)
            day.append([[x["R_net"] - m for x in rs if x["date"] == d] for d in self.dates])
        fams = {}
        for k, v in enumerate(self.grid):
            fams.setdefault((v["or_minutes"], v["stop"], v["target_r"]), []).append(k)
        fams = list(fams.values())
        self.assertEqual([len(f) for f in fams], [4] * 12)
        want = [[0, 0, 0], [0, 0, 0]]
        for rep in range(12):
            q, (a, b) = calls.pop(0)
            self.assertEqual(q, 1.0)                                         # 자료는 하루씩 다시 뽑는다
            D = [i % n for x, y in zip(a, b) for i in range(x, y)]
            draws = [[i % T for x, y in zip(*calls.pop(0)[1]) for i in range(x, y)] for _ in range(39)]
            for j, e in enumerate((0.0, 0.4)):
                add = [e if k in fams[rep] else 0.0 for k in range(48)]
                if not e:
                    seen_stars = {}
                ks, ts, stars = [], [], []
                for k in range(48):
                    ys = [sum(r + add[k] for r in day[k][i]) for i in D]
                    if sum(1 for i in D if day[k][i]) < 10:
                        continue
                    m, se = statistics.mean(ys), math.sqrt(lab.spa_omega2(ys, 0.25) / T)
                    ks.append(k)
                    ts.append(m / se)
                    if (k, add[k]) not in seen_stars:                        # 다시 뽑을 때마다 표준오차도 다시
                        seen_stars[k, add[k]] = [(statistics.mean(zs) - m) / math.sqrt(lab.spa_omega2(zs, 0.25) / T)
                                                 for zs in ([ys[i] for i in d] for d in draws)]
                    stars.append(seen_stars[k, add[k]])
                got = {ks[i] for i in self.passed_by_adjusted_p(ts, stars)}
                mine = got & set(fams[rep])
                want[j][0] += bool(mine if e else got)
                want[j][1] += bool(got - mine if e else got)
                out = []
                for i in range(30, T, 10):                                   # 워크포워드: 앞 30일에서 고르고 뒤 10일에서 확인
                    seen = [(k, [r + add[k] for u in D[i - 30:i] for r in day[k][u]]) for k in range(48)]
                    seen = [(round(statistics.mean(rs), 9), -k) for k, rs in seen if len(rs) >= 10]
                    if seen:
                        k = -max(seen)[1]
                        out += [r + add[k] for u in D[i:i + 10] for r in day[k][u]]
                if len(out) >= 2:
                    want[j][2] += statistics.mean(out) - 1.96 * statistics.stdev(out) / math.sqrt(len(out)) > 0
        self.assertEqual([[r["rw"], r["rw_other"], r["wf"]] for r in res["lengths"][0]["rows"]], want)
        self.assertGreater(want[1][0], want[0][0])

    def test_big_edges_are_found_and_no_edge_is_not(self):
        res = self.run_it(lengths=[62, 125])
        self.assertEqual(res, self.run_it(lengths=[62, 125]))                # 시드 고정: 같은 답
        self.assertEqual((res["reps"], res["groups"], res["rules"], res["with_trades"]), (24, 12, 48, 48))
        for x in res["lengths"]:
            rows = {r["edge"]: r for r in x["rows"]}
            self.assertLess(rows[0.0]["rw"], 10)                             # 우위가 없으면 드물게만 통과한다
            self.assertGreater(rows[0.5]["rw"], 18)                          # 큰 우위는 거의 늘 잡는다
            self.assertGreater(x["single"], rows[0.0]["rw"])                 # 문턱이 규칙 하나용이면 더 자주 잘못 통과한다
        a, b = res["lengths"]
        self.assertGreater(b["rows"][2]["rw"], a["rows"][2]["rw"])           # +0.2R: 자료가 길수록 더 잡는다

    def test_too_little_data(self):
        self.assertIsNone(lab.planted_edge(self.trades, self.dates[:9], self.grid, 30, 10, 10, reps=12, boot=39))
        self.assertIsNone(lab.planted_edge([[] for _ in self.grid], self.dates, self.grid, 30, 10, 10, reps=12, boot=39))
        with self.assertRaises(lab.LabError):
            self.run_it(boot=10)                                             # 10번으로는 5% 수준을 낼 수 없다
        self.assertIn("시험하지 못했습니다", lab.planted_lines(None)[0])

    def test_more_processes_same_answer(self):
        """프로세스를 나눠도, 나눌 수 없어 하나로 돌려도 답이 같다."""
        import importlib
        one = self.run_it(boot=19)
        self.assertEqual(self.run_it(boot=19, workers=2), one)               # 여기서는 다른 이름으로 불러서 하나로 돈다
        started, real = [], lab.concurrent.futures.ProcessPoolExecutor

        class Counted(real):
            def __init__(self, *a, **k):
                started.append(a)
                super().__init__(*a, **k)
        folder = os.path.dirname(os.path.abspath(lab.__file__))
        sys.path.insert(0, folder)
        lab.concurrent.futures.ProcessPoolExecutor = Counted
        try:
            named = importlib.import_module("lab")
            self.assertEqual(os.path.dirname(os.path.abspath(named.__file__)), folder)
            self.assertEqual(named.planted_edge(self.trades, self.dates, self.grid, 30, 10, 10, reps=24, boot=19, lengths=[62],
                                                workers=2), one)
        finally:
            lab.concurrent.futures.ProcessPoolExecutor = real
            sys.path.remove(folder)
            sys.modules.pop("lab", None)
        self.assertEqual(started, [(2,)])                                    # 정말 둘로 나눠 돌았다

        def refuse(*a, **k):
            raise OSError("no semaphores here")
        lab.concurrent.futures.ProcessPoolExecutor, dumps = refuse, lab.pickle.dumps
        lab.pickle.dumps = lambda x: b""
        try:
            self.assertEqual(self.run_it(boot=19, workers=2), one)
        finally:
            lab.concurrent.futures.ProcessPoolExecutor, lab.pickle.dumps = real, dumps
        self.assertTrue(1 <= lab.spare_cores() <= 4)

    def test_command_wants_every_group_once(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        config = os.path.join(tmp, "config.json")                            # 쓰는 사람의 trader-kr/config.json 은 읽지 않는다
        for cfg, extra, need in (({}, [], 12), ({}, ["--stop-pct", "5"], 20), ({"stop_rule": "pct:5"}, [], 20)):
            with open(config, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh)
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = lab.main(["run", "--symbols", "SYN001", "--offline", "no-such-folder", "--config", config,
                                 "--planted", str(need - 1)] + extra)
            self.assertEqual(code, 1)                                        # 자료를 읽기 전에 멈춘다
            self.assertIn("--planted 는 %d 이상입니다" % need, err.getvalue())
        groups = {}
        for v in lab.default_grid(5):
            groups.setdefault(lab.plant_group(v), []).append(v)
        self.assertEqual([len(g) for g in groups.values()], [4] * 20)

    def test_lengths_and_interval(self):
        self.assertEqual([lab.plant_lengths(n) for n in (62, 166, 167, 250, 400, 600)],
                         [[62, 250], [166, 250], [167, 500], [250, 500], [400, 750], [600]])
        lo, hi = lab.wilson(21, 240)
        self.assertAlmostEqual(lo, 0.0579, places=4)                         # 21 / 240: 손으로 (0.0955 ± 0.0366) / 1.0160
        self.assertAlmostEqual(hi, 0.1301, places=4)
        self.assertEqual(lab.wilson(0, 50)[0], 0.0)

    def test_report_and_verdict(self):
        plain = lab.experiment(self.by, self.grid, COST, train=30, test=10, min_trades=10)
        self.assertNotIn("planted", plain)                                   # --planted 를 줄 때만 낸다
        self.assertNotIn("심은 우위", "\n".join(lab.report(plain)))
        rows = [{"edge": e, "rw": a, "rw_other": 1, "wf": b} for e, a, b in ((0.0, 24, 1), (0.1, 30, 2), (0.2, 90, 9), (0.3, 200, 80))]
        long = [dict(r, rw=min(240, 2 * r["rw"]) if r["edge"] else 8) for r in rows]
        res = dict(plain, planted={"reps": 240, "groups": 12, "edges": [0.0, 0.1, 0.2, 0.3], "level": 0.05, "base_sessions": 62, "lengths": [
            {"sessions": 62, "single": 96, "rows": rows}, {"sessions": 250, "single": 84, "rows": long}]})
        text = "\n".join(lab.report(res))
        self.assertIn("10. 심은 우위 잡아내기 (참고)", text)
        self.assertRegex(text, r"62 거래일, 동시 검정 +10% +12% +38% +83%")
        self.assertRegex(text, r"62 거래일, 워크포워드 +0% +1% +4% +33%")
        self.assertIn("거래당 +0.2R 우위를 동시 검정이 잡아낸 비율은 62 거래일 38%, 250 거래일 75% 입니다.", text)
        self.assertIn("시험한 크기 (0.1, 0.2, 0.3R) 가운데 동시 검정이 열 번에 여덟 번 이상 잡아낸 가장 작은 것은 62 거래일 +0.3R, "
                      "250 거래일 +0.3R 입니다.", text)
        self.assertIn("62 거래일 10% (95% 구간 7 ~ 14%), 250 거래일 3% (95% 구간 2 ~ 6%) 입니다. 목표는 5% 이하입니다.", text)
        self.assertIn("62 거래일에서는 목표보다 자주 잘못 통과하니", text)
        self.assertIn("   250 거래일은 구간이 목표를 걸쳐", text)
        self.assertIn("62 거래일 40%, 250 거래일 35% 로 커집니다.", text)
        self.assertEqual(lab.verdict(res), lab.verdict(plain))               # 판정 문장은 그대로
        res["planted"]["lengths"] = [dict(res["planted"]["lengths"][0], rows=[dict(r, rw=5) for r in rows])]
        text = " ".join(lab.planted_text(res["planted"]))
        self.assertIn("가장 작은 것은 62 거래일 없음 입니다.", text)
        self.assertNotIn("목표보다 자주", text)
        self.assertNotIn("걸쳐", text)                                       # 5 / 240 의 구간은 목표 아래다


class SharpeHaircut(unittest.TestCase):
    """여러 번 시험한 만큼 깎은 샤프 (Harvey, Liu 2015)."""

    def test_t_distribution(self):
        for t, df, want in ((2.0, 10, 0.036694), (1.812461, 10, 0.05), (2.228139, 10, 0.025), (3.0, 1, 0.102416),
                            (-1.5, 5, 0.903048), (0.0, 7, 0.5)):
            self.assertAlmostEqual(lab.t_sf(t, df), want, places=6)
        for p in (0.4, 0.05, 1e-4, 1e-12):
            self.assertAlmostEqual(lab.t_sf(lab.t_isf(p, 30), 30) / p, 1.0, places=6)
        self.assertAlmostEqual(lab.t_sf(1.959964, 10 ** 6), 0.025, places=5)    # 자유도가 크면 정규분포

    def test_paper_exhibit_1(self):
        """논문 표 1 (독립 가정 식 4, 양쪽 검정): 깎은 연 샤프와 깎은 비율. 표의 월 평균·표준편차·t 로 T 를 되짚는다."""
        rows = (("E/P", .43, 2.99, .43, 3.47, ((10, .31, 26.6), (50, .21, 50.0), (100, .16, 61.6))),
                ("MOM", .67, 4.70, 1.36, 7.03, ((10, .60, 10.9), (50, .54, 19.2), (100, .51, 23.0))),
                ("BAB", .78, 7.29, .70, 3.09, ((10, .74, 4.6), (50, .72, 7.9), (100, .71, 9.3))))
        for nm, sr, t, mean, sd, cases in rows:
            T = round((t / (mean / sd)) ** 2)
            ps = 2 * lab.t_sf(t, T - 1)
            for N, hsr, hc in cases:
                pm = 1 - (1 - ps) ** N
                h = sr * lab.t_isf(pm / 2, T - 1) / t
                self.assertAlmostEqual(h, hsr, delta=0.011, msg=(nm, N))
                self.assertAlmostEqual(100 * (sr - h) / sr, hc, delta=0.15, msg=(nm, N))

    def test_paper_adjustment_example(self):
        """논문 15-16쪽 예: p 6개의 본페로니, 홀름, BHY 조정 p."""
        a = lab.adjusted_ps([0.005, 0.009, 0.0128, 0.0135, 0.045, 0.06])
        self.assertEqual([round(x, 4) for x in a["bonferroni"]], [0.03, 0.054, 0.0768, 0.081, 0.27, 0.36])
        self.assertEqual([round(x, 4) for x in a["holm"]], [0.03, 0.045, 0.0512, 0.0512, 0.09, 0.09])
        self.assertEqual([round(x, 4) for x in a["bhy"]], [0.0496, 0.0496, 0.0496, 0.0496, 0.06, 0.06])
        b = lab.adjusted_ps([0.06, 0.005, 0.045, 0.009, 0.0135, 0.0128])                 # 입력 순서 그대로 돌려준다
        self.assertEqual(round(b["bhy"][0], 4), 0.06)
        self.assertEqual(round(b["holm"][1], 4), 0.03)

    def test_haircut_on_planted_rules(self):
        trades, dates = RomanoWolf.make(seed=5)
        hc = lab.haircut(trades, dates, RomanoWolf.NAMES)
        T = len(dates)
        best = hc["best"]
        self.assertEqual(best["rule"], "s1")
        self.assertEqual(best["sharpe"], max(r["sharpe"] for r in hc["rows"]))
        self.assertAlmostEqual(best["p"], lab.t_sf(best["sharpe"] * math.sqrt(T), T - 1), delta=best["p"] * 1e-3)
        self.assertEqual(best["p_holm"], best["p_bonferroni"])                            # 가장 작은 p 에서는 같다
        for r in hc["rows"]:
            if r["sharpe"] > 0:
                for k in lab.HAIRCUT_KEYS:
                    self.assertLessEqual(r["hsr_year_" + k], r["sharpe_year"])
                    self.assertTrue(0 <= r["cut_" + k] <= 1)
                    if r["hsr_year_" + k] > 0:                                             # 깎은 샤프의 p = 조정 p (식 5)
                        h = r["hsr_year_" + k] / math.sqrt(lab.YEAR_SESSIONS)
                        self.assertAlmostEqual(lab.t_sf(h * math.sqrt(T), T - 1) / r["p_" + k], 1, delta=0.02)
                    else:
                        self.assertGreaterEqual(r["p_" + k], 0.5)
            else:
                self.assertNotIn("cut_avg", r)
        self.assertEqual(hc["positive"], sum(1 for r in hc["rows"] if r["sharpe"] > 0))
        text = " ".join(lab.haircut_lines(hc))
        self.assertIn("샤프가 가장 높은 s1: 연 환산 %+.2f" % best["sharpe_year"], text)
        self.assertIn("본페로니·홀름 %+.2f (%.0f%% 깎임)" % (best["hsr_year_holm"], 100 * best["cut_holm"]), text)
        self.assertIn("한쪽 (평균 > 0) 으로 봅니다", text)

    def test_nothing_to_cut(self):
        trades, dates = RomanoWolf.make(seed=5, means=(-0.5, -0.4, -0.6))
        hc = lab.haircut(trades, dates, ["a", "b", "c"])
        self.assertEqual(hc["positive"], 0)
        self.assertIn("샤프가 0 보다 큰 규칙이 없어 깎을 것이 없습니다. 샤프가 가장 높은 규칙은 %s" % hc["best"]["rule"],
                      " ".join(lab.haircut_lines(hc)))
        hc = lab.haircut(trades + [[]], dates, ["a", "b", "c", "none"])               # 거래 없는 규칙은 M 에서 빠지고 적힌다
        self.assertEqual((hc["rules"], hc["tested"]), (4, 3))
        self.assertIn("(거래일 120일, 거래가 없어 샤프를 못 낸 규칙 1개는 뺌)", lab.haircut_lines(hc)[0])
        self.assertIsNone(lab.haircut(trades[:1], dates, ["a"]))                     # 규칙 하나
        self.assertIsNone(lab.haircut(trades, dates[:9], ["a", "b", "c"]))           # 거래일 9일
        self.assertIn("계산하지 않았습니다", lab.haircut_lines(None)[0])

    def test_on_the_demo_grid(self):
        by = {"SYN001": lab.full_sessions(synth.make_history()), "SYN002": lab.full_sessions(second_symbol())}
        res = lab.experiment(by, lab.default_grid(), COST, train=30, test=10, min_trades=10)
        hc, ds = res["haircut"], res["dsr"]
        self.assertEqual(hc["tested"], ds["rules_with_sharpe"])                       # 5번 DSR 과 같은 샤프, 같은 규칙
        self.assertEqual(hc["best"]["rule"], ds["best_rule"])
        self.assertEqual(hc["best"]["sharpe"], ds["best_sharpe"])
        text = lab.report(res)
        nine = next(i for i, x in enumerate(text) if x.startswith("9. 여러 번 시험한 만큼 깎은 샤프"))
        self.assertLess(nine, next(i for i, x in enumerate(text) if x.startswith("고른 규칙의 시험 기간 성적")))
        self.assertNotIn("Harvey", lab.verdict(res))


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
