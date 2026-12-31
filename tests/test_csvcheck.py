import contextlib
import csv
import datetime
import io
import itertools
import json
import math
import os
import random
import tempfile
import unittest

from _load import ROOT, load
from krcommon import synth

C = load("trader-kr-lab", "csvcheck")
lab = C.lab
EXAMPLE = os.path.join(ROOT, "trader-kr-lab", "example-returns.csv")


def weekdays(n):
    return [d.isoformat() for d in synth.business_days(synth.PLAN_DAY, n)]


def noise(n, k, seed=3, mean=0.0, sd=0.01):
    r = random.Random(seed)
    return [[r.gauss(mean, sd) for _ in range(k)] for _ in range(n)]


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def put(self, data, name="r.csv"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def table(self, head="date,a,b", rows=None, days=None, cell="%.6f", sep=","):
        rows = rows if rows is not None else noise(40, 2)
        days = days or weekdays(len(rows))
        return "\n".join([head] + [sep.join([d] + [cell % x for x in r]) for d, r in zip(days, rows)]) + "\n"


class Reading(Files):
    def same(self, data, **kw):
        want, got = C.load(self.put(self.table())), C.load(self.put(data, "x.csv"), **kw)
        self.assertEqual(got["dates"], want["dates"])
        for a, b in zip(got["cols"], want["cols"]):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=6)
        return got

    def test_common_file_shapes_read_the_same(self):
        t, rows = self.table(), noise(40, 2)
        self.same("\ufeff" + t.replace("\n", "\r\n"))                                   # 엑셀 UTF-8
        self.same(t.encode("utf-16"))
        self.same(self.table("date\ta\tb", sep="\t"))
        self.same(self.table("date;a;b", sep=";"))
        self.same(t.replace("\n", ",\n"))                                               # 줄 끝에 남은 쉼표
        self.same(t.replace("\n", "\r"))                                                # 옛 맥의 줄바꿈
        self.same("\n".join(t.split("\n")[:1] + t.strip().split("\n")[:0:-1]))          # 최근 날짜부터
        self.same(self.table(days=[d.replace("-", "") for d in weekdays(40)]))
        self.same(self.table(days=[d.replace("-", ". ").replace(" ", "") for d in weekdays(40)]))
        self.same(self.table(days=[d + " 00:00:00" for d in weekdays(40)]))
        pct = [[100 * round(x, 6) for x in r] for r in rows]
        self.same(self.table(rows=pct, cell="%.8f"), unit="pct")
        self.same(self.table(rows=pct, cell="%.8f%%"))
        got = self.same(self.table("날짜,추세,역추세").encode("cp949"))                 # 한글 엑셀의 CSV
        self.assertEqual(got["names"], ["추세", "역추세"])

    def test_blank_cells_are_days_off(self):
        d = C.load(self.put(self.table().replace(self.table().split("\n")[5], weekdays(40)[4] + ",,0.01")))
        self.assertEqual((d["cols"][0][4], d["cols"][1][4], d["blanks"]), (0.0, 1.0, 1))

    def test_equity_curve_becomes_daily_returns(self):
        rows, lv, out = noise(41, 2), [100.0, 1.0], []
        for i, r in enumerate(rows):
            lv = [x * (1 + (y if i else 0)) for x, y in zip(lv, r)]
            out.append(list(lv))
        d = C.load(self.put(self.table(rows=out, cell="%.12f")), equity=True)
        self.assertEqual(d["dates"], weekdays(41)[1:])
        for i, r in enumerate(rows[1:]):
            self.assertAlmostEqual(d["cols"][0][i], 100 * r[0], places=6)
            self.assertAlmostEqual(d["cols"][1][i], 100 * r[1], places=6)
        self.assertEqual(C.to_returns("a", [None, 2.0, None, 3.0]), [None, None, 0.5])       # 빈칸은 앞값 그대로

    def test_benchmark_is_subtracted(self):
        path = self.put(self.table())
        raw, d = C.load(path), C.load(path, bench="b")
        self.assertEqual(d["names"], ["a"])
        self.assertEqual(d["cols"][0], [round(x - y, 10) for x, y in zip(*raw["cols"])])
        gap = self.table().replace(self.table().split("\n")[5], weekdays(40)[4] + ",0.01,")
        with self.assertRaisesRegex(C.CheckError, "빈칸"):
            C.load(self.put(gap), bench="b")
        with self.assertRaisesRegex(C.CheckError, "--bench c"):
            C.load(path, bench="c")

    def test_stops_instead_of_guessing(self):
        t, days = self.table(), weekdays(40)
        rising = [[100.0 + i, 50.0 + i] for i in range(40)]
        drift = [[0.01 * i - 0.1 + x for x in r] for i, r in enumerate(noise(40, 2, sd=0.001))]
        for bad, why in ((b"", "빈 파일"), ("date,a,b\n", "0줄뿐"), (t.split("\n", 1)[1], "첫 줄에 이름"),
                         ("date\n" + "\n".join(days), "다른 칸이 없"), (t.replace("date,a,b", "date,a,a"), "두 번"),
                         (t.replace("date,a,b", "date,,b"), "이름이 빈"),
                         (t + "2026-13-40,0.1,0.1\n", "날짜"), (t + "2026/1-02,0.1,0.1\n", "날짜"),
                         (t + t.split("\n")[1] + "\n", "두 번"), (t + "2026-12-01,abc,0.1\n", "숫자로 읽지 못"),
                         (t + "2026-12-01,inf,0.1\n", "숫자로 읽지 못"), (t + '2026-12-01,"1,200",0.1\n', "숫자로 읽지 못"),
                         (t + "2026-12-01,1%,0.1\n", "섞여"), (t + "2026-12-01,0.1,0.1,0.1\n", "첫 줄보다 많"),
                         (self.table(rows=noise(29, 2)), "29줄뿐"), (self.table(rows=rising), "--equity"),
                         (self.table(rows=drift), "--equity"), (self.table(rows=noise(40, 2, sd=1.0)), "--unit pct")):
            with self.assertRaisesRegex(C.CheckError, why):
                C.load(self.put(bad))
        with self.assertRaisesRegex(C.CheckError, "0 이하"):
            C.load(self.put(t), equity=True)
        self.assertEqual(C.load(self.put(self.table(rows=noise(40, 2, sd=1.0))), unit="원")["unit"], "원")
        C.load(self.put(self.table(rows=drift)), as_is=True)
        with self.assertRaisesRegex(C.CheckError, "날짜 31개"):
            C.load(self.put(self.table(rows=[[1.0 + i, 2.0] for i in range(30)])), equity=True)
        with self.assertRaisesRegex(C.CheckError, "UTF-8"):
            C.load(self.put(t.encode("utf-16") + b"x"))

    def test_cumulative_columns_are_caught_in_short_files_too(self):
        r, caught, wrong = random.Random(2), 0, 0
        for _ in range(200):
            xs = [r.gauss(0, 0.01) for _ in range(40)]
            caught += C.looks_cumulative(list(itertools.accumulate(xs))) is not None
            wrong += C.looks_cumulative(xs) is not None
        self.assertGreater(caught, 180)
        self.assertEqual(wrong, 0)

    def test_periods_per_year(self):
        self.assertEqual(C.period_of(["%d-%02d-28" % (2020 + i // 12, i % 12 + 1) for i in range(40)]), "month")
        d0 = datetime.date(2024, 1, 5)
        days = lambda step, n: [(d0 + datetime.timedelta(days=step * i)).isoformat() for i in range(n)]
        self.assertEqual(C.per_year(weekdays(250)), 250)
        self.assertEqual((C.per_year(days(1, 200)), C.per_year(days(7, 60))), (365, 52))
        self.assertEqual(C.per_year(["%d-%02d-28" % (2020 + i // 12, i % 12 + 1) for i in range(40)]), 12)
        self.assertEqual(C.per_year(days(14, 60)), 26)


class Answers(Files):
    @classmethod
    def setUpClass(cls):
        cls.example = C.check(C.load(EXAMPLE))

    def test_same_answers_as_the_lab_on_the_same_trades(self):
        """거래를 날짜별로 더해 CSV 로 옮기면 5 ~ 9번 답이 lab.py 와 같다."""
        r, dates, names = random.Random(5), weekdays(60), ["r%d" % i for i in range(5)]
        trades = [[{"date": d, "R_net": r.gauss(0.05 * i, 1)} for d in dates for _ in range(r.choice((0, 1, 2)))]
                  for i in range(5)]
        path = os.path.join(self.tmp.name, "t.csv")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["date"] + names)
            for d in dates:
                day = [[x["R_net"] for x in t if x["date"] == d] for t in trades]
                w.writerow([d] + [repr(sum(v)) if v else "" for v in day])
        res = C.check(C.load(path, unit="R"), 250)
        rw = lab.romano_wolf(trades, dates, names, C.SEED)
        self.assertEqual([(x["rule"], x["t"], x["p_adj"]) for x in res["rw"]["rows"]],
                         [(x["rule"], x["t"], x["p_adj"]) for x in rw["rows"]])
        self.assertEqual(res["rw"]["d1"], rw["d1"])
        self.assertEqual(res["spa"]["p"], lab.spa(trades, dates, names, C.SEED)["p"])
        self.assertEqual(res["mcs"]["rules_in"], lab.mcs(trades, dates, names, C.SEED)["rules_in"])
        ds, hc = lab.deflated_sharpe(trades, dates, names), lab.haircut(trades, dates, names)
        for k in ("best_sharpe", "best_sharpe_year", "dsr", "sr0", "mintrl_zero"):
            self.assertEqual(res["dsr"][k], ds[k], k)
        self.assertEqual(res["haircut"]["best"]["hsr_year_holm"], hc["best"]["hsr_year_holm"])
        self.assertEqual(res["set_aside"], [])

    def test_luck_only_example(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            self.assertEqual(fh.read().split("\n")[:-1], [",".join(r) for r in synth.rule_returns()])
        res = self.example
        self.assertEqual((res["rules"], res["sessions"], res["per_year"], res["passed"]), (12, 250, 250, 0))
        lo, hi = res["oos"]["ci"]
        self.assertTrue(lo < 0 < hi)
        for en in (False, True):
            text = "\n".join(C.report(res, "example-returns.csv", en))
            self.assertIn("told apart from luck" if en else "운과 구별되지 않습니다", text)
            self.assertIn("not financial advice", text)
            if en:
                self.assertTrue(text.isascii())
            else:
                for word in (" R ", "단타", "거래당", "--planted"):
                    self.assertNotIn(word, text)

    def test_docs_show_the_real_output(self):
        """문서에 옮긴 예시 출력이 지금 출력과 글자까지 같다."""
        res = self.example
        for name, en, mark in (("README.md", False, "   규칙 "), ("README.en.md", True, "   rule "),
                               ("trader-kr-lab/SKILL.md", False, "백테스트 검정: example-returns.csv")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                blocks = [b.split("```")[0].strip("\n").split("\n") for b in fh.read().split("```text\n")[1:]]
            shown = [b for b in blocks if b[0].startswith(mark) and "rule_05" in "".join(b)]
            self.assertEqual(len(shown), 1, name)
            real = C.report(res, "example-returns.csv", en)
            self.assertEqual([x for x in shown[0] if x not in real], [], name)
            if name.endswith("SKILL.md"):
                self.assertEqual(shown[0], real)

    def test_result_names_are_the_promised_ones(self):
        """버전 약속 (VERSIONING.md): --json 의 맨 위 이름은 더하기만 한다. 더했으면 names.json 에도 적는다."""
        up = [[x + 0.002 for x in r] for r in noise(60, 2, seed=3)]
        two, one = self.put(self.table("date,a,b", up)), self.put(self.table("date,a", [r[:1] for r in up]), "one.csv")
        seen = set()
        for argv in ([EXAMPLE], [two, "--tried", "50"], [one]):              # 조건이 맞아야 나오는 이름 (tried_cut, one) 까지
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(C.main(argv + ["--json"]), 0)
            seen |= set(json.loads(out.getvalue()))
        with open(os.path.join(ROOT, "tests", "promise", "names.json"), encoding="utf-8") as fh:
            self.assertEqual(sorted(seen), json.load(fh)["csvcheck --json"])

    def test_year_scale_changes_only_yearly_numbers(self):
        doc = C.load(EXAMPLE)
        for k in ("cols", "names", "on"):
            doc[k] = doc[k][3:5]
        a, b = C.check(doc, 250), C.check(doc, 52)
        k = math.sqrt(52 / 250.0)
        self.assertAlmostEqual(b["table"][1]["sharpe_year"], k * a["table"][1]["sharpe_year"], places=2)
        self.assertAlmostEqual(b["dsr"]["best_sharpe_year"], k * a["dsr"]["best_sharpe_year"], places=2)
        self.assertAlmostEqual(b["haircut"]["best"]["hsr_year_holm"], k * a["haircut"]["best"]["hsr_year_holm"], places=2)
        self.assertAlmostEqual(b["detectable_year"], k * a["detectable_year"], places=1)
        self.assertEqual((a["dsr"]["dsr"], a["pbo"], a["rw"]["d1"]), (b["dsr"]["dsr"], b["pbo"], b["rw"]["d1"]))

    def test_a_planted_edge_is_found_and_tried_takes_it_back(self):
        rows = [[x + (0.006 if i == 1 else 0) for i, x in enumerate(r)] for r in noise(200, 3, seed=8)]
        doc = C.load(self.put(self.table("date,a,good,c", rows)))
        res = C.check(doc)
        self.assertEqual([x["rule"] for x in res["rw"]["rows"] if x["p_adj"] <= 0.05], ["good"])
        self.assertEqual(res["passed"], 1)
        self.assertGreater(res["oos"]["ci"][0], 0)
        self.assertIn("고른 뒤에도 벌었고", C.verdict(res))
        self.assertIn("앞으로의 자료로 다시", C.verdict(res))
        weak = [[x + (0.004 if i == 1 else 0) for i, x in enumerate(r)] for r in noise(200, 3, seed=8)]
        doc = C.load(self.put(self.table("date,a,good,c", weak)))
        few, many = C.check(doc), C.check(doc, tried=10 ** 7)
        self.assertEqual((many["rw"]["rejected"], many["passed"]), (1, 0))
        self.assertGreater(many["detectable_year"], few["detectable_year"])                 # 문턱이 오르면 놓치는 크기도 커진다
        self.assertIn("10000000개를 시험한 것을 감안하면 없습니다", C.verdict(many))
        with self.assertRaisesRegex(C.CheckError, "--tried"):
            C.check(doc, tried=2)

    def test_tried_is_asked_of_every_rule_that_passed(self):
        rows = [[a + 0.006, b + 0.0024, c] for a, b, c in noise(250, 3, seed=8)]
        doc = C.load(self.put(self.table("date,strong,mid,c", rows)))
        self.assertEqual(sorted(C.check(doc)["passed_rules"]), ["mid", "strong"])
        self.assertEqual(C.check(doc, tried=2000)["passed_rules"], ["strong"])

    def test_tried_count_is_bonferroni(self):
        sr, T = 0.2, 250
        p, h = C.bonferroni_cut(sr, T, 10)
        self.assertAlmostEqual(p, 10 * lab.t_sf(sr * math.sqrt(T), T - 1), places=12)
        self.assertAlmostEqual(lab.t_sf(h * math.sqrt(T), T - 1), p, places=6)
        self.assertEqual(C.bonferroni_cut(0.01, T, 50), (1.0, 0.0))

    def test_one_rule_leaves_out_the_picking_lines(self):
        rows = [[r[0]] for r in noise(60, 1, seed=4)]
        res = C.check(C.load(self.put(self.table("date,a", rows))))
        for k in ("oos", "pbo", "dsr", "spa", "mcs", "haircut"):
            self.assertNotIn(k, res)
        self.assertEqual([r["key"] for r in C.glance_rows(res)], ["one", "psr", "rw", "size"])
        good = C.check(C.load(self.put(self.table("date,a", [[r[0] + 0.006] for r in rows]))))
        self.assertEqual(good["passed"], 1)
        self.assertIn("--tried", C.verdict(good))
        lost = C.check(C.load(self.put(self.table("date,a", [[r[0] - 0.006] for r in rows]))))
        self.assertIn("잃었습니다", C.verdict(lost))

    def test_rules_that_cannot_be_tested_are_named_and_still_count_as_tries(self):
        rows = [[a, b, 0.0, 0.03 if i < 9 else 0.0, 0.001] for i, (a, b) in enumerate(noise(60, 2, seed=4))]
        res = C.check(C.load(self.put(self.table("date,a,b,idle,nine,same", rows)), as_is=True))
        self.assertEqual([(x["rule"], x["why"], x["active"]) for x in res["set_aside"]],
                         [("idle", "few", 0), ("nine", "few", 9), ("same", "flat", 60)])
        self.assertEqual((res["rules"], res["tested"], res["tries"], len(res["table"])), (5, 2, 5, 2))
        self.assertIn("검정하지 않은 규칙 3개: idle, nine, same", "\n".join(C.report(res, "x")))
        for bad in ([[0.0, 0.0]] * 40, [[-0.01, 0.0]] * 40):
            with self.assertRaisesRegex(C.CheckError, "검정할 규칙이 없습니다"):
                C.check(C.load(self.put(self.table(rows=bad)), as_is=True))

    def test_picks_use_the_mean_of_the_whole_window(self):
        """창 끝에서 며칠만 돈 규칙을 그 며칠의 평균으로 고르지 않고, 멈춘 규칙의 그 뒤는 0 으로 센다."""
        rows = [[0.002 + a, (0.008 + b) if 88 <= i < 100 else 0.0] for i, (a, b) in enumerate(noise(200, 2, seed=1, sd=0.004))]
        res = C.check(C.load(self.put(self.table("date,steady,late", rows))))
        self.assertEqual(res["folds"][0]["rule"], "steady")
        rows = [[0.01 + a if i < 100 else 0.0, b] for i, (a, b) in enumerate(noise(200, 2, seed=1, sd=0.004))]
        res = C.check(C.load(self.put(self.table("date,stopped,other", rows))))
        self.assertEqual((res["folds"][0]["rule"], res["folds"][0]["test_trades"], res["folds"][0]["test_avg_R_net"]), ("stopped", 20, 0.0))
        self.assertEqual(res["oos"]["trades"], 100)

    def test_benchmark_wording(self):
        """기준을 빼면 0 은 본전이 아니라 기준이다. 벌었다거나 잃었다고 하지 않고, 쉰 날은 성적이 난 날로 세지 않는다."""
        rows = [[a, b if i % 20 == 0 else 0.0, c] for i, (a, b, c) in enumerate(noise(100, 3))]
        for shift in (-0.02, 0.0, 0.02):
            data = self.table("date,a,five,KOSPI", [[a + shift, b, c] for a, b, c in rows])
            for head, d in (("one", data), ("two", self.table("date,a,b,KOSPI", [[r[0] + shift, r[2] * 0.5 + shift + 0.001 * (i % 3), r[2]]
                                                                                 for i, r in enumerate(rows)]))):
                res = C.check(C.load(self.put(d), bench="KOSPI", as_is=True))
                self.assertEqual(res["tested"], 1 if head == "one" else 2)
                ko, en = ("\n".join(C.report(res, "x", e)) for e in (False, True))
                for word in ("매매 안 함", "벌었", "잃"):
                    self.assertNotIn(word, ko)
                for word in ("not trading", "money", "earn", "lost"):
                    self.assertNotIn(word, en)
                self.assertIn("기준: KOSPI", ko)
        self.assertEqual(C.check(C.load(self.put(data), bench="KOSPI", as_is=True))["set_aside"][0]["active"], 5)

    def test_period_words(self):
        d0, rows = datetime.date(2020, 1, 3), noise(60, 2, seed=6)
        for step, ko, en in ((7, ("한 주 평균", "성적 난 주", "30주"), ("weekly mean", "a week", "30 weeks")),
                             (30, ("한 달 평균", "성적 난 달", "30개월"), ("monthly mean", "a month", "30 months")),
                             (14, ("한 줄 평균", "성적 난 줄", "30줄"), ("per-row mean", "a row", "30 rows"))):
            days = [(d0 + datetime.timedelta(days=step * i)).isoformat() for i in range(60)]
            res = C.check(C.load(self.put(self.table(rows=rows, days=days))))
            for words, e in ((ko, False), (en, True)):
                text = "\n".join(C.report(res, "x", e))
                for w in words:
                    self.assertIn(w, text)
                for w in ("하루 ", "a day", " days", "daily"):
                    self.assertNotIn(w, text)

    def test_trade_dates_only_is_not_called_weekly(self):
        """거래한 날만 적은 파일은 1년에 50줄 남짓이어도 한 줄이 한 주가 아니다."""
        day, days = datetime.date(2024, 1, 2), []
        while len(days) < 60:
            days.append(day.isoformat())
            day += datetime.timedelta(days=(1, 2, 3, 12, 17)[len(days) % 5])
        self.assertEqual((C.per_year(days), C.period_of(days)), (52, "row"))

    def test_no_cut_off_when_a_rule_was_active_only_briefly(self):
        rows = [[a, -0.01 - 0.001 * (i % 3) if 20 <= i < 30 else 0.0, -0.01 - 0.001 * (i % 3) if 90 <= i < 100 else 0.0]
                for i, (a,) in enumerate(noise(120, 1, seed=2))]
        path = self.put(self.table("date,a,b,c", rows))
        for tried in (None, 20):
            res = C.check(C.load(path), tried=tried)
            self.assertEqual((res["rw"]["d1"], res["detectable_year"], res["passed"]), (None, None, 0))
            for en in (False, True):
                self.assertIn("not computed" if en else "문턱을 못 냄", "\n".join(C.report(res, "x", en)))

    def test_tiny_units_keep_their_sign(self):
        rows = [[(a + 0.008) * 1e-4, b * 1e-4] for a, b in noise(120, 2)]
        res = C.check(C.load(self.put(self.table(rows=rows, cell="%.10f")), unit="BTC"))
        self.assertEqual(res["passed"], 1)
        self.assertGreater(max(r["avg_R_net"] for r in res["table"]), 0)
        self.assertNotIn("+0.000 BTC", "\n".join(C.report(res, "x")))
        self.assertEqual([C.num(v, "%") for v in (0, 0.5, -0.01, 0.0012)], ["+0.000%", "+0.500%", "-0.010%", "+0.0012%"])

    def test_all_losing_rules_are_called_losing(self):
        res = C.check(C.load(self.put(self.table(rows=[[a - 0.004, b - 0.004] for a, b in noise(100, 2)]))))
        self.assertIn("2개 모두 이 기간 평균이 0 이하", C.verdict(res))
        self.assertNotIn("우위가 없다는 뜻은 아닙니다", C.verdict(res))

    def test_absurd_sharpe_is_questioned(self):
        res = C.check(C.load(self.put(self.table(rows=[[a + 0.01, b] for a, b in noise(60, 2)]))))
        self.assertIn("파일부터 확인하세요", "\n".join(C.report(res, "x")))
        self.assertNotIn("파일부터", "\n".join(C.report(self.example, "x")))


class Verdicts(unittest.TestCase):
    """판정 문장은 표와 어긋나지 않아야 한다: 가능한 상태를 모두 만들어 본다."""
    LUCK = ("운과 구별되지", "told apart from luck")
    PASS = ("앞으로의 자료로 다시 확인", "check it on new data")

    def res(self, ci, rejected, passed, best=0.1, tested=3, tries=3, bench=None, by=(1, 1, 1)):
        names = ["r%d" % i for i in range(passed)]
        out = {"tested": tested, "tries": tries, "tried": None, "bench": bench, "passed": passed, "passed_rules": names,
               "table": [{"avg_R_net": best}], "detectable_year": 3.0,
               "rw": {"rejected": rejected, "by_block": [{"passed": names if b else []} for b in by]}}
        out["one" if tested == 1 else "oos"] = {"ci": ci}
        return out

    def test_every_state(self):
        up, mid, down = (0.1, 0.3), (-0.1, 0.3), (-0.3, -0.1)
        for tested, ci, bench in itertools.product((1, 3), (up, mid, down), (None, "X")):
            for rejected, passed in ((0, 0), (1, 0), (1, 1)):
                best = -0.1 if tested == 1 and ci == down else 0.1
                res = self.res(ci, rejected, passed, best, tested, tries=9 if rejected > passed else tested, bench=bench)
                for i, en in enumerate((False, True)):
                    v = C.verdict(res, en)
                    self.assertFalse(self.LUCK[i] in v and self.PASS[i] in v, v)
                    if self.PASS[i] in v:                                       # 통과했다는 말은 통과한 규칙이 있을 때만
                        self.assertEqual(passed, 1, v)
                    if passed and (tested > 1 or ci == up):
                        self.assertIn(self.PASS[i], v)
                    if rejected and not passed and best > 0:                    # 시험한 수 때문에 떨어졌으면 그렇게 말한다
                        self.assertIn(("9개를 시험한 것을 감안하면", "after 9 tries")[i], v)
                    if en:
                        self.assertTrue(v.isascii())
        for en, words in ((False, ("벌었지만", "모두 전 기간 평균은 0 이하")), (True, ("kept earning, but", "none of the 3 rules"))):
            for w in words:                                                     # 전 기간은 잃었는데 고른 뒤에는 번 경우: 둘 다 말한다
                self.assertIn(w, C.verdict(self.res(up, 0, 0, best=-0.1), en))
        none = dict(self.res(mid, 0, 0), detectable_year=None)
        self.assertIn("문턱을 낼 수 없었습니다", C.verdict(none))
        self.assertIn("이 길이와 시험한 수로는", C.verdict(self.res(mid, 0, 0, tries=50)))
        self.assertIn("답이 갈립니다", C.verdict(self.res(mid, 1, 1, tested=1, tries=1)))
        self.assertIn("답이 갈립니다", C.verdict(self.res(up, 0, 0, tested=1, tries=1)))
        self.assertIn("(--tried)", C.verdict(self.res(up, 1, 1, tested=1, tries=1)))
        self.assertNotIn("(--tried)", C.verdict(self.res(up, 1, 1, tested=1, tries=5)))
        self.assertIn("1·1·0개", C.verdict(self.res(up, 1, 1, by=(1, 1, 0))))
        self.assertIn("잃었습니다", C.verdict(self.res(down, 0, 0)))


class Command(Files):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = C.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_json_and_write_agree(self):
        path, to = self.put(self.table()), os.path.join(self.tmp.name, "out.json")
        code, out, _ = self.run_main(path, "--json", "--write", to)
        self.assertEqual(code, 0)
        with open(to, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), json.loads(out))
        self.assertEqual(json.loads(out)["kind"], "returns")

    def test_errors_and_verdict_follow_the_language(self):
        path = self.put(self.table())
        verdicts = [json.loads(self.run_main(path, "--json", *x)[1])["verdict"] for x in ((), ("--en",))]
        self.assertEqual([v.isascii() for v in verdicts], [False, True])
        t = self.table()
        for data, extra in ((b"", ()), (t + "x,1,2\n", ()), (t + "2026-12-01,q,2\n", ()), (t, ("--bench", "z")), (t, ("--tried", "1")),
                            (self.table(rows=noise(9, 2)), ()), (self.table(rows=[[0.0, 0.0]] * 40), ()),
                            (self.table(rows=[[1.0 + i, 2.0 + i] for i in range(40)]), ()), (t, ("--equity",))):
            code, out, err = self.run_main(self.put(data), "--en", *extra)
            self.assertEqual((code, out), (1, ""))
            self.assertTrue(err.isascii(), err)

    def test_a_result_that_cannot_be_written_stops_first(self):
        code, out, err = self.run_main(self.put(self.table()), "--write", self.tmp.name)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--write", err)
        path = self.put(self.table())
        code, out, err = self.run_main(path, "--write", path)                    # 넣은 CSV 를 덮어쓰지 않는다
        self.assertEqual((code, out), (1, ""))
        with open(path, encoding="utf-8") as fh:
            self.assertTrue(fh.read().startswith("date,"))
        real = C.krx.write_json

        def refuse(*a):
            raise OSError("disk full")
        C.krx.write_json = refuse
        try:
            code, out, err = self.run_main(path, "--write", os.path.join(self.tmp.name, "r.json"))
        finally:
            C.krx.write_json = real
        self.assertEqual((code, out), (1, ""))
        self.assertIn("disk full", err)
        for unit in ("R%", "%d", "%"):                                          # 단위 이름의 % 는 그냥 글자다
            code, out, _ = self.run_main(self.put(self.table()), "--unit", unit)
            self.assertEqual(code, 0)
            self.assertIn("%" if unit == "%" else " " + unit, out)

    def test_errors_go_to_stderr(self):
        for argv, why in ((("none.csv",), "읽지 못했습니다"), ((self.put(self.table()), "--per-year", "9999"), "--per-year"),
                          ((self.put(self.table()), "--equity", "--unit", "pct"), "--equity")):
            code, out, err = self.run_main(*argv)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("csvcheck.py: ", err)
            self.assertIn(why, err)


if __name__ == "__main__":
    unittest.main()
