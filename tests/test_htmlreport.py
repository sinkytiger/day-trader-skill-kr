"""그림 화면 (krcommon/htmlreport.py): 숫자와 판정은 각 스킬의 파일 그대로, 글은 이스케이프, 외부 자원 없음."""

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from _load import ROOT, load
from krcommon import demo, htmlreport, krx

journal = load("trader-kr-journal", "journal")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def fan_data(page, fan_id="fan1"):
    m = re.search(r"<script type='application/json' id='%s'>(.*?)</script>" % fan_id, page, re.S)
    return json.loads(m.group(1)) if m else None


class FromDemo(unittest.TestCase):
    """데모를 한 번 돌린 폴더의 파일로."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.dir = os.path.join(cls.tmp, "demo")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = demo.main(["--dir", cls.dir, "--replays", "300"])
        cls.text = out.getvalue()
        assert code == 0, cls.text
        with open(os.path.join(cls.dir, "trader-kr", "report.html"), encoding="utf-8") as fh:
            cls.page = fh.read()

    def k(self, name):
        return os.path.join(self.dir, "trader-kr", name)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_demo_writes_the_page_and_says_where(self):
        self.assertIn("그림으로 보기: %s" % os.path.abspath(self.k("report.html")), self.text)
        self.assertIn(htmlreport.NOTE_SYNTH, self.page)
        self.assertNotIn(htmlreport.NOTE_TOSS, self.page)
        self.assertIn("SYN001 합성종목: 위험 점검 PASS, 119주", self.page)

    def test_verdicts_are_copied_not_rewritten(self):
        tm, lab = read(self.k("timemachine.json")), read(self.k("lab.json"))
        risk = read(self.k("state/risk.json"))["results"][0]
        self.assertIn(htmlreport.esc(tm["verdict"]), self.page)
        self.assertIn(htmlreport.esc(lab["verdict"]), self.page)
        for line in risk["info"]:
            self.assertIn(htmlreport.esc(line), self.page)

    def test_numbers_come_from_the_files(self):
        sizing = read(self.k("orders.json"))["sizing"]
        binds = [r for r in sizing["limits"] if r["binds"]]
        self.assertEqual(len(binds), 1)
        self.assertEqual(binds[0]["shares"], sizing["qty"])
        self.assertEqual(sizing["qty"], min(r["shares"] for r in sizing["limits"]))
        for r in sizing["limits"]:
            self.assertIn("%s주" % format(r["shares"], ","), self.page)
        self.assertIn(htmlreport.esc("수량 %d주: 한도 %d개 중 '%s' 이 정했습니다"
                                     % (sizing["qty"], len(sizing["limits"]), sizing["bound_by"])), self.page)
        with open(self.k("journal.jsonl"), encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
        s, _ = journal.summarize(rows, krx.read_config(self.k("config.json")))
        self.assertIn(htmlreport.signed_won(s["pnl_net"]), self.page)
        lab = read(self.k("lab.json"))
        idle = sum(1 for r in lab["table"] if not r["trades"])
        self.assertIn("나머지 %d개 규칙은" % idle, self.page)
        self.assertIn("%+.3fR" % lab["oos"]["avg_R_net"], self.page)

    def test_fan_chart_carries_the_replay_bands(self):
        tm = read(self.k("timemachine.json"))
        d = fan_data(self.page)
        self.assertEqual(d["bands"], tm["mc"]["bands"])
        self.assertEqual(d["times"], tm["mc"]["band_times"])
        self.assertIn("가격 띠를 표로 보기", self.page)       # 그림의 숫자는 표로도 볼 수 있다

    def test_nothing_is_fetched(self):
        with open(os.path.join(self.dir, "trader-kr", "today", "report.html"), encoding="utf-8") as fh:
            today_page = fh.read()
        for page in (self.page, today_page):
            self.assertNotRegex(page, r"https?://")
            self.assertNotIn("@import", page)
            self.assertNotRegex(page, r"<(img|link|iframe)\b")
            self.assertNotRegex(page, r"<script[^>]+src=")

    def test_today_writes_its_own_page(self):
        path = os.path.join(self.dir, "trader-kr", "today", "report.html")
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("후보 1개: 통과 1, 막힘·주문 없음 0", page)
        self.assertIn("1. SYN001 합성종목: 위험 점검 PASS, 119주", page)
        self.assertIn("today.py 가 보인 글 그대로", page)
        self.assertIn(htmlreport.NOTE_SYNTH, page)
        self.assertIsNotNone(fan_data(page))
        self.assertIn("그림으로 보기: trader-kr/today/report.html", self.text)

    def test_cli_rebuilds_the_today_page(self):
        old = os.getcwd()
        os.chdir(self.dir)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = htmlreport.main(["today", "--out", "trader-kr/again.html"])
            self.assertEqual(code, 0, out.getvalue())
            with open("trader-kr/again.html", encoding="utf-8") as fh:
                self.assertIn("1. SYN001 합성종목", fh.read())
        finally:
            os.chdir(old)

    def test_site_pages_link_to_each_other_and_say_synthetic(self):
        out = os.path.join(self.tmp, "_site")
        paths = htmlreport.site(self.dir, out, "https://github.com/OWNER/REPO")
        self.assertEqual(sorted(os.path.basename(p) for p in paths), ["index.html", "today.html"])
        with open(os.path.join(out, "index.html"), encoding="utf-8") as fh:
            index = fh.read()
        with open(os.path.join(out, "today.html"), encoding="utf-8") as fh:
            today = fh.read()
        self.assertIn("<span class='here'>데모 8단계 결과</span><a href='today.html'>", index)
        self.assertIn("<a href='index.html'>데모 8단계 결과</a><span class='here'>", today)
        for page in (index, today):
            self.assertIn(htmlreport.esc(htmlreport.SITE_INTRO), page)
            self.assertIn(htmlreport.NOTE_SYNTH, page)
            self.assertNotIn(htmlreport.NOTE_TOSS, page)
            self.assertIn("<a href='https://github.com/OWNER/REPO'>저장소</a>", page)
            # 바깥 주소는 저장소 링크 하나뿐이고, 불러오는 것은 없다
            self.assertEqual(re.findall(r"https?://[^'\"<\s]+", page), ["https://github.com/OWNER/REPO"])
            self.assertNotRegex(page, r"<(img|link|iframe)\b|<script[^>]+src=")
        self.assertIn("SYN001 합성종목: 위험 점검 PASS, 119주", index)
        self.assertIn("1. SYN001 합성종목: 위험 점검 PASS, 119주", today)
        self.assertEqual(fan_data(today)["bands"], read(self.k("today/SYN001/timemachine.json"))["mc"]["bands"])

    def test_site_refuses_anything_but_the_synthetic_demo(self):
        """공개용 쪽은 합성 자료로만: 데모 표시가 없거나, 재생 파일 하나라도 토스 자료면 멈춘다."""
        copy = os.path.join(self.tmp, "copy")
        shutil.copytree(self.dir, copy)
        out = os.path.join(self.tmp, "out")
        tm = os.path.join(copy, "trader-kr", "today", "SYN001", "timemachine.json")
        doc = read(tm)
        doc["source"] = "toss"
        krx.write_json(tm, doc)
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.site(copy, out)
        doc["source"] = "offline"
        krx.write_json(tm, doc)
        summary = read(os.path.join(copy, "trader-kr", "today.json"))
        summary["source"] = "toss"
        krx.write_json(os.path.join(copy, "trader-kr", "today.json"), summary)
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.site(copy, out)
        summary["source"] = "offline"
        krx.write_json(os.path.join(copy, "trader-kr", "today.json"), summary)
        os.remove(os.path.join(copy, demo.MARK))
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.site(copy, out)
        self.assertFalse(os.path.exists(out))
        self.assertEqual(htmlreport.DEMO_MARK, demo.MARK)

    def test_pages_workflow_builds_only_the_demo(self):
        with open(os.path.join(ROOT, ".github", "workflows", "pages.yml"), encoding="utf-8") as fh:
            wf = fh.read()
        self.assertNotIn("secrets.", wf)
        self.assertIn("krcommon/demo.py --dir site-demo", wf)
        self.assertIn("htmlreport.py site --demo site-demo --out _site", wf)
        self.assertIn("path: _site", wf)
        self.assertNotRegex(wf, r"trader-kr/")       # 내 매매 폴더는 읽지 않는다
        for name in ("README.md", "README.en.md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                self.assertIn("https://sinkytiger.github.io/day-trader-skill-kr/", fh.read(), name)


class Pieces(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name, doc):
        p = os.path.join(self.tmp, name)
        krx.write_json(p, doc)
        return p

    def test_text_from_files_is_escaped(self):
        evil = "<img src=x onerror=alert(1)>"
        plan = self.path("plan.json", {"symbol": "SYN001", "name": evil, "entry": 100, "stop": 90, "target": 120})
        tm = self.path("tm.json", {"verdict": evil, "plan": {"entry": 100, "stop": 90, "target": 120},
                                   "mc": {"replays": 100, "p_target": 0.3, "p_stop": 0.5, "p_neither": 0.2,
                                          "r_at_target": 2, "band_times": ["</script><script>alert(1)</script>", "10:20"],
                                          "bands": [[100] * 5, [95, 98, 100, 102, 105]]}})
        page = htmlreport.files_page(plan=plan, timemachine=tm)
        self.assertNotIn(evil, page)
        self.assertNotIn("</script><script>alert", page)
        self.assertEqual(fan_data(page)["times"][0], "</script><script>alert(1)</script>")

    def test_a_missing_file_is_left_out_and_named(self):
        lab = self.path("lab.json", {"rules": 1, "symbols": ["A"], "sessions": 30, "settings": {"train": 20, "test": 10},
                                     "folds": [], "table": [{"rule": "r", "trades": 5, "avg_R": 0.1, "avg_R_net": -0.2,
                                                             "win_rate": 0.4, "p_holm": 1.0}],
                                     "oos": {"trades": 0}, "verdict": "시험 기간 거래가 없습니다."})
        page = htmlreport.files_page(plan=os.path.join(self.tmp, "nope.json"), lab=lab)
        self.assertIn("못 읽어서 뺀 것: 계획", page)
        self.assertIn("시험 기간 거래가 없습니다.", page)
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.files_page(plan=os.path.join(self.tmp, "nope.json"))

    def test_today_page_before_the_open_and_with_toss_data(self):
        summary = {"now": "2026-10-28 08:30:00", "phase": "pre", "candidates": [], "source": "toss"}
        page = htmlreport.today_page(summary, ["오늘 장: 장 시작 전입니다.", "줄 둘"])
        self.assertIn("<h1>오늘 장: 장 시작 전입니다.</h1>", page)
        self.assertIn(htmlreport.NOTE_TOSS, page)
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.today_page(None)

    def test_axis_ticks_are_round(self):
        self.assertEqual(htmlreport.ticks(-0.97, 0.08), [-0.75, -0.5, -0.25, 0.0])
        self.assertEqual(htmlreport.ticks(29300, 31600), [29500, 30000, 30500, 31000, 31500])

    def test_break_even_line_does_not_cross_a_label(self):
        bar = htmlreport.touch_svg({"p_target": 0.229, "p_stop": 0.612, "r_at_target": 2})
        self.assertIn("본전 33%", bar)
        self.assertIn("목표 먼저 27%", bar)


if __name__ == "__main__":
    unittest.main()
