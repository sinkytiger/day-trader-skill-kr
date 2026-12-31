"""버전 약속 (VERSIONING.md): 설정, 스킬, 명령의 이름이 빠지지 않았고 0.26.0 으로 만든 기록이 지금도 열리는지 본다.

이름은 promise/names.json 에 적혀 있다. 새 이름을 더했으면 이렇게 적는다 (더하기만 하고 빼지 않는다):
    python tests/test_promise.py --write
names.json 의 "lab.json" 과 "csvcheck --json" 은 손으로 더한다 (test_demo.py 와 test_csvcheck.py 가 본다).
"""

import argparse
import contextlib
import datetime
import importlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

from _load import ROOT, load
from krcommon import krx
import synth

HERE = os.path.join(ROOT, "tests", "promise")
NAMES = os.path.join(HERE, "names.json")
# 공개 쪽을 만드는 명령은 약속에 들지 않는다
LEFT_OUT = ("krcommon/htmlreport.py site",)
SCRIPTS = ["krcommon/demo.py", "krcommon/doctor.py", "krcommon/htmlreport.py", "krcommon/keys.py",
           "trader-kr-alerts/alerts.py", "trader-kr-broker/broker.py", "trader-kr-budget/size.py",
           "trader-kr-earnings/earnings.py", "trader-kr-entry/entry.py", "trader-kr-exit/exit.py",
           "trader-kr-insider/insider.py", "trader-kr-invest/invest.py", "trader-kr-invest/value.py",
           "trader-kr-journal/journal.py", "trader-kr-lab/csvcheck.py", "trader-kr-lab/lab.py",
           "trader-kr-masters/implied.py", "trader-kr-masters/masters.py", "trader-kr-news/news.py",
           "trader-kr-notes/tg.py", "trader-kr-risk/check.py", "trader-kr-scanner/scan.py",
           "trader-kr-timemachine/timemachine.py", "trader-kr-today/today.py"]
# 하위 명령마다 parser 를 따로 만드는 스크립트
SPLIT = {"trader-kr-alerts/alerts.py": ("clock", "add", "check", "quote", "list", "reset", "remove"),
         "trader-kr-insider/insider.py": ("new", "market", "show"),
         "trader-kr-news/news.py": ("check", "market", "read")}


LAB_SCORE = (14, -0.7617)      # 견본 규칙을 합성 자료에 채점한 거래 수와 비용 뺀 평균 R


class _Parsed(Exception):
    pass


def parser_of(module, argv):
    """main 을 부르되 명령줄을 읽는 순간 멈추고 그 parser 를 받는다. 그 뒤의 일은 아무것도 하지 않는다."""
    got = []

    def stop(self, *a, **k):
        got.append(self)
        raise _Parsed()
    real = argparse.ArgumentParser.parse_args, argparse.ArgumentParser.parse_known_args, sys.argv
    argparse.ArgumentParser.parse_args = argparse.ArgumentParser.parse_known_args = stop
    sys.argv = ["x"] + list(argv)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            module.main(list(argv)) if module.main.__code__.co_argcount else module.main()
    except _Parsed:
        pass
    finally:
        argparse.ArgumentParser.parse_args, argparse.ArgumentParser.parse_known_args, sys.argv = real
    if not got:
        raise AssertionError("%s 의 명령을 읽지 못했습니다" % module.__name__)
    return got[0]


def walk(parser, path, out):
    """--선택, <순서로 주는 값>, --선택=고르는값 을 모은다."""
    out[path] = names = []
    for a in parser._actions:
        if not isinstance(a, argparse._SubParsersAction):
            own = [o for o in a.option_strings if o.startswith("--") and o != "--help"] or ([] if a.option_strings else ["<%s>" % a.dest])
            names += own + ["%s=%s" % (own[0], c) for c in (a.choices or []) if own]
    names.sort()
    for a in parser._actions:
        if isinstance(a, argparse._SubParsersAction):
            for name, sub in a.choices.items():
                walk(sub, path + " " + name, out)


def commands_now():
    out = {}
    for rel in SCRIPTS:
        folder, name = os.path.dirname(rel), os.path.basename(rel)[:-3]
        module = importlib.import_module("krcommon." + name) if folder == "krcommon" else load(folder, name)
        for cmd in SPLIT.get(rel, (None,)):
            p = parser_of(module, [cmd] if cmd else [])
            if cmd and not p.prog.endswith(" " + cmd):
                raise AssertionError("%s 에 하위 명령 %s 이 없습니다 (읽은 것: %s)" % (rel, cmd, p.prog))
            walk(p, rel + (" " + cmd if cmd else ""), out)
    for part in load("trader-kr-notes", "notes").PARTS:
        out.setdefault("trader-kr-notes/notes.py " + part, [])
    return {k: v for k, v in out.items() if k not in LEFT_OUT}


def kind(v):
    return "true/false" if isinstance(v, bool) else "list" if isinstance(v, list) else "text" if isinstance(v, str) else "number"


