"""실험실 결과 (lab.json) 를 질문 하나에 한 줄로 줄인 표. lab.py run 의 끝, 그림 화면, 데모의 영어 요약, 본인 CSV 검정 (csvcheck.py) 이 함께 쓴다.

값은 모두 lab.json 에 있는 것을 옮기고 (개수만 센다), 답을 가르는 기준은 각 풀이 (lab.py 의 *_lines) 와 같다.
판정 문장은 앞의 두 줄 (시험 기간 성적, 전 기간 표) 로 만들고 나머지는 참고다. 몇 개를 통과했는지는 세지 않는다: 줄마다
묻는 것이 달라 더하면 뜻이 없다.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from krcommon import krx  # noqa: E402

PBO_USUAL = 0.05        # PBO 논문이 흔한 기준으로 든 값 (lab.py 4번 풀이와 같음)
SHOW_EDGE = 0.2         # 10번에서 예로 드는 우위 (lab.py PLANT_SHOW 와 같음)
OFTEN = 0.8             # 열 번에 여덟 번 (lab.py PLANT_SHARE 와 같음)

TITLE = ("한눈에 보기 ([ ] 는 위 풀이의 번호. 판정 문장은 앞의 두 줄로 만들고 나머지는 참고)",
         "At a glance (the verdict uses the first two lines; the rest is for reference)")
# 줄마다 쓴 방법의 이름 (그림 화면이 질문 밑에 적는다)
METHOD = {"oos": ("워크포워드", "Walk-forward"), "table": ("홀름 보정", "Holm correction"), "costs": ("비용 전후", "Before and after costs"),
          "pbo": ("PBO, CSCV", "PBO, CSCV"), "dsr": ("DSR", "Deflated Sharpe ratio"), "rw": ("Romano-Wolf", "Romano-Wolf"),
          "spa": ("Hansen SPA", "Hansen SPA"), "mcs": ("MCS", "Model confidence set"), "haircut": ("Harvey-Liu 샤프 깎기", "Harvey-Liu haircut"),
          "planted": ("심은 우위 잡아내기", "Planted edge")}


def pct(x):
    return krx.pct_str(x, 0)


def rows(lab, en=False):
    """[{key, no, q, a, n, found}]. no: 풀이 번호, q: 질문, a: 답, n: 근거 숫자, found: 우위 쪽 답인가 (어느 쪽도 아니면 None).
    lab 에 없는 항목 (그 검정이 생기기 전의 lab.json) 은 줄을 만들지 않는다."""
    t = (lambda ko, e: e) if en else (lambda ko, e: ko)
    unknown = t("말할 수 없음", "cannot say")
    out = []

    def add(key, no, q, a, n, found=False):
        out.append({"key": key, "no": no, "q": q, "a": a, "n": n, "found": found})

    def skipped(key, no, q):
        add(key, no, q, t("계산 안 함", "not computed"), t("거래일이나 거래가 모자람", "too few sessions or trades"), None)

    o = lab.get("oos") or {}
    q = t("고른 규칙이 그 뒤에도 비용 내고 벌었나", "Did the picked rules make money later?")
    if not o.get("trades"):
        add("oos", 2, q, t("거래 없음", "no trades"), t("시험 기간 거래 0건", "0 trades in the test periods"), None)
    else:
        lo, hi = o["ci"] if o.get("ci") else (None, None)
        a = unknown if lo is None or lo <= 0 <= hi else t("벌었음", "yes") if lo > 0 else t("잃었음", "no, they lost")
        ci = t(" (95%% 구간 %+.3f ~ %+.3f)", " (95%% CI %+.3f to %+.3f)") % (lo, hi) if lo is not None else ""
        add("oos", 2, q, a, t("평균 %+.3fR%s, %d건", "%+.3fR%s") % ((o["avg_R_net"], ci) + (() if en else (o["trades"],))),
            lo is not None and lo > 0)

    tab = lab.get("table") or []
    traded = [r for r in tab if r.get("trades")]
    pos = sum(1 for r in traded if (r.get("avg_R_net") or 0) > 0)
    sig = sum(1 for r in traded if r.get("p_holm") is not None and r["p_holm"] < 0.05)
    add("table", 1, t("전 기간 평균이 0 보다 큰 규칙이 있나", "Is any rule above zero overall?"),
        t("거래 없음", "no trades") if not traded else t("없음", "none") if not pos else
        t("%d개, 우연일 수 있음", "%d, maybe luck") % pos if not sig else t("%d개", "%d") % pos,
        t("규칙 %d개 중 %d개 (홀름 보정 뒤 %d개)", "%d rules: %d above, %d after Holm") % (len(traded), pos, sig),
        sig > 0 if traded else None)

    c = lab.get("costs") or {}
    if c.get("avg_R") is not None:
        share = c.get("cost_share_of_gross")
        add("costs", 3, t("비용이 얼마나 가져갔나", "How much did costs take?"),
            t("이익의 %s", "%s of the gains") % pct(share) if share else "-",
            t("비용 전 %+.3fR, 비용 뒤 %+.3fR", "%+.3fR before, %+.3fR after") % (c["avg_R"], c["avg_R_net"]), None)

    if "pbo" in lab:
        p, q = lab["pbo"], t("반쪽에서 고른 규칙이 나머지에서도 벌었나", "Did one half's pick earn on the other?")
        if not p or p.get("pbo") is None:
            skipped("pbo", 4, q)
        else:
            lost, good = p["loss_share"] >= 0.5, p["pbo"] <= PBO_USUAL
            add("pbo", 4, q, t("절반 이상 잃음", "half or more lost") if lost else t("절반 넘게 벌었음", "more than half") if good else unknown,
                t("잃은 비율 %s, 중간 이하 (PBO) %s", "lost in %s, PBO %s") % (pct(p["loss_share"]), pct(p["pbo"])),
                good and not lost)

    if "dsr" in lab:
        d, q = lab["dsr"], t("고른 운을 빼도 가장 높은 샤프가 남나", "Is the best Sharpe more than luck?")
        if not d or d.get("dsr") is None:
            skipped("dsr", 5, q)
        else:
            under = d["best_sharpe"] <= 0
            add("dsr", 5, q, t("처음부터 0 이하", "zero or below") if under else t("남음", "yes") if d["dsr"] >= d["level"] else unknown,
                t("참 샤프가 0 보다 클 확률 %s (기준 %s)", "chance above 0 is %s, needs %s") % (
                    krx.pct_str(d["dsr"], 1), pct(d["level"])), not under and d["dsr"] >= d["level"])

    if "rw" in lab:
        r = lab["rw"]
        if not r or not r.get("rows"):
            skipped("rw", 6, t("함께 검정해도 통과하는 규칙이 있나", "Does any rule pass a joint test?"))
        else:
            add("rw", 6, t("%d개를 함께 검정해도 통과하는 규칙이 있나" % r["tested"], "Does any rule pass a joint test?"),
                t("%d개", "%d") % r["rejected"] if r["rejected"] else t("없음", "none"),
                t("가장 큰 t %+.2f", "largest t %+.2f") % r["rows"][0]["t"] + (
                    t(", 문턱 %+.2f", ", cut-off %+.2f") % r["d1"] if r.get("d1") is not None else ""), r["rejected"] > 0)

    if "spa" in lab:
        s, q = lab["spa"], t("매매 안 함보다 나은 규칙이 하나라도 있나", "Does any rule beat not trading?")
        if not s or not s.get("rows"):
            skipped("spa", 7, q)
        else:
            add("spa", 7, q, t("있음", "yes") if s["reject"] else unknown,
                t("p %.3f (%s 이하면 있음)", "p %.3f, needs %s or less") % (s["p"]["consistent"], pct(s["level"])), bool(s["reject"]))

    if "mcs" in lab:
        m, q = lab["mcs"], t("매매 안 함이 최고 후보에서 빠지나", "Is not trading ruled out as the best?")
        if not m or not m.get("rows"):
            skipped("mcs", 8, q)
        else:
            add("mcs", 8, q, t("안 빠짐", "no") if m["no_trade_in"] else t("빠짐", "yes"),
                t("후보로 남은 규칙 %d개 (%d개 중)", "%d of %d rules also still in") % (m["rules_in"], m["tested"])
                if m["no_trade_in"] else t("후보로 남은 규칙 %d개 (%d개 중)", "%d of %d rules still in") % (m["rules_in"], m["tested"]),
                not m["no_trade_in"])

    if "haircut" in lab:
        h = lab["haircut"]
        q = t("시험 횟수를 감안하면 샤프가 얼마나 깎이나", "How much do all the tries cut Sharpe?")
        if not h or not h.get("best"):
            skipped("haircut", 9, q)
        elif h["best"]["sharpe"] <= 0:
            add("haircut", 9, q, t("깎을 것 없음", "nothing to cut"),
                t("가장 높은 샤프가 0 이하 (연 %+.2f)", "best Sharpe a year is %+.2f") % h["best"]["sharpe_year"], None)
        else:
            b = h["best"]
            add("haircut", 9, q, t("%s 깎임", "%s off") % pct(b["cut_holm"]),
                t("연 %+.2f -> %+.2f (홀름)", "%+.2f to %+.2f a year (Holm)") % (b["sharpe_year"], b["hsr_year_holm"]), None)

    pl = lab.get("planted")
    i = next((i for i, e in enumerate((pl or {}).get("edges") or []) if abs(e - SHOW_EDGE) < 1e-9), None)
    q = t("거래당 %+.1fR 우위가 있었다면 알아봤을까", "Would a real %+.1fR edge be noticed?") % SHOW_EDGE
    if i is not None and pl.get("lengths"):
        got = [(x["sessions"], x["rows"][i]["rw"] / float(pl["reps"])) for x in pl["lengths"]]
        now = next((v for T, v in got if T == pl.get("base_sessions")), got[0][1])      # 답은 지금 거래일 수로
        add("planted", 10, q, t("대개 알아봄", "mostly yes") if now >= OFTEN else t("놓칠 때도 많음", "often missed") if now >= 0.5
            else t("대개 놓침", "mostly missed"),
            ", ".join(t("%d 거래일 %s", "%d sessions %s") % (T, pct(v)) for T, v in got), None)
    elif "planted" in lab:
        skipped("planted", 10, q)
    elif lab.get("rw"):
        add("planted", 10, q, t("시험 안 함", "not tested"), t("--planted 를 붙이면 냄", "add --planted to test it"), None)
    return out


def lines(lab, en=False):
    """터미널에 찍을 줄. 한글은 두 칸으로 세어 맞춘다."""
    return table_lines(rows(lab, en), (lambda r: "    ") if en else (lambda r: "%4s " % ("[%d]" % r["no"])))


def table_lines(rs, pre):
    """줄들을 칸을 맞춰 글로. pre(줄) 은 맨 앞에 붙일 글."""
    if not rs:
        return []
    wq, wa = (max(krx.text_width(r[k]) for r in rs) for k in ("q", "a"))
    return [pre(r) + krx.pad(r["q"], wq) + "  " + krx.pad(r["a"], wa) + "  " + r["n"] for r in rs]
