#!/usr/bin/env python3
"""키 없이 합성 자료로 8단계를 한 번에 돌려 본다.

    python krcommon/demo.py                        # trader-kr-demo/ 에 파일을 만들고 8단계를 돌린다
    python krcommon/demo.py --replays 2000         # 타임머신을 짧게
    python krcommon/demo.py --dir 다른폴더
    python krcommon/demo.py --en                   # 단계마다 영어 요약 (English summaries)

합성 종목 3개(SYN001~SYN003)의 1분봉과 합성 호가창·종목 상태를 만들고, 각 스킬의 스크립트를
오프라인 옵션으로 차례로 부른다. Claude 가 스킬을 쓸 때 부르는 것과 같은 스크립트다. 실제 시세가
아니고, 네트워크를 쓰지 않고, 실제 키도 읽지 않는다: 스크립트의 홈 폴더를 데모 폴더로 바꾸고 키
환경변수를 지운다. 거래일은 2026-10-28 (수), 신호는 10:15 에 나온다.
종료 코드 0 = 8단계가 모두 예상대로 끝남.
"""

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import textwrap
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from krcommon import htmlreport, krx, liquidity, synth  # noqa: E402

MARK = ".trader-kr-demo"
FORWARD = "demo"                 # 8단계에서 잠그는 미래 검증 이름 (trader-kr/forward/demo.lock.json)
LAB_NOW = "2026-10-29 08:00"     # 실험실과 미래 검증을 돌리는 시각: 계획일 다음 날 아침
DAY = synth.PLAN_DAY.isoformat()
SIGNAL = DAY + " 10:15:05"
NOW = DAY + " 10:15:30"          # 신호 25초 뒤에 계획하고 사는 것으로 본다
BUY = "10:15"
KEY_ENV = ("TOSS_CLIENT_ID", "TOSS_CLIENT_SECRET", "TOSS_CREDENTIALS", "KRX_API_KEY", "DART_API_KEY")

# 합성 호가창: 매수 1호가 30,450, 매도 1호가 30,500 (1칸 벌어짐)
BOOK = {"asks": [{"price": "30500", "quantity": "300"}, {"price": "30550", "quantity": "600"},
                 {"price": "30600", "quantity": "900"}],
        "bids": [{"price": "30450", "quantity": "300"}, {"price": "30400", "quantity": "600"},
                 {"price": "30350", "quantity": "900"}]}


class DemoError(Exception):
    pass


PLANTED = 240                     # 실험실이 우위를 심어 시험하는 횟수 (자료 길이마다)


def charts():
    """SYN001 = 마지막 날 10:15 에 범위를 넘는 62 거래일, SYN002 = 마지막 날까지 무작위 걸음인
    62 거래일, SYN003 = 범위를 한 번도 넘지 않는 하루."""
    a = synth.make_history()
    b = synth.make_history(seed=23)
    before = [x for x in b["bars"] if krx.kst_of(x["t"]).date() < synth.PLAN_DAY]
    last, _ = synth.random_day(synth.PLAN_DAY, before[-1]["c"], random.Random(29))
    b = dict(b, symbol="SYN002", name="합성종목2", bars=before + last)
    c = dict(synth.flat_day(), symbol="SYN003", name="합성종목3")
    return [a, b, c]


def prev_close(chart):
    last = [x for x in chart["bars"] if krx.kst_of(x["t"]).date() < synth.PLAN_DAY]
    return int(last[-1]["c"])


def price_at(chart, hhmm):
    """그 시각에 끝난 1분봉의 종가."""
    end = krx.ts_of(krx.parse_now(DAY + " " + hhmm))
    rows = [x for x in chart["bars"] if x["t"] + 60 <= end]
    return int(rows[-1]["c"])


def what_happened(chart, plan, entry_hhmm):
    """합성 자료의 그날 나머지 1분봉으로 손절, 목표, 시간 청산 중 무엇이 먼저였는지 본다.
    한 봉 안에서는 손절을 먼저 본다. (가격, 시각 HH:MM, 이유)."""
    start = krx.ts_of(krx.parse_now(DAY + " " + entry_hhmm))
    flat = krx.ts_of(krx.parse_now(DAY + " " + plan["flat_by"]))
    stop, target = float(plan["stop"]), float(plan["target"])
    last = None
    for x in chart["bars"]:
        if x["t"] < start or x["t"] + 60 > flat:
            continue
        end = krx.kst_of(x["t"] + 60).strftime("%H:%M")
        if x["l"] <= stop:
            return min(x["o"], stop), end, "stop"
        if x["h"] >= target:
            return max(x["o"], target), end, "target"
        last = (x["c"], end, "flat")
    if last is None:
        raise DemoError("진입 뒤 봉이 없습니다")
    return last