def names_now():
    skills = sorted(d for d in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, d, "SKILL.md")))
    agents = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "agents")) if f.endswith(".md"))
    return {"config": {k: kind(v) for k, v in krx.CONFIG_DEFAULTS.items()}, "skills": skills, "agents": agents,
            "commands": commands_now()}


def promised():
    with open(NAMES, encoding="utf-8") as fh:
        return json.load(fh)


def text(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.now = promised(), names_now()

    def test_nothing_promised_is_gone(self):
        gone = ["설정 " + k for k in self.old["config"] if k not in self.now["config"]]
        for what in ("skills", "agents"):
            gone += [x for x in self.old[what] if x not in self.now[what]]
        seen = 0
        for cmd, options in self.old["commands"].items():
            if cmd not in self.now["commands"]:
                gone.append(cmd)
                continue
            gone += ["%s %s" % (cmd, o) for o in options if o not in self.now["commands"][cmd]]
            seen += len(options)
        self.assertEqual(gone, [], "약속한 이름이 빠졌습니다. VERSIONING.md 의 '이름을 빼야 할 때' 를 보세요")
        self.assertEqual({k: v for k, v in self.now["config"].items() if k in self.old["config"]}, self.old["config"])
        self.assertEqual((len(self.old["config"]) >= 26, len(self.old["skills"]) >= 17, len(self.old["commands"]) >= 80,
                          seen >= 400), (True,) * 4)                        # 목록이 비어서 통과하는 일이 없게

    def test_new_names_are_written_down(self):
        new = [k for k in self.now["config"] if k not in self.old["config"]]
        for what in ("skills", "agents"):
            new += [x for x in self.now[what] if x not in self.old[what]]
        for cmd, options in self.now["commands"].items():
            new += ["%s %s" % (cmd, o) for o in options if o not in self.old["commands"].get(cmd, [])]
            new += [cmd] if cmd not in self.old["commands"] else []
        self.assertEqual(new, [], "새 이름은 python tests/test_promise.py --write 로 약속 목록에 더하세요")

    def test_the_document_lists_them(self):
        doc = text("VERSIONING.md")
        table = doc.split("### 1.", 1)[1].split("### 2.", 1)[0]
        listed = [k for row in table.splitlines() if row.startswith("| `") for k in re.findall(r"`([a-z_]+)`", row.split("|")[1])]
        self.assertEqual(sorted(listed), sorted(self.old["config"]))
        part = doc.split("### 2.", 1)[1].split("### 3.", 1)[0]
        self.assertEqual(sorted(re.findall(r"`/(trader-kr-[a-z]+)`", part)), self.old["skills"])
        for a in self.old["agents"]:
            self.assertIn("`%s`" % a, part)


class Records(unittest.TestCase):
    """0.26.0 으로 만든 파일 (합성 자료) 을 지금 코드로 연다. 쓰는 사람의 trader-kr/ 는 건드리지 않게 빈 폴더에서 돈다."""

    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, module, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = module.main(argv)
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def test_settings(self):
        cfg = krx.read_config(os.path.join(HERE, "config.json"))
        self.assertEqual((cfg["budget"], cfg["send_orders"]), (5000000, False))
        with open("short.json", "w", encoding="utf-8") as fh:
            json.dump({"budget": 1000000}, fh)                              # 항목이 빠진 옛 설정은 기본값으로 돈다
        self.assertEqual(krx.read_config("short.json"), dict(krx.CONFIG_DEFAULTS, budget=1000000))

    def test_journal(self):
        journal = load("trader-kr-journal", "journal")
        where = ["--journal", os.path.join(HERE, "journal.jsonl"), "--config", os.path.join(HERE, "config.json")]
        self.assertIn("20261028-SYN001-1", self.run_main(journal, where + ["list"]))
        doc = json.loads(self.run_main(journal, where + ["report", "--json"]))
        self.assertIn("SYN001", json.dumps(doc))

    def test_portfolio(self):
        with open(os.path.join(HERE, "portfolio.json"), encoding="utf-8") as fh:
            acct = load("trader-kr-risk", "check").account({}, json.load(fh))
        self.assertEqual(acct, {"cash": 3000000.0, "shares": {"000000": 10.0}, "values": {"000000": 300000.0}})

    def test_alert_rules(self):
        said = self.run_main(load("trader-kr-alerts", "alerts"), ["list", "--rules", os.path.join(HERE, "alerts.json")])
        self.assertIn("time-1510", said)
        self.assertIn("정리 준비", said)

    def test_thesis(self):
        said = self.run_main(load("trader-kr-masters", "masters"), ["thesis", "show", "--symbol", "000000", "--dir", HERE])
        for part in ("합성 예시 논지", "매출이 는다", "원가가 오른다"):
            self.assertIn(part, said)

    def test_us_watchlist(self):
        """네트워크가 있어야 도는 단계라 이름만 본다: 예시 파일의 항목을 스크립트가 그 이름으로 읽는다."""
        with open(os.path.join(ROOT, "trader-kr-notes", "us-watchlist.example.json"), encoding="utf-8") as fh:
            example = json.load(fh)
        source = text(os.path.join("trader-kr-notes", "uswatch.py"))
        for key in ("tickers", "names", "extra_cik"):
            self.assertIn(key, example)
            self.assertRegex(source, r'wl(\.get\(|\[)"%s"' % key)

    def test_key_places(self):
        """키 파일의 위치와 환경변수 이름. 키는 읽지 않고 문서와 코드에 같은 이름이 있는지만 본다."""
        doc = text("VERSIONING.md")
        checked = 0
        for name, folder, words in (("krcommon/toss.py", ".tossinvest", ("credentials.json", "TOSS_CLIENT_ID", "TOSS_CLIENT_SECRET",
                                                                          "TOSS_CREDENTIALS")),
                                    ("krcommon/krxdata.py", ".krx", ("api_key", "KRX_API_KEY")),
                                    ("krcommon/dart.py", ".dart", ("api_key", "DART_API_KEY")),
                                    ("krcommon/kis.py", ".kis", ("credentials.json", "KIS_APP_KEY", "KIS_APP_SECRET", "KIS_ACCOUNT")),
                                    ("trader-kr-notes/tg.py", ".telegram", ("bot.json", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))):
            self.assertIn("`~/%s/%s`" % (folder, words[0]), doc)
            for w in (folder,) + words:
                self.assertIn('"%s"' % w, text(name), name)
                checked += 1
            for w in words[1:]:
                self.assertIn("`%s`" % w, doc)
        self.assertEqual(checked, 20)

    def test_forward_locks_still_score(self):
        """여기서 실패하면 쓰는 사람의 잠근 시험도 멈추거나, 멈추지 않은 채 숫자가 달라진다 (VERSIONING.md 의 '잠근 전진 시험')."""
        lab = load("trader-kr-lab", "lab")
        lock = lab.read_lock(os.path.join(HERE, "lab.lock.json"))
        # 지문은 run_rule 만 본다. 그 함수가 쓰는 표와 상수가 바뀌면 지문은 같아도 성적이 달라진다. 규칙이 바뀌어 고친 것이면
        # 이 값도 고치고 변경 기록의 "숫자 달라짐" 에 전진 시험을 적는다
        self.assertEqual((krx.TICK_TABLE, krx.TOP_TICK), (((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100),
                                                           (500000, 500)), 1000))
        self.assertEqual((lab.ENTRY_FIRST_END, lab.ENTRY_LAST_SLOT, lab.FLAT_SLOT), (15, 69, 74))
        days = lab.full_sessions(synth.make_history()).values()
        score = [t["R_net"] for t in (lab.run_rule(d, lock["variant"], lock["cost"]) for d in days) if t]
        self.assertEqual((len(score), round(sum(score) / len(score), 4)), LAB_SCORE)
        value = load("trader-kr-invest", "value")
        for name in ("old-value", "old-r5"):
            self.assertEqual(value.read_lock(os.path.join(HERE, name + ".lock.json"))["name"], name)


class Changelog(unittest.TestCase):
    def test_versions_and_dates_in_order(self):
        doc = text("CHANGELOG.md")
        heads = re.findall(r"^## (\d+)\.(\d+)\.(\d+) \((\d{4}-\d{2}-\d{2})", doc, re.M)
        versions = [tuple(int(x) for x in h[:3]) for h in heads]
        days = [datetime.date.fromisoformat(h[3]) for h in heads]
        self.assertEqual(len(versions), len(re.findall(r"^## \d", doc, re.M)))
        self.assertGreaterEqual(len(versions), 28)
        self.assertEqual(versions, sorted(set(versions), reverse=True))
        self.assertEqual(days, sorted(days, reverse=True))
        self.assertEqual(versions[-1], (0, 1, 0))
        plugin = json.loads(text(os.path.join(".claude-plugin", "plugin.json")))
        self.assertEqual("%d.%d.%d" % versions[0], plugin["version"])       # 번호를 올리면 변경 기록도 쓴다


def write():
    now, old = names_now(), promised() if os.path.exists(NAMES) else {}
    doc = dict(old)
    doc["config"] = dict(now["config"], **old.get("config", {}))
    for what in ("skills", "agents"):
        doc[what] = sorted(set(now[what]) | set(old.get(what, [])))
    cmds = old.get("commands", {})
    doc["commands"] = {k: sorted(set(now["commands"].get(k, [])) | set(cmds.get(k, []))) for k in sorted(set(now["commands"]) | set(cmds))}
    with open(NAMES, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("%s: 설정 %d, 스킬 %d, 명령 %d" % (NAMES, len(doc["config"]), len(doc["skills"]), len(doc["commands"])))


if __name__ == "__main__":
    write() if "--write" in sys.argv else unittest.main()
