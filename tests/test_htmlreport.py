"""그림 화면 (krcommon/htmlreport.py): 숫자와 판정은 각 스킬의 파일 그대로, 글은 이스케이프, 외부 자원 없음."""

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from xml.etree import ElementTree

from _load import ROOT, load
from krcommon import demo, glance, htmlreport, krx

journal = load("trader-kr-journal", "journal")
labmod = load("trader-kr-lab", "lab")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def korean_left(page, allowed):
    """allowed (파일에서 그대로 옮긴 한국어 글) 를 지우고도 남는 한글 조각들."""
    body = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    for a in sorted(allowed, key=len, reverse=True):
        body = body.replace(htmlreport.esc(a), "")
    return re.findall(r"[^<>'\"]*[가-힣][^<>'\"]*", body)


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
            code = demo.main(["--dir", cls.dir, "--replays", "300", "--planted", "24"])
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
        if idle:
            self.assertIn("나머지 %d개 규칙은" % idle, self.page)
        else:
            self.assertNotIn("나머지 0개", self.page)
        self.assertIn("%+.3fR" % lab["oos"]["avg_R_net"], self.page)

    def test_lab_charts_come_from_lab_json(self):
        lab = read(self.k("lab.json"))
        done = [f for f in lab["folds"] if f.get("rule") and f.get("test_avg_R_net") is not None]
        down = sum(1 for f in done if f["test_avg_R_net"] < f["train_avg_R_net"])
        self.assertIn("워크포워드 %d번: 확인할 때 성적이 고를 때보다 낮았던 것 %d번" % (len(done), down), self.page)
        for f in done:
            self.assertIn("%+.3f, %d건" % (f["test_avg_R_net"], f["test_trades"]), self.page)
        groups = htmlreport.knob_groups(lab["table"])
        self.assertEqual(len(groups), 5)                 # 시가 범위, 손절, 목표, 거래량 조건, 비용 필터
        for _, rows in groups:
            self.assertEqual(sum(len(vs) for _, vs, _ in rows), sum(1 for r in lab["table"] if r["trades"]))
            for _, vs, _ in rows:
                self.assertIn("평균 %+.2f" % (sum(vs) / len(vs)), self.page)
        top = max(r["avg_R_net"] for r in lab["table"] if r["trades"])
        self.assertEqual(top < 0, "0 위로 올라가지 않았습니다" in self.page)

    def test_history_chart_comes_from_the_time_machine(self):
        h = read(self.k("timemachine.json"))["history"]
        self.assertGreaterEqual(len(h["trades"]), htmlreport.MIN_TREND)
        title = "같은 규칙을 지난 %s 거래일에: %d건, 비용 뺀 평균 %+.3fR" % (h["sessions"], len(h["trades"]), h["avg_R_net"])
        self.assertIn(htmlreport.esc(title), self.page)
        outcome = {"target": "목표", "stop": "손절", "close": "시간 청산"}
        for x in h["trades"]:                       # 막대 하나가 거래 하나, 숫자 상자에 파일의 R 그대로
            self.assertIn(htmlreport.esc("%s %s %s: %+.2fR" % (x["date"], x["time"], outcome[x["outcome"]], x["R_net"])),
                          self.page)
        lo, hi = h["target_share_ci"]
        be = h["break_even_share"]
        self.assertIn("본전 %s (비용 전)" % htmlreport.pct(be), self.page)
        if lo <= be <= hi:
            self.assertIn("본전과 구별되지 않습니다", self.page)

    def forward_dir(self):
        """데모의 합성 1분봉으로 규칙 둘을 잠그고 update: 하나는 판정 건수까지, 하나는 아직 (판정 200건)."""
        d = os.path.join(self.tmp, "forward")
        if os.path.isdir(d):
            return d
        cost = labmod.cost_of(krx.read_config(self.k("config.json")), 1)
        for nm, rule, syms, when, judge in (("low15", "ORB15 저가손절 1.5R", ["SYN001", "SYN002", "SYN003"],
                                             "2026-09-01 16:00", 30),
                                            ("syn", "ORB15 저가손절 1R 거래량1.5x", ["SYN001", "SYN002"],
                                             "2026-09-15 16:00", 200)):
            doc, _ = labmod.forward_lock(rule, syms, cost, krx.parse_now(when), nm, d, judge)
            labmod.forward_update(doc, krx.parse_now("2026-10-29 08:00"), d, offline=os.path.join(self.dir, "bars"))
        return d

    def test_lab_page_draws_the_forward_tests(self):
        d = self.forward_dir()
        page = htmlreport.lab_page(self.k("lab.json"), d)
        low, syn = read(os.path.join(d, "low15.json")), read(os.path.join(d, "syn.json"))
        self.assertGreaterEqual(low["stats"]["trades"], 30)
        self.assertIn(low["verdict"], ("PASS", "FAIL"))
        self.assertEqual(syn["verdict"], "WAIT")
        for nm, res in (("low15", low), ("syn", syn)):
            self.assertIn(htmlreport.esc(htmlreport.forward_title(nm, res)), page)
            self.assertIn(htmlreport.esc(res["verdict_text"]), page)        # 판정 문장은 파일 그대로
        self.assertIn("판정까지 %d건 남음" % (200 - syn["stats"]["trades"]), page)
        self.assertIn("판정에 쓴 처음 30건", page)
        # 점 하나가 거래 하나 (누적 R 그림)
        self.assertEqual(page.count("r='2.5' fill='%s'" % htmlreport.ACC), low["stats"]["trades"] + syn["stats"]["trades"])
        lab = read(self.k("lab.json"))
        self.assertIn("<h2>%s</h2>" % htmlreport.esc("실험실: 고른 규칙의 시험 기간 평균 %+.3fR (비용 뺀)" % lab["oos"]["avg_R_net"]),
                      page)
        self.assertIn("<h1>잠근 규칙 2개: 넘음 %d, 넘지 못함 %d, 아직 1</h1>" % (
            low["verdict"] == "PASS", low["verdict"] == "FAIL"), page)
        self.assertIn(htmlreport.esc(htmlreport.NOTE_TOSS), page)       # 본인 쪽: 공유 말라는 문구
        self.assertNotIn(htmlreport.NOTE_SYNTH, page)
        en = htmlreport.english(htmlreport.lab_page, self.k("lab.json"), d)
        self.assertEqual(korean_left(en, [low["verdict_text"], syn["verdict_text"], lab["verdict"], lab["pbo_text"],
                                              lab["dsr_text"], lab["rw_text"], lab["spa_text"], lab["mcs_text"],
                                              lab["haircut_text"], lab["planted_text"]]), [])
        self.assertIn("ORB15 low-stop 1.5R", en)

    def test_lab_command_needs_a_lab_file_or_a_lock(self):
        out = os.path.join(self.tmp, "lab.html")
        none = os.path.join(self.tmp, "nothing")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(htmlreport.main(["lab", "--lab", os.path.join(none, "lab.json"), "--forward-dir", none,
                                              "--out", out]), 1)
            self.assertEqual(htmlreport.main(["lab", "--lab", os.path.join(none, "lab.json"), "--forward-dir",
                                              self.forward_dir(), "--out", out, "--en"]), 0)
        with open(out, encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("so the lab results are left out", page)
        self.assertIn("<html lang='en'>", page)

    def test_every_chart_color_has_a_dark_twin(self):
        pages = [self.page, htmlreport.lab_page(self.k("lab.json"), self.forward_dir())]
        used = set()
        for page in pages:
            used |= set(re.findall(r"(?:fill|stroke)='(#[0-9A-Fa-f]{3,6})'", page))
        self.assertIn(htmlreport.ACC, used)
        self.assertEqual(sorted(used - set(htmlreport.DARK)), [])       # 어두운 화면에서 빠지는 색이 없다
        for light, dark in htmlreport.DARK.items():
            self.assertIn("svg [fill='%s'] { fill: %s; }" % (light, dark), self.page)
        self.assertIn("prefers-color-scheme: dark", self.page)
        self.assertIn("data-tip", self.page)                            # 점·막대 숫자 상자 스크립트

    def test_example_journal_is_synthetic_and_kept_apart(self):
        rows = htmlreport.read_jsonl(self.k("journal-example.jsonl"))
        self.assertGreaterEqual(len(rows), htmlreport.MIN_TREND)
        self.assertTrue(all(r.get("example") and r["symbol"].startswith("SYN") for r in rows))
        self.assertEqual(len(htmlreport.read_jsonl(self.k("journal.jsonl"))), 1)      # 7단계 일지와 섞지 않는다
        cfg = krx.read_config(self.k("config.json"))
        s, _ = journal.summarize(rows, cfg)
        self.assertEqual((s["late"]["count"], s["stop_breaches"]["count"], s["flat_violations"], s["oversize"]),
                         (6, 2, 1, 0))                 # NOTE_EXAMPLE 이 말하는 대로
        self.assertIn(htmlreport.esc(htmlreport.NOTE_EXAMPLE), self.page)
        self.assertIn("예시 일지 (합성) %d건" % s["closed"], self.page)
        self.assertIn(htmlreport.esc("비용이 가져간 돈 %s" % krx.won(s["costs"])), self.page)
        self.assertIn("journal-example.jsonl", self.page)             # 자료 줄에 이름이 있다
        pairs = htmlreport.closed_in_order(rows, cfg)
        total = sum(e["R_net"] for _, e in pairs)
        self.assertIn("모든 거래 %+.1fR" % total, self.page)
        for name, said in (("README.md", "다시 적용한 거래 %d건으로 예시 일지" % len(rows)),
                           ("README.en.md", "from the %d trades the time machine got" % len(rows))):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                self.assertIn(said, " ".join(fh.read().split()), name)      # README 의 건수도 이 실행 그대로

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

    def copied_korean(self, tm_path, risk_path):
        """영어 쪽에도 한국어로 남는 글: 판정 문장과 위험 점검 줄 (파일 그대로), 한국어 쪽 링크."""
        allowed = ["한국어"]
        for tm, rk in ((read(tm_path), read(risk_path)),):
            allowed.append(" ".join([tm["verdict"]] + tm.get("verdict_notes", [])))
            res = rk["results"][0]
            allowed += res["info"] + res["warnings"] + res["reasons"]
        lab = read(self.k("lab.json"))
        allowed += [lab["verdict"], lab["pbo_text"], lab["dsr_text"], lab["rw_text"], lab["spa_text"],   # 실험실 판정과 풀이
                    lab["mcs_text"], lab["haircut_text"], lab["planted_text"]]                                                  # (파일 그대로)
        return allowed

    def test_time_machine_counts_same_bar_replays(self):
        mc = read(self.k("timemachine.json"))["mc"]
        self.assertEqual(mc["same_bar_stop"], 0)
        self.assertIn("한 5분봉에서 손절과 목표가 다 닿은 재생은 없었습니다 (있으면 손절로 셉니다).", htmlreport.demo_page(self.dir))
        self.assertIn("No replay had one 5-minute bar touch both stop and target",
                      htmlreport.english(htmlreport.demo_page, self.dir))
        self.assertEqual(htmlreport.same_bar_mc({"p_target": 0.2}), "")          # 예전 파일
        line = htmlreport.same_bar_mc({"p_target": 0.2, "same_bar_stop": 30, "p_same_bar": 0.015})
        self.assertIn("재생 1.5% 는 봉 안의 순서를 몰라 손절로 셌습니다. 모두 목표로 치면 목표 먼저 21.5%.", line)

    def test_phone_hint_is_in_the_page_language(self):
        ko, en = htmlreport.demo_page(self.dir), htmlreport.english(htmlreport.demo_page, self.dir)
        self.assertIn("옆으로 밀거나 휴대폰을 가로로 돌리면 전체가 보입니다", ko)
        self.assertIn("Swipe sideways, or turn the phone, to see all of it", en)
        self.assertIn("Scroll sideways to see the rest", en)
        self.assertNotIn("옆으로 밀", en)
        for page in (ko, en):
            self.assertNotRegex(page, r"__[A-Z0-9]+__")                # 바꾸지 않은 자리표시가 없다
            self.assertIn("@media (max-width: 647px)", page)

    def test_number_boxes_stay_inside_the_chart(self):
        """숫자 상자는 그림 상자 안에 뜬다. 그림 상자는 옆으로 밀리게 해 두어 위아래로 넘치면 잘린다.
        휴대폰에서 상자 폭이 오른쪽 남은 자리에 따라 줄면 글이 여러 줄로 길어져 넘쳤다 (2026-12-10, 375px 에서 점·막대를
        모두 눌러 보니 공개 쪽 여섯 장에서 1,704번 중 686번). 브라우저 확인은 시험 밖에서 하고, 여기서는 두 장치를 지킨다."""
        page = htmlreport.demo_page(self.dir)
        phone = page[page.index("@media (max-width: 647px)"):]
        self.assertRegex(phone[:phone.index("}\n}")], r"\.tip \{[^}]*width: max-content;[^}]*max-width: 260px;")
        self.assertIn("top = Math.max(0, Math.min(top, H - h));", page)   # 위아래를 그림 상자 높이 안으로
        self.assertIn("left = Math.max(v0, Math.min(left, v1 - tip.offsetWidth));", page)   # 옆은 보이는 부분 안으로

    def test_english_page_keeps_only_the_copied_korean(self):
        page = htmlreport.english(htmlreport.demo_page, self.dir)
        self.assertIn("<html lang='en'>", page)
        self.assertEqual(korean_left(page, self.copied_korean(self.k("timemachine.json"), self.k("state/risk.json"))), [])
        lab, tm = read(self.k("lab.json")), read(self.k("timemachine.json"))
        self.assertIn("averaged %+.3fR after costs" % lab["oos"]["avg_R_net"], page)
        self.assertIn("target first %s" % htmlreport.pct(tm["mc"]["p_target"], 1), page)
        self.assertIn(htmlreport.esc(htmlreport.NOTE_SYNTH_EN), page)
        self.assertIn("(copied from the file, in Korean)", page)
        self.assertIn("ORB15 mid-stop 1R cost-filter", page)      # lab.py 이름 'ORB15 중간손절 1R 비용필터' 의 영어
        self.assertIn("late entry (20 min)", page)                # journal.py 의 '늦은 진입 20분'
        self.assertEqual(htmlreport._LANG[0], "ko")               # 끝나면 한국어로 돌아온다

    def test_site_pages_link_to_each_other_and_say_synthetic(self):
        out = os.path.join(self.tmp, "_site")
        paths = htmlreport.site(self.dir, out, "https://github.com/OWNER/REPO")
        self.assertEqual(sorted(os.path.relpath(p, out).replace(os.sep, "/") for p in paths),
                         ["csv.html", "csvcheck-py.json", "en/csv.html", "en/index.html", "en/lab.html", "en/today.html",
                          "example-returns.csv", "index.html", "lab.html", "today.html"])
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
        self.assertIn("<a href='en/index.html'>English</a>", index)
        self.assertIn("<a href='en/today.html'>English</a>", today)
        en = {}
        for name in ("index", "today"):
            with open(os.path.join(out, "en", name + ".html"), encoding="utf-8") as fh:
                en[name] = fh.read()
        self.assertIn("<span class='here'>Demo: the 8 steps</span><a href='today.html'>", en["index"])
        self.assertIn("<a href='index.html'>Demo: the 8 steps</a><span class='here'>", en["today"])
        self.assertIn("<a href='../index.html'>한국어</a>", en["index"])
        self.assertIn("<a href='../today.html'>한국어</a>", en["today"])
        self.assertIn("SYN001 (synthetic): risk check PASS, 119 shares", en["index"])
        self.assertIn("1. SYN001 (synthetic): risk check PASS, 119 shares", en["today"])
        self.assertEqual(fan_data(en["today"]), fan_data(today))
        for name, files in (("index", (self.k("timemachine.json"), self.k("state/risk.json"))),
                            ("today", (self.k("today/SYN001/timemachine.json"), self.k("today/SYN001/risk.json")))):
            page = en[name]
            self.assertIn(htmlreport.esc(htmlreport.SITE_INTRO_EN), page)
            self.assertIn(htmlreport.esc(htmlreport.NOTE_SYNTH_EN), page)
            self.assertIn("<a href='https://github.com/OWNER/REPO'>Repository</a>", page)
            self.assertEqual(re.findall(r"https?://[^'\"<\s]+", page), ["https://github.com/OWNER/REPO"])
            self.assertEqual(korean_left(page, self.copied_korean(*files)), [], name)

    def test_site_with_an_address_has_a_sitemap_and_descriptions(self):
        out = os.path.join(self.tmp, "_site_base")
        base = "https://owner.github.io/repo/"
        htmlreport.site(self.dir, out, "https://github.com/OWNER/REPO", base.rstrip("/"))
        with open(os.path.join(out, "sitemap.xml"), encoding="utf-8") as fh:
            root = ElementTree.fromstring(fh.read().encode("utf-8"))
        locs = [e.text for e in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(len(locs), 8)
        self.assertEqual(len(set(locs)), 8)
        titles, descs = set(), set()
        for loc in locs:
            self.assertTrue(loc.startswith(base), loc)
            path = loc[len(base):]
            with open(os.path.join(out, *(path + "index.html" if path in ("", "en/") else path).split("/")), encoding="utf-8") as fh:
                page = fh.read()
            self.assertEqual(re.findall(r"<link rel='canonical' href='([^']+)'>", page), [loc])
            others = dict(re.findall(r"hreflang='([\w-]+)' href='([^']+)'", page))
            self.assertEqual(set(others), {"ko", "en", "x-default"})
            self.assertEqual(others["en" if path.startswith("en/") else "ko"], loc)
            self.assertLessEqual(set(others.values()), set(locs))
            self.assertIn("<meta property='og:image' content='%ssocial-preview.png'>" % base, page)
            self.assertEqual(page.split("<style>")[0].count("<title>"), 1)
            titles.add(re.search(r"<title>(.*?)</title>", page).group(1))
            descs.add(re.search(r"<meta name='description' content='(.*?)'>", page).group(1))
        self.assertEqual((len(titles), len(descs)), (8, 8))
        with open(os.path.join(out, "social-preview.png"), "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
        for bad in ("owner.github.io/repo", "javascript:alert(1)", "https://x/'><script>"):
            with self.assertRaises(htmlreport.ReportError, msg=bad):
                htmlreport.site(self.dir, os.path.join(self.tmp, "_bad"), None, bad)

    def test_site_lab_page_shows_the_locked_demo_rule(self):
        out = os.path.join(self.tmp, "_site_lab")
        htmlreport.site(self.dir, out, "https://github.com/OWNER/REPO")
        pages = {}
        for name in ("lab.html", "en/lab.html"):
            with open(os.path.join(out, name), encoding="utf-8") as fh:
                pages[name] = fh.read()
        ko, en = pages["lab.html"], pages["en/lab.html"]
        fw = read(self.k(os.path.join("forward", demo.FORWARD + ".json")))
        lab = read(self.k("lab.json"))
        self.assertIs(fw["synthetic"], True)
        self.assertEqual(fw["rule"], next(f["rule"] for f in lab["folds"] if f.get("rule")))   # 1회차가 고른 규칙
        self.assertEqual(fw["after"], next(f["train"][1] for f in lab["folds"] if f.get("rule")))
        self.assertIn("<a href='today.html'>오늘 장 한 번에 보기</a><span class='here'>실험실·미래 검증</span>", ko)
        self.assertIn("<a href='en/lab.html'>English</a>", ko)
        self.assertIn("<a href='../lab.html'>한국어</a>", en)
        self.assertIn(htmlreport.esc(fw["verdict_text"]), ko)
        self.assertIn(htmlreport.esc(lab["verdict"]), ko)
        for page, lang in ((ko, False), (en, True)):                 # 한눈에 보기: 줄마다 질문·답·숫자, 링크는 이 쪽의 그림으로
            for r in glance.rows(lab, lang):
                for k in ("q", "a", "n"):
                    self.assertIn(htmlreport.esc(r[k]), page)
            links = re.findall(r"href='#(lab-\w+)'", page)
            self.assertEqual(len(links), 9)
            for x in links:
                self.assertEqual(page.count("id='%s'" % x), 1, x)
        pb = lab["pbo"]                                              # 과최적화 확률: 글은 lab.json 그대로, 막대 10개
        self.assertIn("과최적화 확률 (PBO) %s" % htmlreport.pct(pb["pbo"]), ko)
        self.assertIn(htmlreport.esc(lab["pbo_text"]), ko)
        self.assertIn("Probability of backtest overfitting (PBO) %s" % htmlreport.pct(pb["pbo"]), en)
        self.assertEqual(htmlreport.pbo_svg(pb).count("<rect"), sum(1 for n in pb["rank_hist"] if n))
        self.assertEqual(htmlreport.pbo_block({}), "")                # pbo 가 없는 예전 lab.json
        ds = lab["dsr"]                                              # 여러 번 고른 것을 감안한 샤프: 글은 lab.json 그대로
        self.assertIn("여러 번 고른 것을 감안한 샤프 (DSR) %s" % htmlreport.pct(ds["dsr"], 1), ko)
        self.assertIn(htmlreport.esc(lab["dsr_text"]), ko)
        self.assertIn("Deflated Sharpe ratio (DSR) %s" % htmlreport.pct(ds["dsr"], 1), en)
        self.assertEqual(htmlreport.dsr_svg(ds).count("<circle"), len(ds["sharpes"]))   # 점 하나가 규칙 하나
        self.assertEqual(htmlreport.dsr_svg(ds).count("fill='%s'" % htmlreport.ACC), 1)   # 초록 점은 가장 높은 규칙 하나
        self.assertIn("SR0 %+.3f" % ds["sr0"], ko)
        self.assertIn(htmlreport.esc(ds["best_rule"]) + " (가장 높음)", ko)
        self.assertIn(" (highest)", en)
        self.assertEqual(htmlreport.dsr_block({}), "")                # dsr 가 없는 예전 lab.json
        self.assertIn("최소 기록 길이 (MinTRL", ko)                     # 데모는 샤프가 0 이하라 닿지 않는다는 줄
        self.assertIn("Minimum track record length (MinTRL", en)
        rw = lab["rw"]                                               # 여러 규칙 동시 검정: 글은 lab.json 그대로
        self.assertIn("여러 규칙 동시 검정 (Romano-Wolf): 규칙 %d개 중 평균이 0 보다 크다고 말할 수 있는 것 %d개" % (
            rw["tested"], rw["rejected"]), ko)
        self.assertIn(htmlreport.esc(lab["rw_text"]), ko)
        self.assertIn("Testing the rules together (Romano-Wolf): %d of %d rules can be said" % (rw["rejected"], rw["tested"]), en)
        self.assertEqual(htmlreport.rw_svg(rw).count("<circle"), rw["tested"])          # 점 하나가 규칙 하나
        self.assertEqual(htmlreport.rw_svg(rw).count("fill='%s'" % htmlreport.ACC), rw["rejected"])   # 초록 점은 통과한 규칙
        self.assertIn("첫 단계 문턱 %+.2f" % rw["d1"], ko)
        self.assertEqual(htmlreport.rw_block({}), "")                 # rw 가 없는 예전 lab.json
        passed = dict(rw, rejected=1, rows=[dict(rw["rows"][0], reject=True)] + rw["rows"][1:])
        self.assertEqual(htmlreport.rw_svg(passed).count("fill='%s'" % htmlreport.ACC), 1)
        sp = lab["spa"]                                              # 가장 좋은 규칙이 매매 안 함보다 나은가: 글은 lab.json 그대로
        self.assertIn("가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen SPA): 나은 규칙이 있다고 말할 수 없음", ko)
        self.assertIn("Does the best rule beat not trading? (Hansen SPA): no rule can be shown to", en)
        self.assertIn(htmlreport.esc(lab["spa_text"]), ko)
        svg = htmlreport.spa_svg(sp)
        self.assertEqual(svg.count("<circle"), sp["tested"])                                # 점 하나가 규칙 하나
        self.assertEqual(svg.count("fill='#fff'"), sp["poor"])                              # 빈 점은 뚜렷이 0 아래
        self.assertIn("뚜렷이 0 아래 경계 %+.2f" % -sp["cut"], ko)
        self.assertEqual(sp["stat"], 0)                                                     # 데모는 0 보다 큰 규칙이 없다
        self.assertNotIn("stroke='%s' stroke-width='2'" % htmlreport.ACC, svg)              # 그래서 초록 문턱 선이 없다
        self.assertIn("p 1 은 실험실이 그 경우에 적는 값입니다", ko)
        better = dict(sp, stat=2.1, above_zero=True, reject=True, crit=dict(sp["crit"], consistent=1.7),
                      rows=[dict(sp["rows"][0], t=2.1, poor=False)] + sp["rows"][1:])
        self.assertIn("5% 문턱 +1.70", htmlreport.spa_svg(better))
        self.assertIn("나은 규칙이 있다고 말할 수 있음", htmlreport.spa_block({"spa": better}))
        self.assertEqual(htmlreport.spa_block({}), "")                # spa 가 없는 예전 lab.json
        self.assertIn("덩어리째 1,000번 다시 뽑아 (정상 부트스트랩, 덩어리 평균 길이 4일)", ko)    # 6번도 덩어리째
        self.assertIn("t = 거래일별 평균 / 표준오차 (자기상관 포함) →", htmlreport.rw_svg(rw))
        mc = lab["mcs"]                                              # 가장 좋은 것과 구별되지 않는 묶음: 글은 lab.json 그대로
        self.assertIn("가장 좋은 것과 구별되지 않는 묶음 (MCS): 매매 안 함 %s, 규칙 %d개 남음" % (
            "묶음 안" if mc["no_trade_in"] else "묶음 밖", mc["rules_in"]), ko)
        self.assertIn("Which candidates cannot be told apart from the best? (MCS): not trading", en)
        self.assertIn(htmlreport.esc(lab["mcs_text"]), ko)
        svg = htmlreport.mcs_svg(mc)
        self.assertEqual(svg.count("<circle"), mc["tested"] + 1)                            # 점 하나가 후보 하나
        self.assertEqual(len(re.findall("<circle[^>]*fill='#fff'", svg)), mc["tested"] + 1 - mc["size"])   # 빈 점은 묶음 밖
        self.assertEqual(len(re.findall("<circle[^>]*fill='%s'" % htmlreport.INK, svg)), 1)            # 검은 점은 매매 안 함
        self.assertIn("MCS p 가 0.10 이상이면 묶음 안입니다", ko)
        self.assertEqual(htmlreport.mcs_block({}), "")                # mcs 가 없는 예전 lab.json
        # 덩어리 길이를 바꿔 본 작은 표: 6~8번에 하나씩, 숫자는 lab.json 의 by_block 그대로
        self.assertEqual(ko.count("덩어리 길이를 바꿔 보면 (표준오차도 그 길이로 다시 냄, 시드는 같음)"), 3)
        self.assertEqual(en.count("With other block lengths (standard errors recomputed for each length, same seed)"), 3)
        self.assertEqual(ko.count("<th>4일 (위 계산)</th>"), 3)
        self.assertEqual(en.count("<th>4 sessions (above)</th>"), 3)
        cells = "".join("<td>%+.2f</td>" % r["d1"] for r in rw["by_block"])
        self.assertIn("<td>첫 단계 문턱 t</td>" + cells, ko)
        self.assertIn("<td>통과한 규칙</td>" + "".join("<td>%d</td>" % r["rejected"] for r in rw["by_block"]), ko)
        self.assertIn("<td>p 값</td>" + "".join("<td>%.3f</td>" % r["p"] for r in sp["by_block"]), ko)
        self.assertNotIn("<td>5% 문턱 t</td>", ko)                     # 데모는 통계량이 0 이라 문턱 줄이 없다
        self.assertIn("<td>묶음에 남은 것</td>" + "".join("<td>%d</td>" % r["size"] for r in mc["by_block"]), ko)
        self.assertIn("<td>Not trading</td>" + "<td>in the set</td>" * 3, en)
        self.assertIn("덩어리 평균 길이를 2·4·8일로 바꿔 보면", lab["rw_text"])
        old = dict(rw)
        del old["by_block"]
        self.assertNotIn("덩어리 길이를 바꿔 보면", htmlreport.rw_block({"rw": old}))     # by_block 이 없는 예전 lab.json
        said = "덩어리 평균 길이 4일. 표준오차도 뽑을 때마다 다시 냄)"
        self.assertIn(said, htmlreport.rw_block({"rw": old}))
        old["method"] = "Romano-Wolf StepM (studentized, 2005) + adjusted p (2016), stationary bootstrap"      # v0.22.0, v0.23.0
        self.assertIn("덩어리 평균 길이 4일) 같은 날", htmlreport.rw_block({"rw": old}))
        self.assertIn("<td>5% 문턱 t</td>", htmlreport.spa_block({"spa": dict(
            sp, by_block=[dict(r, above_zero=True, crit=1.7) for r in sp["by_block"]])}))
        hc = lab["haircut"]                                          # 깎은 샤프: 글은 lab.json 그대로
        self.assertEqual(hc["positive"], 0)                                                 # 데모는 샤프가 다 0 이하
        self.assertIn("여러 번 시험한 만큼 깎은 샤프 (Harvey·Liu): 샤프가 0 보다 큰 규칙이 없어 깎을 것 없음", ko)
        self.assertIn("Sharpe ratio after the multiple-testing haircut (Harvey and Liu): no rule", en)
        self.assertIn(htmlreport.esc(lab["haircut_text"]), ko)
        svg = htmlreport.haircut_svg(hc)
        self.assertEqual(svg.count("<circle"), hc["tested"])                                # 깎은 점이 없다
        self.assertEqual(re.findall("<circle[^>]*fill='%s'" % htmlreport.ACC, svg), [])
        cut = dict(hc, positive=1, rows=[dict(hc["rows"][0], sharpe=0.1, sharpe_year=1.58, hsr_year_bhy=0.4, cut_bhy=0.75,
                                              hsr_year_bonferroni=0.3, hsr_year_holm=0.3, cut_avg=0.78)] + hc["rows"][1:])
        svg = htmlreport.haircut_svg(cut)
        self.assertEqual(svg.count("<circle"), hc["tested"] + 1)                            # 깎은 샤프 (초록 점) 하나
        self.assertEqual(len(re.findall("<circle[^>]*fill='%s'" % htmlreport.ACC, svg)), 1)
        self.assertIn("가장 높은 샤프 +1.58 → BHY +0.40", svg)
        self.assertIn("가장 높은 샤프 +1.58 → +0.40 (BHY, 75% 깎임)", htmlreport.haircut_block({"haircut": cut}))
        pl = lab["planted"]                                          # 심은 우위: 글은 lab.json 그대로, 점은 자료 길이 x 우위 x 칸 둘
        self.assertEqual([x["sessions"] for x in pl["lengths"]], [62, 250])
        self.assertIn(htmlreport.esc(lab["planted_text"]), ko)
        self.assertIn("Can the lab find an edge that is there? +0.2R a trade, found by the Romano-Wolf test: 62 sessions", en)
        svg = htmlreport.planted_svg(pl)
        self.assertEqual(svg.count("<circle"), 2 * 5 * 2)
        self.assertEqual(len(re.findall("<circle[^>]*fill='#fff'", svg)), 4)                # 빈 점은 심지 않은 것
        self.assertEqual(svg.count("<polyline"), 4)
        for x in pl["lengths"]:
            for key in ("rw", "wf"):
                cells = "".join("<td>%.0f%%</td>" % (100.0 * r[key] / pl["reps"]) for r in x["rows"])
                self.assertIn("<td>%d 거래일, %s</td>%s" % (x["sessions"], {"rw": "동시 검정", "wf": "워크포워드"}[key], cells), ko)
                r = x["rows"][2]
                self.assertIn("%d 거래일, 거래당 +0.2R: %.0f%% 잡아냄 (24번 중 %d번)" % (
                    x["sessions"], 100.0 * r[key] / 24, r[key]), svg)
        self.assertEqual(htmlreport.planted_block({}), "")            # --planted 없이 낸 lab.json
        one = dict(pl, lengths=[dict(pl["lengths"][0], rows=[dict(r, wf=None) for r in pl["lengths"][0]["rows"]])])
        self.assertEqual(htmlreport.planted_svg(one).count("<circle"), 5)                    # 시험 창이 없으면 그 칸은 비운다
        self.assertEqual(htmlreport.haircut_block({}), "")            # haircut 이 없는 예전 lab.json
        self.assertIn(htmlreport.NOTE_SYNTH, ko)
        self.assertNotIn(htmlreport.NOTE_TOSS, ko)
        self.assertIn("forward/%s.json" % demo.FORWARD, ko)       # 출처 줄은 데모 폴더 기준
        self.assertNotIn(self.dir.replace(os.sep, "/"), ko)
        for page in (ko, en):
            self.assertEqual(re.findall(r"https?://[^'\"<\s]+", page), ["https://github.com/OWNER/REPO"])
            self.assertNotRegex(page, r"<(img|link|iframe)\b|<script[^>]+src=")
        self.assertIn(htmlreport.esc(htmlreport.SITE_INTRO_EN), en)
        self.assertIn("ORB15 mid-stop 1R cost-filter", en)

    def test_site_refuses_anything_but_the_synthetic_demo(self):
        """공개용 쪽은 합성 자료로만: 데모 표시가 없거나, 요약·재생 파일 하나라도 합성 표시가 없으면 멈춘다.
        저장해 둔 토스 분봉으로 돌린 결과 ("offline" 인데 합성 표시 없음) 도 막는다."""
        copy = os.path.join(self.tmp, "copy")
        shutil.copytree(self.dir, copy)
        out = os.path.join(self.tmp, "out")
        unmarked = ({"source": "toss", "synthetic": False}, {"source": "offline", "synthetic": False},
                    {"source": "offline"})
        tm = os.path.join(copy, "trader-kr", "today", "SYN001", "timemachine.json")
        doc = read(tm)
        self.assertIs(doc["synthetic"], True)
        for bad in unmarked:
            krx.write_json(tm, dict({k: v for k, v in doc.items() if k != "synthetic"}, **bad))
            with self.assertRaises(htmlreport.ReportError, msg=bad):
                htmlreport.site(copy, out)
        krx.write_json(tm, doc)
        summary_path = os.path.join(copy, "trader-kr", "today.json")
        summary = read(summary_path)
        self.assertIs(summary["synthetic"], True)
        for bad in unmarked:
            krx.write_json(summary_path, dict({k: v for k, v in summary.items() if k != "synthetic"}, **bad))
            with self.assertRaises(htmlreport.ReportError, msg=bad):
                htmlreport.site(copy, out)
        krx.write_json(summary_path, summary)
        fw_path = os.path.join(copy, "trader-kr", "forward", demo.FORWARD + ".json")
        fw = read(fw_path)
        self.assertIs(fw["synthetic"], True)
        for bad in ({"synthetic": False}, {}):
            krx.write_json(fw_path, dict({k: v for k, v in fw.items() if k != "synthetic"}, **bad))
            with self.assertRaises(htmlreport.ReportError, msg=bad):
                htmlreport.site(copy, out)
        os.remove(fw_path)                     # 잠금만 있고 결과가 없는 것도 막는다
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.site(copy, out)
        krx.write_json(fw_path, fw)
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
        self.assertLess(wf.index("id: pages"), wf.index("steps.pages.outputs.base_url"))     # 공개 주소는 앞 단계가 알려 준다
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

    def test_today_page_says_synthetic_only_when_the_files_say_so(self):
        """저장된 파일 ("offline") 이라고 합성은 아니다: 합성 표시가 없으면 공유하지 말라고 적는다."""
        base = {"now": "2026-10-28 08:30:00", "phase": "pre", "candidates": []}
        saved = htmlreport.today_page(dict(base, source="offline"), ["오늘 장"])
        self.assertIn(htmlreport.NOTE_SAVED, saved)
        self.assertIn("| 저장된 파일", saved)
        self.assertNotIn(htmlreport.NOTE_SYNTH, saved)
        self.assertNotIn("| 합성 자료", saved)
        synthetic = htmlreport.today_page(dict(base, source="offline", synthetic=True), ["오늘 장"])
        self.assertIn(htmlreport.NOTE_SYNTH, synthetic)
        self.assertIn("| 합성 자료", synthetic)
        self.assertNotIn(htmlreport.NOTE_SAVED, synthetic)

    def test_today_page_before_the_open_and_with_toss_data(self):
        summary = {"now": "2026-10-28 08:30:00", "phase": "pre", "candidates": [], "source": "toss"}
        page = htmlreport.today_page(summary, ["오늘 장: 장 시작 전입니다.", "줄 둘"])
        self.assertIn("<h1>오늘 장: 장 시작 전입니다.</h1>", page)
        self.assertIn(htmlreport.NOTE_TOSS, page)
        with self.assertRaises(htmlreport.ReportError):
            htmlreport.today_page(None)

    def journal_rows(self, n):
        rows = []
        for i in range(n):
            day = "2026-09-%02d" % (i + 1)
            rows.append({"id": "%s-SYN001-1" % day.replace("-", ""), "symbol": "SYN001", "name": "합성종목", "date": day,
                         "setup": "시가 범위 돌파", "signal_time": "10:00", "entry_time": "10:00" if i else "10:30",
                         "entry_price": 10000, "plan_entry": 10000, "qty": 100, "stop": 9900, "target": 10200,
                         "flat_by": "15:15", "exit_price": 10200 if i % 2 else 9900, "exit_time": "11:00",
                         "reason": "target" if i % 2 else "stop"})
        p = os.path.join(self.tmp, "journal.jsonl")
        with open(p, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return rows, p

    def test_journal_trend_needs_enough_closed_trades(self):
        cfg = dict(krx.CONFIG_DEFAULTS)
        rows, _ = self.journal_rows(htmlreport.MIN_TREND - 1)
        self.assertEqual(htmlreport.journal_trend_section(rows, cfg), "")
        rows, _ = self.journal_rows(htmlreport.MIN_TREND)
        sec = htmlreport.journal_trend_section(rows, cfg)
        self.assertIn("거래 일지 추이 %d건" % htmlreport.MIN_TREND, sec)
        self.assertIn("늦은 진입", sec)
        self.assertNotIn(htmlreport.esc(htmlreport.NOTE_EXAMPLE), sec)

    def test_journal_command_draws_your_own_journal(self):
        _, p = self.journal_rows(8)
        out = os.path.join(self.tmp, "journal.html")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = htmlreport.main(["journal", "--journal", p, "--config", os.path.join(self.tmp, "none.json"),
                                    "--out", out])
        self.assertEqual(code, 0, err.getvalue())
        with open(out, encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn(htmlreport.esc(htmlreport.NOTE_OWN), page)
        self.assertNotIn(htmlreport.NOTE_SYNTH, page)
        self.assertIn("거래 일지 추이 8건", page)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(htmlreport.main(["journal", "--journal", os.path.join(self.tmp, "no.jsonl"),
                                              "--out", out]), 1)
            self.assertEqual(htmlreport.main(["journal", "--journal", p, "--since", "2027-01-01", "--out", out]), 1)

    def test_forward_section_flags_a_changed_lock(self):
        res = {"rule": "ORB15 저가손절 1R", "symbols": ["005930"], "trades": [], "judge_trades": 200, "hash": "aaa",
               "stats": {"trades": 0, "ci": None, "judged": None}, "verdict": "WAIT", "verdict_text": "아직",
               "dates": None, "sessions": {"005930": 0}, "cost": {}}
        sec = htmlreport.forward_section("x", res, dict(res, hash="bbb"))
        self.assertIn("지문이 다릅니다", sec)
        self.assertIn("미래 검증 x: 잠근 뒤 거래가 아직 없습니다", sec)
        self.assertNotIn("지문이 다릅니다", htmlreport.forward_section("x", res, dict(res)))
        self.assertIn("아직 update 전입니다", htmlreport.forward_section("x", None, dict(res, locked_at="2026-12-01 16:00",
                                                                                     first_session="2026-12-02")))

    def test_axis_ticks_are_round(self):
        self.assertEqual(htmlreport.ticks(-0.97, 0.08), [-0.75, -0.5, -0.25, 0.0])
        self.assertEqual(htmlreport.ticks(29300, 31600), [29500, 30000, 30500, 31000, 31500])

    def test_break_even_line_does_not_cross_a_label(self):
        bar = htmlreport.touch_svg({"p_target": 0.229, "p_stop": 0.612, "r_at_target": 2})
        self.assertIn("본전 33%", bar)
        self.assertIn("목표 먼저 27%", bar)


if __name__ == "__main__":
    unittest.main()