def status_doc(chart, last):
    lo, up = krx.price_limits(prev_close(chart))
    stock = {"symbol": "SYN001", "name": chart["name"], "market": "KOSPI", "securityType": "STOCK",
             "isCommonShare": True, "status": "ACTIVE", "currency": "KRW",
             "koreanMarketDetail": {"liquidationTrading": False, "nxtSupported": True,
                                    "krxTradingSuspended": False, "nxtTradingSuspended": False}}
    return {"SYN001": {"stock": stock, "warnings": [], "fetched_at": NOW + ":00",
                       "price_limits": {"timestamp": DAY + "T09:00:00+09:00", "upperLimitPrice": str(up),
                                        "lowerLimitPrice": str(lo), "currency": "KRW"},
                       "orderbook": BOOK, "disclosures": [],
                       "price": {"lastPrice": str(last), "timestamp": DAY + "T%s:00+09:00" % BUY}}}


def prepare(folder):
    """데모 폴더를 만든다. 이미 있는 폴더는 데모가 만든 폴더일 때만 비우고 다시 쓴다."""
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.exists(os.path.join(folder, MARK)):
        raise DemoError("%s 는 데모가 만든 폴더가 아닙니다. 비어 있는 폴더나 새 이름을 --dir 로 주세요" % folder)
    for sub in ("trader-kr", "bars"):
        shutil.rmtree(os.path.join(folder, sub), ignore_errors=True)
    os.makedirs(os.path.join(folder, "bars"), exist_ok=True)
    with open(os.path.join(folder, MARK), "w", encoding="utf-8") as fh:
        fh.write("python krcommon/demo.py 가 만든 폴더입니다. 다시 돌리면 trader-kr/ 와 bars/ 를 지우고 새로 씁니다.\n")
    out = {}
    for ch in charts():
        krx.write_json(os.path.join(folder, "bars", ch["symbol"] + ".json"), ch)
        out[ch["symbol"]] = ch
    with open(os.path.join(ROOT, "trader-kr-budget", "config.example.json"), encoding="utf-8") as fh:
        krx.write_json(os.path.join(folder, "trader-kr", "config.json"), json.load(fh))
    # 장 운영 정보: 2026-10-28 은 평일 기본 장 (데모 값)
    cal = krx.Calendar({DAY: krx.Session(synth.PLAN_DAY, source="demo")})
    krx.save_calendar(os.path.join(folder, "trader-kr", "cache", "calendar.json"), cal)
    krx.write_json(os.path.join(folder, "book.json"), BOOK)
    return out


