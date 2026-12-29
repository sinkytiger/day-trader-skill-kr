import base64
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest

from _load import ROOT, load
from krcommon import csvpage, htmlreport, synth, webcheck

C = load("trader-kr-lab", "csvcheck")
ODD = ["<img src=x onerror=alert(1)>", "a&b 'q' \"z\"", "</pre><script>alert(2)</script>"]
DRIVER = """
import json, sys
sys.path.insert(0, sys.argv[1])
from krcommon import webcheck
info = json.loads(webcheck.start(sys.argv[2], json.dumps({"en": sys.argv[3] == "en"})))
out = json.loads(webcheck.finish([webcheck.run(i) for i in range(info["jobs"])], "r.csv"))
sys.stdout.buffer.write(json.dumps([info, out, sorted(m.__file__ for m in sys.modules.values() if getattr(m, "__file__", None))]).encode("utf-8"))
"""


def table(names, n=60, mean=0.0, sd=0.01, seed=3):
    r = random.Random(seed)
    days = [d.isoformat() for d in synth.business_days(synth.PLAN_DAY, n)]
    quoted = ['"%s"' % x.replace('"', '""') for x in names]
    return "\n".join([",".join(["date"] + quoted)] + [",".join([d] + ["%.6f" % r.gauss(mean, sd) for _ in names]) for d in days]) + "\n"


