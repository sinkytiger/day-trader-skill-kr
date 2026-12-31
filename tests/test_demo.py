"""키 없이 도는 데모: 8단계가 모두 끝나고, 실제 키를 읽지 않고, 남의 폴더를 건드리지 않는다."""

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from _load import ROOT  # noqa: F401  (sys.path 와 키 환경변수 정리)
from krcommon import demo, glance


class Demo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "demo")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_demo(self, folder=None, extra=()):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = demo.main(["--dir", folder or self.dir, "--replays", "300", "--planted", "12"] + list(extra))
        return code, out.getvalue()

    def test_readmes_show_real_demo_output(self):
        """README 두 개에 옮긴 데모 출력은 지금 데모가 기본 재생 횟수로 내는 줄 그대로다."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = demo.main(["--dir", self.dir, "--en"])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        printed = set(x.rstrip() for x in text.splitlines())
        with open(os.path.join(self.dir, "trader-kr", "report.en.html"), encoding="utf-8") as fh:
            self.assertIn("<html lang='en'>", fh.read())         # --en 은 그림 화면도 영어판을 쓴다

        def blocks(path, after):
            with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
                body = fh.read().split(after, 1)[1]
            return [b.split("```", 1)[0] for b in body.split("```text\n")[1:]]

        en = blocks("README.en.md", "## What the demo prints")[0]
        ko_card, ko_lab, ko_forward = blocks("README.md", "## 이렇게 보인다")[:3]
        self.assertIn("미래 검증: ", ko_forward)
        checked = 0
        for block in (en, ko_card, ko_forward):
            for x in block.splitlines():
                if x.strip():
                    self.assertIn(x.rstrip(), printed, x)
                    checked += 1
        self.assertGreater(checked, 40)
        self.assertEqual(sum(1 for x in en.splitlines() if x.startswith("EN: ")), 10)
        # 실험실 판정은 한 줄을 README 에서 두 줄로 나눠 적었다
        self.assertIn(" ".join(ko_lab.split()), " ".join(text.split()))
        # "한눈에 보기" 표의 칸은 지금 데모의 lab.json 에서 나온다
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            cells = [[c.strip().replace("\\~", "~") for c in x.split("|")[1:5]] for x in fh if x.startswith("| ")]
        rows = glance.rows(demo.read(self.dir, "lab.json"))
        with open(os.path.join(ROOT, "tests", "promise", "names.json"), encoding="utf-8") as fh:
            self.assertEqual(sorted(demo.read(self.dir, "lab.json")), json.load(fh)["lab.json"])   # 버전 약속: 더하기만 한다
        self.assertEqual(len(rows), 10)
        for r in rows:
            self.assertIn(["%d" % r["no"], r["q"], r["a"], r["n"]], cells)

    def test_english_summaries_follow_each_step(self):
        code, plain = self.run_demo()
        self.assertEqual(code, 0, plain)
        self.assertNotIn("EN:", plain)
        code, text = self.run_demo(extra=["--en"])
        self.assertEqual(code, 0, text)
        en = [x for x in text.splitlines() if x.startswith("EN: ")]
        starts = ["Offline demo", "Scanner: 1 of 3", "Entry timer: signal at 10:15", "Exit plan, made before buying",
                  "Time machine:", "Position size: 119 shares", "Risk check: PASS", "Journal: bought at",
                  "Strategy lab: 48", "Forward test: round 1", "One card:", "All eight steps"]
        self.assertEqual(len(en), len(starts), en)
        for line, start in zip(en, starts):
            self.assertTrue(line[4:].startswith(start), line)
        for line in text.splitlines():
            if line.startswith(("EN: ", "    ")) and line.isascii():
                self.assertLessEqual(len(line), 100, line)

        # 영어 줄을 빼면 기본 출력과 같다 (걸린 시간 줄만 다를 수 있다)
        def korean(t):
            keep, in_en = [], False
            for x in t.splitlines():
                if x.startswith("EN: "):
                    in_en = True
                    continue
                if in_en and x.startswith("    "):
                    continue
                in_en = False
                keep.append(re.sub(r"^\(\d+\.\d초, 종료 코드", "(t, 종료 코드", x))
            return keep
        self.assertEqual(korean(text), korean(plain))

        # 영어 줄의 숫자는 한국어 출력의 숫자와 같다
        joined = " ".join(x.strip() for x in text.splitlines() if x.startswith(("EN: ", "    ")) and x.isascii())
        self.assertEqual(re.search(r"Target first ([\d.]+%)", joined).group(1),
                         re.search(r"목표 먼저\s+([\d.]+%)", text).group(1))
        self.assertEqual(re.search(r"after costs: (\d+) of (\d+)", joined).groups(),
                         re.search(r"(\d+)개(?: 규칙)? 중 비용 뺀 평균 R 이 양수인 것 (\d+)개", text).groups()[::-1])
        self.assertEqual(re.search(r"Loss at the stop ([\d,]+) won", joined).group(1),
                         re.search(r"손절 때 손실 ([\d,]+)원 \(한도", text).group(1))
        self.assertIn("Out of sample: %s trades" % re.search(r"시험 기간 성적: 거래 (\d+)건", text).group(1), joined)

    def test_all_eight_steps_run_offline(self):
        code, text = self.run_demo()
        self.assertEqual(code, 0, text)
        for n in range(1, 9):
            self.assertIn("== %d/8 " % n, text)
        self.assertIn("PASS  #1 매수 SYN001", text)
        self.assertIn("== 한 번에", text)
        self.assertIn("1. PASS      SYN001 합성종목  신호 10:15 (방금)", text)
        self.assertIn("저장된 파일", text)
        self.assertNotIn("토스증권. 후보", text)
        for name in ("watchlist", "entry", "plan", "timemachine", "orders", "lab"):
            self.assertTrue(os.path.exists(os.path.join(self.dir, "trader-kr", name + ".json")), name)
        for name in ("forward/demo.lock.json", "forward/demo.json", "report.html", "lab.html"):
            self.assertTrue(os.path.exists(os.path.join(self.dir, "trader-kr", name)), name)
        self.assertIn("판정: 아직 (표본 부족)", text)          # 잠근 규칙은 판정 건수 전이라 판정하지 않는다
        with open(os.path.join(self.dir, "trader-kr", "orders.json"), encoding="utf-8") as fh:
            self.assertIs(json.load(fh)["send_orders"], False)

    def test_rerun_starts_a_fresh_journal(self):
        self.assertEqual(self.run_demo()[0], 0)
        self.assertEqual(self.run_demo()[0], 0)
        with open(os.path.join(self.dir, "trader-kr", "journal.jsonl"), encoding="utf-8") as fh:
            self.assertEqual(len([x for x in fh if x.strip()]), 1)

    def test_refuses_a_folder_it_did_not_make(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "mine.txt"), "w") as fh:
            fh.write("x")
        code, text = self.run_demo()
        self.assertEqual(code, 1)
        self.assertIn("데모가 만든 폴더가 아닙니다", text)
        self.assertEqual(os.listdir(self.dir), ["mine.txt"])

    def test_child_processes_cannot_see_real_keys(self):
        os.environ["TOSS_CLIENT_ID"] = "x"
        try:
            env = demo.child_env(self.dir)
        finally:
            os.environ.pop("TOSS_CLIENT_ID", None)
        for k in demo.KEY_ENV:
            self.assertNotIn(k, env)
        self.assertEqual(env["HOME"], os.path.abspath(self.dir))
        self.assertEqual(env["USERPROFILE"], os.path.abspath(self.dir))


if __name__ == "__main__":
    unittest.main()