def child_env(folder):
    """스크립트가 실제 키를 찾지 못하게: 키 환경변수를 지우고 홈 폴더를 데모 폴더로 바꾼다."""
    env = dict(os.environ)
    for k in KEY_ENV:
        env.pop(k, None)
    env["HOME"] = env["USERPROFILE"] = os.path.abspath(folder)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run(folder, script, args, show, expect=0):
    path = os.path.join(ROOT, script)
    t0 = time.time()
    p = subprocess.run([sys.executable, "-X", "utf8", path] + args, cwd=folder, env=child_env(folder),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode("utf-8", "replace").replace("\r\n", "\n").rstrip()
    shown = " ".join('"%s"' % x if " " in x else x for x in args)
    show("$ python %s %s" % (script.replace(os.sep, "/"), shown))
    if text:
        show(text)
    show("(%.1f초, 종료 코드 %d)" % (time.time() - t0, p.returncode))
    if p.returncode != expect:
        raise DemoError("%s 가 종료 코드 %d 로 끝났습니다 (예상 %d)" % (script, p.returncode, expect))
    return text


def read(folder, name):
    with open(os.path.join(folder, "trader-kr", name), encoding="utf-8") as fh:
        return json.load(fh)


# --en: 단계마다 영어 요약 몇 줄. 스크립트가 쓴 파일의 값만 옮기고 판단을 새로 만들지 않는다.
EN_INTRO = ("Offline demo on three synthetic stocks (made-up prices, not market data). No network, no API keys. "
            "Each step runs the script Claude runs for that skill. The scripts print Korean; the EN lines "
            "summarize each step from the files it wrote.")
EN_OUTRO = ("All eight steps and the one-card view ran. trader-kr/report.en.html shows the same results as charts, "
            "trader-kr/lab.en.html the lab and the forward test. "
            "No order was sent. Orders exist only in /trader-kr-broker: "
            "a Korea Investment & Securities paper account, after a risk-check PASS, your \"yes\" in chat and a "
            "tool approval.")
STOP_RULES_EN = {"or_mid": "opening-range midpoint", "or_low": "opening-range low"}
REASONS_EN = {"target": "target", "stop": "stop", "flat": "flat-by time", "manual": "by hand"}


def won(x):
    return format(int(round(float(x))), ",")


def pct(x, digits=1):
    return "%.*f%%" % (digits, 100.0 * x)


def en_wrap(text, width=100):
    return textwrap.wrap(text, width, initial_indent="EN: ", subsequent_indent="    ",
                         break_on_hyphens=False, break_long_words=False) or ["EN:"]


def block_lengths_en(rw, sp, mc):
    """실험실 6~8번을 덩어리 평균 길이만 바꿔 다시 낸 요약 (lab.json 의 by_block) 한 문장. 세 검정 모두 모든 길이를
    계산했을 때만 쓴다."""
    bb = [rw.get("by_block") or [], sp.get("by_block") or [], mc.get("by_block") or []]
    keys = ("passed", "reject", "no_trade_in")
    if not all(bb) or any(r.get(k) is None for k, rows in zip(keys, bb) for r in rows):
        return ""
    ns = ["%d" % r["block"] for r in bb[0]]
    lens = ", ".join(ns[:-1]) + " and " + ns[-1]
    passed = {tuple(sorted(r["passed"])) for r in bb[0]}
    if len(passed) > 1:
        a = "the rules that pass the Romano-Wolf test change"
    elif not bb[0][0]["passed"]:
        a = "no rule passes the Romano-Wolf test at any length"
    else:
        a = "the same rules pass the Romano-Wolf test"
    rej = {r["reject"] for r in bb[1]}
    b = ("whether some rule can be shown to beat not trading changes" if len(rej) > 1 else
         "some rule can be shown to beat not trading at every length" if rej == {True} else
         "no rule can be shown to beat not trading at any length")
    ins = {r["no_trade_in"] for r in bb[2]}
    sizes = ["%d" % r["size"] for r in bb[2]]
    c = ("whether not trading is in the set changes" if len(ins) > 1 else
         "not trading stays %s the set (%s candidates in it)" % ("in" if ins == {True} else "out of",
                                                                  ", ".join(sizes[:-1]) + " and " + sizes[-1]))
    return (" Rerun with average blocks of %s sessions (%g above; standard errors recomputed for each length): %s, %s, "
            "and %s." % (lens, round(1 / rw["q"], 2), a, b, c))


def planted_en(pl):
    """심은 우위 잡아내기 (lab.json 의 planted) 한두 문장."""
    i = next((i for i, e in enumerate(pl.get("edges") or []) if abs(e - 0.2) < 1e-9), None)
    if i is None or not pl.get("lengths"):
        return ""
    n = float(pl["reps"])
    def share(j):
        return " and ".join("%.0f%% (%d sessions)" % (100 * x["rows"][j]["rw"] / n, x["sessions"]) for x in pl["lengths"])
    return (" To see whether the lab would notice a real edge, every rule's average was set to zero and %+.1fR a trade was "
            "added to one group of rules at a time (%d samples for each length): the Romano-Wolf test found it in %s. With "
            "nothing added, some rule still passed in %s; the target is at most %.0f%%." % (
                pl["edges"][i], pl["reps"], share(i), share(0), 100 * pl["level"]))


def en_summary(folder, key):
    """한 단계의 영어 요약 (문장 하나). key 는 scanner, entry, exit, timemachine, budget, risk, journal, lab, forward,
    today."""
    if key == "scanner":
        w = read(folder, "watchlist.json")
        hits = w["hits"]
        text = "Scanner: %d of %d synthetic stocks closed a 5-minute bar above the %d-minute opening range by %s." % (
            len(hits), w["scanned"], w["or_minutes"], w["as_of"][-5:])
        for h in hits:
            text += " %s at %s (range %s to %s)." % (h["symbol"], won(h["price"]), won(h["or_low"]), won(h["or_high"]))
        return text + " A list of charts that match a rule, not a list of stocks to buy."
    if key == "entry":
        e = read(folder, "entry.json")
        if e["status"] != "triggered":
            return "Entry timer: no signal yet (status %s). No order was placed." % e["status"]
        return ("Entry timer: signal at %s, %s. The %s bar closed above the range high %s. No order was placed."
                % (e["time"], won(e["price"]), e["bar_start"], won(e["level"])))
    if key == "exit":
        p = read(folder, "plan.json")
        return ("Exit plan, made before buying: stop %s (%s), target %s (%gR), out by %s win or lose. Risk %s won "
                "a share; reward:risk %.2f, or %.2f after the %.3f%% commission and the %.2f%% sell tax."
                % (won(p["stop"]), STOP_RULES_EN.get(p["stop_rule"], p["stop_rule"]), won(p["target"]),
                   p["target_r"], p["flat_by"], won(p["risk_per_share"]), p["reward_risk"], p["reward_risk_net"],
                   100 * p["commission_rate"], 100 * p["sell_tax_rate"]))
    if key == "timemachine":
        t = read(folder, "timemachine.json")
        mc, hist = t["mc"], t["history"]
        touched = mc["p_target"] + mc["p_stop"]
        text = ("Time machine: the rest of the day (%d five-minute bars to %s) replayed %s times, each bar drawn "
                "from the same time of day in the last %d sessions. Target first %s, stop first %s, neither %s. "
                "Average R after costs %+.3f." % (mc["bars_left"], mc["until"], format(mc["replays"], ","),
                                                  mc["pool_sessions"], pct(mc["p_target"]), pct(mc["p_stop"]),
                                                  pct(mc["p_neither"]), mc["avg_R_net"]))
        if touched:
            text += (" At %gR the target has to come first in %s of the replays that touch either side to break "
                     "even; here it is %s." % (mc["r_at_target"], pct(hist["break_even_share"], 0),
                                               pct(mc["p_target"] / touched, 0)))
        text += (" The same rule on the past %d sessions: %d signals, %d targets, %d stops."
                 % (hist["sessions"], hist["triggered"], hist["target"], hist["stop"]))
        return text
    if key == "budget":
        o = read(folder, "orders.json")["orders"][0]
        cfg = read(folder, "config.json")
        return ("Position size: %d shares (%s won at %s). The most one trade may lose is %s won, fees, tax and "
                "the order book included; at the stop this one would lose about %s won. A proposal only: "
                "nothing was sent." % (o["qty"], won(o["qty"] * o["plan"]["entry"]), won(o["plan"]["entry"]),
                                       won(cfg["max_loss_per_trade_krw"]), won(o["plan"]["max_loss"])))
    if key == "risk":
        r = read(folder, os.path.join("state", "risk.json"))
        cfg = read(folder, "config.json")
        x = r["results"][0]
        text = ("Risk check: %s. It checks the stock's status (exchange warnings, volatility interruptions, halts), "
                "the entry window (%s to %s), the per-trade and daily limits and whether costs eat too much of "
                "the risk. Loss at the stop %s won against a %s won limit."
                % (x["verdict"], cfg["no_entries_before"], cfg["no_entries_after"], won(x["max_loss"]),
                   won(cfg["max_loss_per_trade_krw"])))
        return text + (" A PASS is not an order: a buy still needs your \"yes\" in chat and Claude Code's approval "
                       "card, and only the paper-trading broker sends it.")
    if key == "journal":
        with open(os.path.join(folder, "trader-kr", "journal.jsonl"), encoding="utf-8") as fh:
            j = json.loads([x for x in fh if x.strip()][-1])
        return ("Journal: bought at %s (%s; the plan said %s), sold at %s at %s (%s). The report counts late "
                "entries, stops not honored, missed flat-by times and what the costs took. One trade, won or lost, "
                "says nothing about whether the rule is good."
                % (won(j["entry_price"]), j["entry_time"], won(j["plan_entry"]), won(j["exit_price"]),
                   j["exit_time"], REASONS_EN.get(j["reason"], j["reason"])))
    if key == "lab":
        L = read(folder, "lab.json")
        o, s = L["oos"], L["settings"]
        pos = sum(1 for r in L["table"] if (r["avg_R_net"] or 0) > 0)
        sig = sum(1 for r in L["table"] if r["p_holm"] < 0.05)
        text = ("Strategy lab: %d opening-range rules on %d stocks and %d sessions. Each round picks the best rule "
                "on %d sessions and scores it on the next %d." % (L["rules"], len(L["symbols"]), L["sessions"],
                                                                  s["train"], s["test"]))
        if o["trades"]:
            text += " Out of sample: %d trades, average R after costs %+.3f" % (o["trades"], o["avg_R_net"])
            text += (" (95%% CI %+.3f to %+.3f)." % tuple(o["ci"])) if o["ci"] else "."
        traded = sum(1 for r in L["table"] if r["trades"])
        if traded < L["rules"]:
            text += (" Over the whole period, %d of the %d rules traded at all (the other %d never triggered); "
                     "positive average after costs: %d of %d; significant after the Holm correction: %d."
                     % (traded, L["rules"], L["rules"] - traded, pos, traded, sig))
        else:
            text += (" Over the whole period, rules with a positive average after costs: %d of %d; significant after the "
                     "Holm correction: %d." % (pos, L["rules"], sig))
        if pos == 0 and sig == 0:
            text += " The prices are a seeded random walk, so this is the right answer: nothing is left after costs."
        pb = L.get("pbo") or {}
        if pb.get("pbo") is not None:
            text += (" Probability of backtest overfitting (CSCV, %s splits): the rule picked on one half ranked at or "
                     "below the middle on the other half in %s of them, and lost money there in %s."
                     % (format(pb["counted"], ","), pct(pb["pbo"], 0), pct(pb["loss_share"], 0)))
            if pb["loss_share"] >= 0.5:
                text += " Ranking above the middle is not the same as making money."
        ds = L.get("dsr") or {}
        if ds.get("dsr") is not None:
            text += (" Deflated Sharpe ratio: the best of %d rules had a Sharpe of %+.3f per session, against %+.3f "
                     "expected from the best of %d independent rules with no skill; the chance its true Sharpe is above zero is %s."
                     % (ds["rules_with_sharpe"], ds["best_sharpe"], ds["sr0"], ds["rules_with_sharpe"],
                        pct(ds["dsr"], 1)))
            if "mintrl_zero" in ds:
                text += ((" No track record length would show that at 95% with this Sharpe (minimum track record "
                          "length).") if ds["mintrl_zero"] is None else
                         (" At today's Sharpe, skewness and kurtosis, showing that at 95%% would take %s sessions "
                          "(minimum track record length)."
                          % format(ds["mintrl_zero"], ",")))
        rw = L.get("rw") or {}
        if rw.get("rows"):
            text += (" Testing the %d rules together (Romano-Wolf stepdown, sessions redrawn in blocks %s times): %s can be shown "
                     "to have an average above zero once the number of rules is allowed for." % (
                         rw["tested"], format(rw["boot"], ","), "none" if not rw["rejected"] else rw["rejected"]))
        sp = L.get("spa") or {}
        if sp.get("rows"):
            text += (" Hansen's test for superior predictive ability (sessions redrawn in blocks %s times): %s." % (
                format(sp["boot"], ","), "some rule can be shown to beat not trading at the 5%% level (p %.3f)" % sp["p"]["consistent"] if sp["reject"]
                else "no rule can be shown to beat not trading"))
        mc = L.get("mcs") or {}
        if mc.get("rows"):
            text += (" Model confidence set (%s, the rules plus not trading): %s." % (pct(1 - mc["level"], 0), (
                "the set holds not trading and %d rules; the other %d rules can be shown to be worse than the best" % (
                    mc["rules_in"], mc["tested"] - mc["rules_in"])) if mc["no_trade_in"] else (
                "the set holds %d rules; not trading and %d rules are out of it, so they can be shown to be worse than "
                "the best" % (mc["rules_in"], mc["tested"] - mc["rules_in"]))))
        text += block_lengths_en(rw, sp, mc)
        hc = L.get("haircut") or {}
        if hc.get("rows"):
            b = hc["best"]
            text += (" Sharpe ratio haircut for the %d rules tried%s (Harvey and Liu): %s." % (hc["tested"], (
                " (%d rules with no trades left out)" % (hc["rules"] - hc["tested"])) if hc["rules"] > hc["tested"] else "", (
                "the highest annualized Sharpe ratio, %+.2f, falls to %+.2f under BHY (%.0f%% cut)" % (
                    b["sharpe_year"], b["hsr_year_bhy"], 100 * b["cut_bhy"])) if b["sharpe"] > 0 else
                "no rule has a Sharpe ratio above zero, so there is nothing to cut"))
        return text + planted_en(L.get("planted") or {})
    if key == "forward":
        F = read(folder, os.path.join("forward", FORWARD + ".json"))
        rule = htmlreport.rule_text(read(folder, os.path.join("forward", FORWARD + ".lock.json"))["variant"])
        st, j = F["stats"], F["stats"].get("judged")
        span = ("%s to %s" % tuple(F["dates"])) if F.get("dates") else "none yet"
        text = ("Forward test: round 1 of the lab picked %s from data up to %s. The demo locks that rule the same "
                "evening and applies it only to later sessions (%s): %d trades." % (rule, F["after"], span, st["trades"]))
        if j:
            text += (" The verdict uses the first %d trades only (fixed at the lock): average R after costs %+.3f, "
                     "95%% CI %+.3f to %+.3f, so it %s." % (j["trades"], j["avg_R_net"], j["ci"][0], j["ci"][1],
                                                           "passed" if F["verdict"] == "PASS" else "did not pass"))
        else:
            text += " The verdict waits until %d trades are in (the count was fixed at the lock)." % F["judge_trades"]
        return text
    if key == "today":
        T = read(folder, "today.json")
        cs = T["candidates"]
        text = ("One card: the same data at %s, as when you ask Claude \"오늘 장 봐 줘\" (how does the market look "
                "today?). %d candidate%s." % (T["now"][-8:-3], len(cs), "" if len(cs) == 1 else "s"))
        for c in cs:
            p, z, m = c.get("plan") or {}, c.get("size") or {}, c.get("sim") or {}
            text += " %s %s" % (c["symbol"], c["verdict"])
            if p and z:
                text += ": %d shares, stop %s / target %s, out by %s" % (z["qty"], won(p["stop"]), won(p["target"]),
                                                                        p["flat_by"])
            if m.get("target_share") is not None:
                text += "; of the replays that touched either side, %s hit the target first (break-even %s)" % (
                    pct(m["target_share"], 0), pct(m["break_even"], 0))
            text += "."
        return text + " No order was sent."
    raise ValueError(key)


EXAMPLE_JOURNAL = "journal-example.jsonl"


def example_journal(folder, seed=5):
    """그림 화면의 일지 추이용 예시 일지 (합성). 4단계 타임머신이 같은 규칙을 지난 거래일에 다시 적용한 거래를
    거래 하나씩 일지 줄로 옮기고, 늦은 진입 6건, 손절 어김 2건, 청산 시각 넘김 1건을 일부러 섞는다.
    실제 거래가 아니며, 7단계의 일지(journal.jsonl)와 섞지 않는다."""
    cfg = krx.read_config(os.path.join(folder, "trader-kr", "config.json"))
    hist = read(folder, "timemachine.json").get("history") or {}
    trades = hist.get("trades") or []
    if not trades:
        return None
    cr, tr = float(cfg["commission_rate"]), float(cfg["sell_tax_rate"])
    limit = float(cfg["max_loss_per_trade_krw"])
    rng = random.Random(seed)
    idx = list(range(len(trades)))
    late = set(rng.sample(idx, min(6, len(idx))))
    stops = [i for i in idx if trades[i]["outcome"] == "stop" and i not in late]
    ignored = set(rng.sample(stops, min(2, len(stops))))
    closes = [i for i in idx if trades[i]["outcome"] not in ("stop", "target") and i not in late]
    overtime = set(closes[:1])
    rows = []
    for i, t in enumerate(trades):
        entry, stop, target = float(t["entry"]), float(t["stop"]), t.get("target")
        risk = entry - stop
        qty = int(limit // risk)
        while qty > 0 and qty * risk + krx.trade_costs(entry, stop, qty, cr, tr)["total"] > limit:
            qty -= 1
        if t["outcome"] == "target":
            exitp, reason = float(target), "target"
        elif t["outcome"] == "stop":
            exitp, reason = stop, "stop"
        else:
            exitp, reason = float(krx.round_tick(entry + float(t["R"]) * risk)), "flat"
        row = {"id": "%s-SYN001-1" % t["date"].replace("-", ""), "symbol": "SYN001", "name": "합성종목", "date": t["date"],
               "setup": "시가 범위 돌파", "signal_time": t["time"], "entry_time": t["time"], "entry_price": entry,
               "plan_entry": entry, "qty": qty, "stop": stop, "target": target, "flat_by": "15:15",
               "exit_price": exitp, "exit_time": "15:15" if reason == "flat" else None, "exit_date": t["date"],
               "reason": reason, "example": True}
        if i in late:                       # 신호 20분 뒤, 두 호가 비싸게
            h, m = divmod(krx.minutes_of(krx.parse_hhmm(t["time"], "time")) + 20, 60)
            row["entry_time"] = "%02d:%02d" % (h, m)
            row["entry_price"] = entry + 2 * krx.tick_size(entry)
        if i in ignored:                    # 손절가에서 나오지 않고 여섯 호가 아래에서 직접 판 경우
            row["exit_price"] = stop - 6 * krx.tick_size(stop)
            row["reason"] = "manual"
        if i in overtime:
            row["exit_time"] = "15:24"
        rows.append(row)
    path = os.path.join(folder, "trader-kr", EXAMPLE_JOURNAL)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def demo(folder, replays, show, en=False, planted=PLANTED):
    show("합성 자료로 8단계를 돌립니다. 실제 시세가 아니고, 네트워크와 실제 키를 쓰지 않습니다.")
    if en:
        for line in en_wrap(EN_INTRO):
            show(line)
    show("폴더: %s" % os.path.abspath(folder))
    ch = prepare(folder)
    syn = ch["SYN001"]
    steps = []

    def step(n, title, skill):
        show("")
        show("== %d/8 %s (/%s) ==" % (n, title, skill))
        steps.append((n, title))

    def gloss(key):
        if en:
            for line in en_wrap(en_summary(folder, key)):
                show(line)

    step(1, "스캐너: 10:15 에 시가 범위를 넘은 종목", "trader-kr-scanner")
    run(folder, "trader-kr-scanner/scan.py", ["orb", "--offline", "bars", "--now", SIGNAL], show)
    hits = [h["symbol"] for h in read(folder, "watchlist.json")["hits"]]
    if "SYN001" not in hits:
        raise DemoError("스캐너가 SYN001 을 찾지 못했습니다 (%s)" % hits)
    gloss("scanner")

    step(2, "진입 타이머: 신호 확인", "trader-kr-entry")
    run(folder, "trader-kr-entry/entry.py", ["check", "SYN001", "--offline", "bars", "--now", SIGNAL, "--write"], show)
    gloss("entry")

    step(3, "청산 계획: 손절가, 목표가, 청산 시각", "trader-kr-exit")
    run(folder, "trader-kr-exit/exit.py", ["plan", "--no-network", "--now", NOW,
                                           "--prev-close", str(prev_close(syn)), "--write"], show)
    plan = read(folder, "plan.json")
    gloss("exit")

    step(4, "타임머신: 남은 장을 %s번 다시 돌리기" % format(replays, ","), "trader-kr-timemachine")
    run(folder, "trader-kr-timemachine/timemachine.py", ["run", "--offline", "bars/SYN001.json", "--now", NOW,
                                                         "--replays", str(replays), "--write"], show)
    gloss("timemachine")

    last = price_at(syn, BUY)
    krx.write_json(os.path.join(folder, "status.json"), status_doc(syn, last))
    step(5, "수량 계산: 최대 손실과 호가창 비용", "trader-kr-budget")
    run(folder, "trader-kr-budget/size.py", ["--no-network", "--price", str(last), "--book", "book.json",
                                             "--now", NOW, "--write"], show)
    order = read(folder, "orders.json")["orders"][0]
    gloss("budget")

    step(6, "위험 점검: 종목 상태, 시간, 한도", "trader-kr-risk")
    run(folder, "trader-kr-risk/check.py", ["--no-network", "--status", "status.json", "--now", NOW], show)
    gloss("risk")

    step(7, "거래 일지: 산 것과 판 것을 계획과 비교", "trader-kr-journal")
    fill = liquidity.buy_cost(BOOK, int(order["qty"]))["avg"]
    run(folder, "trader-kr-journal/journal.py", ["open", "--entry-price", "%g" % fill, "--entry-time", BUY,
                                                 "--now", NOW], show)
    price, at, reason = what_happened(syn, plan, BUY)
    show("(합성 자료의 그날 나머지 봉에서 %s 에 %s: %s원)" % (
        at, {"stop": "손절가에 닿음", "target": "목표가에 닿음", "flat": "청산 시각"}[reason], format(int(price), ",")))
    run(folder, "trader-kr-journal/journal.py", ["close", "last", "--exit-price", "%g" % price, "--exit-time", at,
                                                 "--reason", reason, "--now", DAY + " " + at], show)
    run(folder, "trader-kr-journal/journal.py", ["report"], show)
    show("(한 건이 %s 것은 규칙이 좋은지 나쁜지 말해 주지 않습니다. 4단계 타임머신과 8단계 실험실이 여러 거래일로 따집니다.)"
         % ("이긴" if price > fill else "진"))
    gloss("journal")

    step(8, "전략 검증 실험실: 48개 규칙을 앞에서 고르고 뒤에서 확인", "trader-kr-lab")
    run(folder, "trader-kr-lab/lab.py", ["run", "--symbols", "SYN001,SYN002", "--offline", "bars", "--sessions", "62",
                                         "--train", "30", "--test", "10", "--min-trades", "10",
                                         "--planted", str(planted), "--now", LAB_NOW, "--write"], show)
    gloss("lab")
    # 미래 검증: 결과를 보고 고르지 않도록, 1회차가 학습 기간 끝까지 고른 규칙을 그날 장 마감 뒤 잠근다
    lab = read(folder, "lab.json")
    fold = next((f for f in lab["folds"] if f.get("rule")), None)
    if fold is None:
        raise DemoError("실험실이 규칙을 하나도 고르지 않아 미래 검증을 잠그지 못했습니다")
    show("(미래 검증: 1회차가 %s 까지의 자료로 고른 규칙을 그날 16:00 에 잠갔다고 치고, 그 뒤 거래일에만 같은 규칙을 "
         "적용합니다. 데모는 시각을 정해 돌립니다. 판정은 처음 30건으로 한 번만 합니다.)" % fold["train"][1])
    run(folder, "trader-kr-lab/lab.py", ["forward", "lock", "--rule", fold["rule"], "--symbols", ",".join(lab["symbols"]),
                                         "--name", FORWARD, "--judge-trades", "30",
                                         "--now", fold["train"][1] + " 16:00"], show)
    run(folder, "trader-kr-lab/lab.py", ["forward", "update", "--name", FORWARD, "--offline", "bars",
                                         "--now", LAB_NOW], show)
    gloss("forward")

    show("")
    show("== 한 번에: 같은 자료, 10:15:30 에 \"오늘 장 봐 줘\" (/trader-kr-today) ==")
    run(folder, "trader-kr-today/today.py", ["--offline", "bars", "--status", "status.json", "--now", NOW,
                                             "--replays", str(min(replays, 2000))], show)
    gloss("today")

    example_journal(folder)
    html_path = htmlreport.write(os.path.join(folder, "trader-kr", "report.html"), htmlreport.demo_page(folder))
    lab_path = htmlreport.write(os.path.join(folder, "trader-kr", "lab.html"), htmlreport.demo_lab_page(folder))
    if en:                                  # 영어판 위치는 EN_OUTRO 가 말한다
        htmlreport.write(os.path.join(folder, "trader-kr", "report.en.html"),
                         htmlreport.english(htmlreport.demo_page, folder))
        htmlreport.write(os.path.join(folder, "trader-kr", "lab.en.html"),
                         htmlreport.english(htmlreport.demo_lab_page, folder))

    show("")
    show("8단계와 한 번에 보기를 모두 돌렸습니다. 만든 파일: %s" % os.path.join(os.path.abspath(folder), "trader-kr"))
    show("그림으로 보기: %s (브라우저로 여세요)" % os.path.abspath(html_path))
    show("실험실·미래 검증 그림: %s" % os.path.abspath(lab_path))
    show("주문은 보내지 않았습니다. 주문은 /trader-kr-broker 가 한국투자증권 모의투자 계좌로만, 세 겹 승인 뒤에 냅니다.")
    show("실제 시세로 돌리려면: python krcommon/keys.py toss, python krcommon/doctor.py 뒤에 Claude 에게 스킬을 부탁합니다.")
    if en:
        for line in en_wrap(EN_OUTRO):
            show(line)
    return steps


def main(argv=None):
    krx.utf8_stdio()
    ap = argparse.ArgumentParser(description="키 없이 합성 자료로 8단계를 돌려 본다 (네트워크 안 씀).")
    ap.add_argument("--dir", default="trader-kr-demo", help="데모 파일을 만들 폴더 (기본 trader-kr-demo)")
    ap.add_argument("--replays", type=int, default=10000, help="타임머신 재생 횟수 (기본 10,000)")
    ap.add_argument("--planted", type=int, default=PLANTED,
                    help="실험실이 우위를 심어 시험하는 횟수, 12 이상 (기본 %d, 0 이면 건너뜀)" % PLANTED)
    ap.add_argument("--en", action="store_true",
                    help="단계마다 영어 요약을 붙인다 (English summary lines after each step)")
    a = ap.parse_args(argv)

    def show(text):
        print(text, flush=True)

    try:
        demo(a.dir, a.replays, show, en=a.en, planted=a.planted)
    except DemoError as e:
        print("demo.py: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