class Browser(unittest.TestCase):
    """webcheck.py: 브라우저가 부르는 순서대로 불러 명령줄의 답과 견준다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def put(self, text, name="r.csv"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def go(self, path, **opt):
        info = json.loads(webcheck.start(path, json.dumps(opt)))
        if not info["ok"]:
            return info
        return json.loads(webcheck.finish([webcheck.run(i) for i in range(info["jobs"])], "r.csv"))

    def test_the_published_bundle_is_enough_and_gives_the_same_answer(self):
        """묶음에 든 파일만 있는 빈 폴더에서 돌려, 빠진 모듈이 없는지와 답이 명령줄과 같은지 본다."""
        app = os.path.join(self.tmp.name, "app")
        for p, text in json.loads(csvpage.bundle()[0]).items():
            htmlreport.write(os.path.join(app, *p.split("/")), text)
        path = self.put(table(["a", "b", "c"]))
        for code in ("ko", "en"):
            run = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", DRIVER, app, path, code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
            info, out, files = json.loads(run.stdout.decode("utf-8"))
            self.assertEqual((info["jobs"], info["rules"], info["dates"]), (6, 3, 60))
            self.assertEqual(out["text"], "\n".join(C.report(C.check(C.load(path)), "r.csv", code == "en")))
            here = os.path.normcase(os.path.realpath(ROOT))
            self.assertEqual([f for f in files if os.path.normcase(os.path.realpath(f)).startswith(here + os.sep)], [])

    def test_options_reach_the_same_functions(self):
        path = self.put(table(["a", "b", "idx"], mean=0.001))
        out = self.go(path, bench="idx", tried="1,000", per_year="200", en=True)
        want = C.report(C.check(C.load(path, bench="idx"), 200.0, 1000), "r.csv", True)
        self.assertEqual(out["text"], "\n".join(want))
        money = self.go(path, kind="money", unit="")
        self.assertEqual(money["text"], "\n".join(C.report(C.check(C.load(path, "원")), "r.csv")))
        one = self.go(self.put(table(["a"])))
        self.assertEqual(one["text"], "\n".join(C.report(C.check(C.load(os.path.join(self.tmp.name, "r.csv"))), "r.csv")))

    def test_text_from_the_file_is_escaped(self):
        path = self.put(table(ODD))
        out = self.go(path)
        self.assertNotRegex(out["html"], r"<(img|script)\b")
        self.assertIn(htmlreport.esc(ODD[0]), out["html"])
        self.assertNotIn("&amp;lt;", out["html"])         # 두 번 바꾸지도 않는다
        named = json.loads(webcheck.start(path, "{}"))
        html_ = json.loads(webcheck.finish([webcheck.run(i) for i in range(named["jobs"])], "<b>x</b>.csv"))["html"]
        self.assertNotIn("<b>x</b>", html_)

    def test_errors_speak_the_words_of_the_page(self):
        good = self.put(table(["a", "b"]))
        curve = self.put("\n".join(["date,a"] + ["%s,%.3f" % (d.isoformat(), 1 + i / 100.0) for i, d in enumerate(synth.business_days(synth.PLAN_DAY, 60))]), "c.csv")
        hole = self.put(table(["a", "b"]).rsplit(",", 1)[0] + ",\n", "h.csv")
        big = self.put(table(["a", "b"], sd=2.0), "big.csv")
        cases = [(good, {"tried": "1"}, "'모두 시험한 규칙 수' 는 파일에"), (good, {"tried": "x"}, "정수"), (good, {"tried": "2000000000"}, "10억"), (good, {"per_year": "1,5"}, "366"), (good, {"per_year": "0"}, "366"),
                 (good, {"bench": "KOSPI"}, "기준으로 적은 KOSPI 칸이 없습니다"), (good, {"kind": "?"}, "값의 종류"), (curve, {}, "그대로 읽기"),
                 (hole, {"bench": "b"}, "빈칸이 있습니다"), (big, {}, "'값의 종류' 를 바꿔"), (self.put("", "e.csv"), {}, "빈 파일")]
        for path, opt, word in cases:
            ko, en = self.go(path, **opt), self.go(path, en=True, **opt)
            self.assertFalse(ko["ok"] or en["ok"], opt)
            self.assertIn(word, ko["error"])
            self.assertNotIn("--", ko["error"] + en["error"])
            self.assertNotRegex(en["error"], "[가-힣]")

    def test_names_from_the_file_are_left_alone(self):
        self.assertEqual(webcheck.plain("--bench --bench x 칸이 없습니다. 있는 칸: --bench y", False), "기준으로 적은 --bench x 칸이 없습니다. 있는 칸: --bench y")
        self.assertEqual(webcheck.plain("column --tried must, x", True), "column --tried must, x")

    def test_more_tries_than_rules_is_named_as_part_of_the_verdict(self):
        path = self.put(table(["a", "b"], 120, mean=0.004))
        few, many = self.go(path, tried="2")["html"], self.go(path, tried="100000000")["html"]
        self.assertNotIn("본페로니", few.split("<table")[0])
        self.assertIn("시험한 수 100000000개의 본페로니 보정을 더해", many.split("<table")[0])
        self.assertNotEqual(few.split("</div>")[0], many.split("</div>")[0])          # 판정도 달라진다

    def test_command_options_do_not_show_outside_the_plain_text(self):
        for names in (["a"], ["a", "b", "c"]):
            for mean in (0.0, 0.004):
                path = self.put(table(names, 120, mean=mean))
                for en in (False, True):
                    html_ = self.go(path, en=en)["html"].split("<details>")[0]
                    self.assertNotIn("--", html_)
                    if en:
                        self.assertNotRegex(html_, "[가-힣]")

    def test_check_takes_a_runner(self):
        doc = C.load(self.put(table(["a", "b", "c"])))
        seen = []
        self.assertEqual(C.check(doc, run=lambda jobs: (seen.extend(j[0] for j in jobs), C.run_tasks(jobs, 1))[1]), C.check(doc))
        self.assertEqual(seen, ["romano_wolf"] * 3 + ["spa", "mcs", "pbo_cscv"])


class Page(unittest.TestCase):
    def setUp(self):
        self.pages = {c: csvpage.build(c, [("x", "index.html")], "https://github.com/O/R", "../" if c == "en" else "") for c in ("ko", "en")}

    def conf(self, page):
        return json.loads(re.search(r"<script type='application/json' id='csv-conf'>(.*?)</script>", page, re.S).group(1))

    def test_only_the_scripts_on_the_page_may_run_and_connections_are_named(self):
        for page in self.pages.values():
            policy = re.search(r"<meta http-equiv='Content-Security-Policy' content=\"(.*?)\">", page).group(1)
            rules = {p.split()[0]: p.split()[1:] for p in policy.split("; ")}
            scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
            self.assertEqual(len(scripts), 2)
            want = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() for s in scripts]
            self.assertEqual(rules["script-src"], want + ["blob:", "'wasm-unsafe-eval'"])
            self.assertEqual(rules["connect-src"], ["'self'", csvpage.RUNTIME])
            self.assertEqual(rules["default-src"], ["'none'"])
            self.assertEqual((rules["form-action"], rules["worker-src"]), (["'none'"], ["blob:"]))
            self.assertLess(page.index("Content-Security-Policy"), page.index("<script"))
            self.assertNotRegex(page, r"<script[^>]+src=|\son\w+=['\"]")
            self.assertNotIn("__CSP__", page)

    def test_runtime_files_are_pinned_with_hashes(self):
        conf = self.conf(self.pages["ko"])
        self.assertRegex(conf["runtime"], r"^https://cdn\.jsdelivr\.net/pyodide/v\d+\.\d+\.\d+/full/$")
        names = {f[0] for f in conf["files"]}
        self.assertLessEqual(set(re.findall(r"conf\.runtime \+ '([\w.]+)'", csvpage.WORKER)), names)     # 대조한 파일만 돌린다
        self.assertLessEqual({"pyodide.js", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"}, names)
        for name, digest in conf["files"]:
            self.assertRegex(digest, r"^sha384-[A-Za-z0-9+/]{64}$", name)

    def test_page_and_script_agree_on_ids_and_words(self):
        for code, page in self.pages.items():
            ids = set(re.findall(r"\bid='([\w-]+)'", page))
            self.assertEqual(set(re.findall(r"\$\('([\w-]+)'\)", csvpage.MAIN)) - ids, {"result"})        # 결과는 webcheck.py 가 만든다
            self.assertEqual({x for x in re.findall(r"<label for='([\w-]+)'", page)} - ids, set())
            text = self.conf(page)["text"]
            self.assertEqual(set(re.findall(r"\bT\.(\w+)", csvpage.MAIN)), set(text))
            for k in ("loading", "crash", "noload"):
                self.assertEqual(bool(re.search("[가-힣]", text[k])), code == "ko")
        self.assertNotRegex(re.sub(r"<(script|style).*?</\1>", "", self.pages["en"], flags=re.S), "[가-힣]")

    def test_addresses_are_relative_to_the_page(self):
        ko, en = self.conf(self.pages["ko"]), self.conf(self.pages["en"])
        self.assertEqual((ko["example"], en["example"]), (csvpage.EXAMPLE_OUT, "../" + csvpage.EXAMPLE_OUT))
        self.assertEqual(en["bundle"], "../" + ko["bundle"])
        self.assertEqual(ko["bundle"].split("?v=")[1], hashlib.sha256(csvpage.bundle()[0].encode("utf-8")).hexdigest()[:12])


if __name__ == "__main__":
    unittest.main()
