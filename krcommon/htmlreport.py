#!/usr/bin/env python3
"""결과를 그림이 든 HTML 한 장으로 만든다 (오늘 장 한 번에, 데모).

    python krcommon/htmlreport.py                 # trader-kr/today.json 으로 trader-kr/today/report.html
    python krcommon/htmlreport.py --open          # 만든 뒤 기본 브라우저로 연다
    python krcommon/htmlreport.py files --plan trader-kr/plan.json --orders trader-kr/orders.json \\
        --risk trader-kr/state/risk.json --timemachine trader-kr/timemachine.json \\
        --journal trader-kr/journal.jsonl --lab trader-kr/lab.json --out trader-kr/report.html
    python krcommon/htmlreport.py site --demo trader-kr-demo --out _site --repo https://github.com/OWNER/REPO
                                                  # 데모 폴더로 공개용 쪽 두 개 (index.html, today.html)

숫자는 각 스킬이 남긴 JSON 에서만 읽고 새로 판단하지 않는다. 판정 문장도 그 파일의 것을 그대로 옮긴다.
표준 라이브러리만 쓰고 네트워크를 쓰지 않는다 (외부 글꼴·스크립트·이미지 없음). 그림은 SVG 이고,
그림마다 같은 숫자를 표로도 볼 수 있다. 파일 하나를 못 읽으면 그 부분만 빼고, 뺐다고 화면에 적는다.
토스증권 시세로 만든 화면은 본인 매매 참고용이다: 공유하거나 게시하지 않는다 (화면 아래에도 적는다).
site 는 demo.py 가 만든 합성 자료 폴더만 받는다: 데모 표시 파일이 없거나 파일 하나라도 합성 자료가 아니면 멈춘다.
"""

import argparse
import datetime
import html
import importlib.util
import json
import math
import os
import sys
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from krcommon import krx  # noqa: E402

ACC, ACC_BG = "#1F6B4A", "#EAF4EE"
INK, INK2, INK3, MUTE, LINE, GRID = "#262626", "#595959", "#7F7F7F", "#A6A6A6", "#D9D9D9", "#ECECEC"
W = 760                     # SVG 좌표 폭. 화면에서는 폭 100% 로 늘고 준다
FONT = "'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"
TODAY_OUT = "trader-kr/today/report.html"
DEMO_MARK = ".trader-kr-demo"   # demo.py 가 자기가 만든 폴더에 남기는 표시 (demo.MARK 와 같다)
SITE_INTRO = ("키 없는 데모가 GitHub Actions 에서 합성 종목 3개로 만든 화면입니다. 실제 시세가 아닙니다. "
              "같은 화면을 직접 만들려면 저장소를 받아 python krcommon/demo.py 를 돌리고 "
              "trader-kr-demo/trader-kr/report.html 을 여세요.")

NOTE_SYNTH = "합성 자료 (키 없는 데모). 실제 시세가 아닙니다."
NOTE_TOSS = ("토스증권 시세로 계산한 숫자가 들어 있습니다. 본인 매매 참고용이고, 이 화면을 공유하거나 게시하지 마세요 "
             "(토스증권 Open API 이용 조건).")
NOTE_ADVICE = "주문은 내지 않았습니다. 교육과 도구일 뿐 투자 권유가 아닙니다 (not financial advice)."


class ReportError(Exception):
    pass


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def px(x):
    return krx.price_str(x) if x is not None else "-"


def signed_won(x):
    return ("+" if x > 0 else "-" if x < 0 else "") + krx.won(abs(x))


def pct(x, digits=0):
    return ("%." + str(digits) + "f%%") % (100.0 * x)


def read_json(path):
    """못 읽으면 None (그 부분만 뺀다)."""
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def read_jsonl(path):
    rows = []
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def text_w(s, size):
    """SVG 글자 폭 어림 (한글은 글자 크기, 나머지는 0.6배)."""
    return sum(size * (1.0 if ord(ch) > 0x2E80 else 0.6) for ch in str(s))


def t(x, y, s, size=13, fill=INK2, anchor="start", weight=400):
    return ("<text x='%.1f' y='%.1f' font-size='%d' fill='%s' text-anchor='%s' font-weight='%d'>%s</text>"
            % (x, y, size, fill, anchor, weight, esc(s)))


def nice_step(span, want=5):
    """눈금 간격: 1, 2, 2.5, 5 에 10 의 거듭제곱을 곱한 값 중 span/want 이상인 가장 작은 것."""
    raw = span / float(want) if span > 0 else 1.0
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw - 1e-12:
            return m * mag
    return 10 * mag


def ticks(lo, hi, want=5):
    step = nice_step(hi - lo, want)
    k = math.ceil(lo / step - 1e-9)
    out = []
    while k * step <= hi + 1e-9:
        out.append(round(k * step, 10))
        k += 1
    return out


def table(head, rows, cls=""):
    h = "".join("<th>%s</th>" % esc(x) for x in head)
    b = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % esc(x) for x in r) for r in rows)
    return "<div class='tw'><table class='%s'><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>" % (cls, h, b)


def details(summary, inner):
    return "<details><summary>%s</summary>%s</details>" % (esc(summary), inner)


def quote(label, text):
    return "<div class='cap'>%s</div><div class='box'>%s</div>" % (esc(label), esc(text))


def skipped(what):
    return "<p class='skip'>%s</p>" % esc(what)


# ---------------------------------------------------------------- 그림: 남은 장 재생

def fan_svg(tm, fan_id):
    """재생 경로의 가격 띠 (5~95%, 25~75%, 중앙값) + 손절·목표·진입. 띠가 없으면 None."""
    mc, pl = tm.get("mc") or {}, tm.get("plan") or {}
    bands, times = mc.get("bands"), mc.get("band_times")
    if not bands or not times or len(bands) != len(times) or len(bands) < 2:
        return None, None
    stop, target, entry = pl.get("stop"), pl.get("target"), pl.get("entry")
    levels = [v for v in (stop, target, entry) if v is not None]
    lo = min([b[0] for b in bands] + levels)
    hi = max([b[4] for b in bands] + levels)
    pad = (hi - lo) * 0.06 or 1
    lo, hi = lo - pad, hi + pad
    L, R, T, B, H = 62, 132, 14, 34, 300
    pw, ph = W - L - R, H - T - B
    n = len(bands)

    def X(j):
        return L + pw * j / float(n - 1)

    def Y(v):
        return T + ph * (hi - v) / float(hi - lo)

    def area(a, b):
        pts = ["%.1f,%.1f" % (X(j), Y(bands[j][a])) for j in range(n)]
        pts += ["%.1f,%.1f" % (X(j), Y(bands[j][b])) for j in reversed(range(n))]
        return " ".join(pts)

    s = ["<svg viewBox='0 0 %d %d' role='img' tabindex='0' class='fan' data-fan='%s' aria-label='%s'>"
         % (W, H, fan_id, esc("재생 경로의 가격 범위. 표로 보기에 같은 숫자가 있습니다"))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1'/>" % (L, L + pw, Y(v), Y(v), GRID))
        s.append(t(L - 8, Y(v) + 4, px(v), 11, INK3, "end"))
    s.append("<polygon points='%s' fill='%s' fill-opacity='0.12'/>" % (area(4, 0), ACC))
    s.append("<polygon points='%s' fill='%s' fill-opacity='0.28'/>" % (area(3, 1), ACC))
    s.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='2' stroke-linejoin='round' "
             "stroke-linecap='round'/>" % (" ".join("%.1f,%.1f" % (X(j), Y(bands[j][2])) for j in range(n)), ACC))
    labels = []
    if target is not None:
        tr = pl.get("target_r")
        labels.append((target, "목표 %s%s" % (px(target), " (%gR)" % tr if tr else "")))
    if stop is not None:
        labels.append((stop, "손절 %s" % px(stop)))
    for v, name in labels:
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
                 % (L, L + pw, Y(v), Y(v), INK))
        s.append(t(L + pw + 8, Y(v) + 4, name, 12, INK, "start", 700))
    if entry is not None:
        s.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s' stroke='#fff' stroke-width='2'/>" % (X(0), Y(entry), INK))
        s.append(t(X(0) + 10, Y(entry) - 10, "진입 %s" % px(entry), 12, INK, "start", 700))
    s.append("<text x='%.1f' y='%.1f' font-size='12' fill='%s' font-weight='700'>%s</text>"
             % (L + pw + 8, Y(bands[-1][2]) + 4, ACC, esc("중앙값 %s" % px(round(bands[-1][2])))))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, T + ph, T + ph, LINE))
    shown = []
    for j, tm_ in enumerate(times):
        if j == 0 or str(tm_).endswith(":00") or j == n - 1:
            if shown and X(j) - X(shown[-1]) < 44:
                continue
            shown.append(j)
            s.append(t(X(j), T + ph + 20, tm_, 11, INK3, "middle"))
    s.append("<line class='xh' x1='0' x2='0' y1='%d' y2='%d' stroke='%s' stroke-width='1' visibility='hidden'/>"
             % (T, T + ph, INK2))
    s.append("<rect class='hit' x='%d' y='%d' width='%d' height='%d' fill='transparent'/>" % (L, T, pw, ph))
    s.append("</svg>")
    data = {"times": times, "bands": bands, "left": L, "width": pw}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return "".join(s), "<script type='application/json' id='%s'>%s</script>" % (fan_id, blob)


def touch_svg(mc):
    """한쪽에 닿은 재생만: 목표 먼저와 손절 먼저의 비율, 본전 위치."""
    pt, ps = mc.get("p_target"), mc.get("p_stop")
    r = float(mc.get("r_at_target") or 0)
    if pt is None or ps is None or pt + ps <= 0:
        return None
    share = pt / float(pt + ps)
    be = 1 / (1 + r) if r > 0 else None
    H, y, bh = 70, 28, 28
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc("한쪽에 닿은 재생 중 목표 먼저 %s, 손절 먼저 %s" % (pct(share), pct(1 - share))))]
    wa = W * share
    segs = [(0, wa - 1, ACC, "목표 먼저 %s" % pct(share), "#fff"), (wa + 1, W - wa - 1, INK3, "손절 먼저 %s" % pct(1 - share), "#fff")]
    bx = W * be if be is not None else None
    for k, (x, w, col, label, tc) in enumerate(segs):
        if w <= 0:
            continue
        s.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' rx='4' fill='%s'><title>%s</title></rect>"
                 % (x, y, w, bh, col, esc(label)))
        tw = text_w(label, 12)
        # 앞 칸은 왼쪽 끝, 뒤 칸은 오른쪽 끝에 적는다. 본전 선이 글자를 지나가면 그 칸에는 적지 않는다 (아래 문장에 있음)
        x0 = x + 8 if k == 0 else x + w - 8 - tw
        crosses = bx is not None and x0 - 4 <= bx <= x0 + tw + 4
        if tw + 16 < w and not crosses:
            s.append(t(x0, y + 18, label, 12, tc, "start", 700))
    if be is not None:
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (bx, bx, y - 8, y + bh + 6, INK))
        label = "본전 %s" % pct(be)
        anchor = "middle"
        if bx < 40:
            anchor = "start"
        elif bx > W - 40:
            anchor = "end"
        s.append(t(bx, y - 12, label, 12, INK, anchor, 700))
    s.append("</svg>")
    return "".join(s)


def replay_section(tm, fan_id):
    mc = tm.get("mc") or {}
    reps = mc.get("replays")
    head = (tm.get("verdict") or "").split(":")[0].strip()
    title = "남은 장 %s번 재생: %s" % (format(reps or 0, ","), head) if head else "남은 장 %s번 재생" % format(reps or 0, ",")
    out = ["<section><h3>%s</h3>" % esc(title)]
    pool = mc.get("pool_sessions")
    if pool:
        out.append("<p class='sub'>지난 %s 거래일 (%s ~ %s) 의 같은 시각 5분봉을 뽑아 %s 까지 이어 붙인 경로입니다. "
                   "예측이 아니라 그 거래일들의 움직임을 다시 쓴 것입니다.</p>"
                   % (pool, esc(mc.get("pool_from") or "-"), esc(mc.get("pool_to") or "-"), esc(mc.get("until") or "-")))
    svg, data = fan_svg(tm, fan_id)
    if svg:
        out.append("<div class='legend'><span class='k area'></span>경로의 90%<span class='k area2'></span>가운데 절반"
                   "<span class='k line'></span>중앙값<span class='k dash'></span>손절·목표</div>")
        out.append("<div class='chart'>%s<div class='tip' hidden></div></div>%s" % (svg, data))
        rows = [(x, px(round(b[0])), px(round(b[1])), px(round(b[2])), px(round(b[3])), px(round(b[4])))
                for x, b in zip(mc["band_times"], mc["bands"])]
        out.append(details("가격 띠를 표로 보기 (경로 %s개)" % format(mc.get("band_paths") or 0, ","),
                           table(["시각", "5%", "25%", "중앙값", "75%", "95%"], rows, "num")))
    else:
        out.append(skipped("재생 경로의 가격 띠가 파일에 없어 이 그림은 뺐습니다."))
    bar = touch_svg(mc)
    if bar:
        out.append("<div class='label'>한쪽에 닿은 재생 중 먼저 닿은 쪽</div><div class='chart'>%s</div>" % bar)
        out.append("<p class='note'>모든 재생 기준: 목표 먼저 %s · 손절 먼저 %s · 둘 다 닿지 않음 %s. 비용 뺀 평균 %+.3fR.</p>"
                   % (pct(mc.get("p_target") or 0, 1), pct(mc.get("p_stop") or 0, 1), pct(mc.get("p_neither") or 0, 1),
                      float(mc.get("avg_R_net") or 0)))
    if tm.get("verdict"):
        out.append(quote("타임머신이 낸 판정 (파일 그대로)", tm["verdict"]))
    hist = tm.get("history") or {}
    if hist.get("triggered"):
        ci = hist.get("target_share_ci") or [None, None]
        line = ("같은 규칙을 지난 %s 거래일에 다시 적용: 신호 %s번, 목표 %s · 손절 %s · 시간 청산 %s. 목표 비율 %s"
                % (hist.get("sessions"), hist.get("triggered"), hist.get("target"), hist.get("stop"), hist.get("close"),
                   pct(hist.get("target_share") or 0)))
        if ci[0] is not None:
            line += " (95%% 구간 %s~%s)" % (pct(ci[0]), pct(ci[1]))
        out.append("<p class='note'>%s.</p>" % esc(line))
    for note in tm.get("verdict_notes") or []:
        out.append("<p class='note'>%s</p>" % esc(note))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 그림: 수량 한도

def limits_svg(limits):
    rows = sorted(limits, key=lambda r: r.get("shares") or 0)
    top = max([r.get("shares") or 0 for r in rows] + [1])
    L, rh, bh = 96, 40, 20
    bw = W - L - 120
    H = rh * len(rows) + 4
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc("한도별로 살 수 있는 수량. 가장 작은 것이 수량을 정합니다"))]
    for k, r in enumerate(rows):
        y = k * rh + 6
        bind = bool(r.get("binds"))
        w = max(bw * (r.get("shares") or 0) / float(top), 2)
        col = ACC if bind else MUTE
        s.append(t(0, y + 15, r.get("name") or "", 13, INK if bind else INK2, "start", 700 if bind else 400))
        s.append("<path d='M%d,%d h%.1f a4,4 0 0 1 4,4 v%d a4,4 0 0 1 -4,4 h-%.1f z' fill='%s'><title>%s</title></path>"
                 % (L, y, max(w - 4, 0), bh - 8, max(w - 4, 0), col, esc("%s: %s주" % (r.get("name"), r.get("shares")))))
        s.append(t(L + w + 8, y + 15, "%s주%s" % (format(r.get("shares") or 0, ","), " · 수량을 정함" if bind else ""),
                   13, INK if bind else INK2, "start", 700 if bind else 400))
    s.append("</svg>")
    return "".join(s)


def size_section(sz):
    limits = sz.get("limits") or []
    qty = sz.get("qty")
    bound = sz.get("bound_by") or ""
    title = "수량 %s주: 한도 %d개 중 '%s' 이 정했습니다" % (format(qty or 0, ","), len(limits), bound) if limits else \
        "수량 %s주" % format(qty or 0, ",")
    out = ["<section><h3>%s</h3>" % esc(title)]
    out.append("<p class='sub'>주당 위험 (진입가에서 손절가까지) 에 손절 때 비용을 더해, 거래당 최대 손실 안에 드는 만큼만 삽니다. "
               "종목 한도, 주문 한도, 현금도 함께 재고 가장 작은 수량을 씁니다.</p>")
    if limits:
        out.append("<div class='chart'>%s</div>" % limits_svg(limits))
        out.append(details("한도 계산을 표로 보기", table(
            ["한도", "금액", "수량", "계산"],
            [(r.get("name"), krx.won(r.get("krw") or 0), "%s주" % format(r.get("shares") or 0, ","), r.get("how") or "")
             for r in sorted(limits, key=lambda r: r.get("shares") or 0)])))
    else:
        out.append(skipped("한도 표가 파일에 없어 그림은 뺐습니다 (수량 계산을 다시 돌리면 생깁니다)."))
    if sz.get("stop_slippage_per_share"):
        out.append("<p class='note'>손절 때 호가창 밀림을 주당 %.1f원으로 어림해 손실에 넣었습니다.</p>"
                   % float(sz["stop_slippage_per_share"]))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 위험 점검

def risk_section(res):
    verdict = res.get("verdict") or "-"
    reasons, warns, info = res.get("reasons") or [], res.get("warnings") or [], res.get("info") or []
    if verdict == "PASS":
        title = "위험 점검 PASS: 막는 이유 없음, 주의 %d건" % len(warns)
    else:
        title = "위험 점검 %s: 막는 이유 %d개" % (verdict, len(reasons))
    out = ["<section><h3>%s</h3>" % esc(title)]
    badge = "<span class='badge %s'>%s %s</span>" % ("pass" if verdict == "PASS" else "block",
                                                     "✓" if verdict == "PASS" else "✕", esc(verdict))
    out.append("<p>%s</p>" % badge)
    for label, items in (("막는 이유", reasons), ("주의", warns), ("확인한 것", info)):
        if items:
            out.append("<div class='label'>%s</div><ul>%s</ul>" % (esc(label), "".join("<li>%s</li>" % esc(x) for x in items)))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 거래 일지

def journal_module():
    name = "trader_kr_htmlreport_journal"
    if name in sys.modules:
        return sys.modules[name]
    path = os.path.join(ROOT, "trader-kr-journal", "journal.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules[name] = mod
    return mod


REASONS = {"stop": "손절", "target": "목표", "flat": "청산 시각", "gap": "갭", "manual": "직접"}


def journal_section(rows, cfg):
    if not rows:
        return ""
    jm = journal_module()
    s, ev = jm.summarize(rows, cfg)
    by_id = {r["id"]: r for r in rows if r.get("id")}
    if s.get("closed"):
        title = "거래 일지: 닫힌 거래 %d건, 비용 뺀 손익 %s" % (s["closed"], signed_won(s.get("pnl_net") or 0))
        if s.get("avg_R_net") is not None:
            title += " (평균 %+.2fR)" % s["avg_R_net"]
    else:
        title = "거래 일지: 열린 거래 %d건" % s.get("open", 0)
    out = ["<section><h3>%s</h3>" % esc(title)]
    body = []
    for e in ev:
        r = by_id.get(e["id"], {})
        entry = "%s (%s)" % (px(r.get("entry_price")), r.get("entry_time") or "-")
        if r.get("plan_entry"):
            entry += ", 계획 %s" % px(r["plan_entry"])
        if e.get("closed"):
            ex = "%s (%s, %s)" % (px(r.get("exit_price")), r.get("exit_time") or "-",
                                  REASONS.get(r.get("reason"), r.get("reason") or "-"))
            pnl = signed_won(e.get("pnl_net") or 0)
            rr = "%+.2f" % e["R_net"] if e.get("R_net") is not None else "-"
        else:
            ex, pnl, rr = "열림", "-", "-"
        body.append((r.get("date") or "-", "%s %s" % (r.get("symbol") or "", r.get("name") or ""), "%s주" % r.get("qty"),
                     entry, ex, pnl, rr, "; ".join(e.get("flags") or []) or "없음"))
    out.append(table(["날짜", "종목", "수량", "진입", "청산", "비용 뺀 손익", "R (비용 뺀)", "어긴 것"], body, "num"))
    if s.get("closed", 0) < 20:
        out.append("<p class='note'>거래 몇 건으로는 규칙이 좋은지 나쁜지 알 수 없습니다. 재생과 실험실이 여러 거래일로 따집니다.</p>")
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 실험실

def lab_svg(lab):
    traded = [r for r in lab.get("table") or [] if r.get("trades") and r.get("avg_R_net") is not None]
    oos = lab.get("oos") or {}
    vals = sorted(r["avg_R_net"] for r in traded)
    if not vals:
        return None
    pts = list(vals)
    for k in ("avg_R_net", "chosen_train_avg_R_net"):
        if oos.get(k) is not None:
            pts.append(oos[k])
    if oos.get("ci"):
        pts += list(oos["ci"])
    lo, hi = min(pts + [0.0]), max(pts + [0.0])
    pad = (hi - lo) * 0.08 or 0.1
    lo, hi = lo - pad, hi + pad
    L, Rm = 12, 70
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    rows_y = [92, 170, 236]
    H = 300
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc("규칙별 비용 뺀 평균 R 과 고른 규칙의 성적"))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%.1f' x2='%.1f' y1='4' y2='262' stroke='%s'/>" % (X(v), X(v), GRID))
        s.append(t(X(v), 282, "%g" % (v + 0.0), 11, INK3, "middle"))
    s.append("<line x1='%.1f' x2='%.1f' y1='4' y2='262' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
             % (X(0), X(0), INK))
    s.append(t(X(0) + 6, 16, "0 보다 큰 쪽 (남는 규칙)", 11, INK2))
    s.append(t(L, 16, "전 기간, 거래가 난 규칙 %d개 (점 하나가 규칙 하나)" % len(vals), 13, INK, "start", 700))
    placed = []
    for v in vals:
        level = 0
        while any(abs(X(v) - X(u)) < 11 and lv == level for u, lv in placed):
            level += 1
        placed.append((v, level))
        s.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s' stroke='#fff' stroke-width='2'><title>%s</title></circle>"
                 % (X(v), rows_y[0] - level * 11, INK2, esc("%+.3fR" % v)))
    if oos.get("chosen_train_avg_R_net") is not None:
        v = oos["chosen_train_avg_R_net"]
        s.append(t(L, rows_y[1] - 22, "고른 규칙, 고를 때 (학습 기간 평균)", 13, INK, "start", 700))
        s.append("<circle cx='%.1f' cy='%d' r='6' fill='#fff' stroke='%s' stroke-width='2.5'/>" % (X(v), rows_y[1], ACC))
        s.append(t(X(v) + 12, rows_y[1] + 4, "%+.3f" % v, 12, INK))
    if oos.get("avg_R_net") is not None:
        v = oos["avg_R_net"]
        s.append(t(L, rows_y[2] - 22, "고른 규칙, 확인할 때 (시험 기간 %d건%s)" % (
            oos.get("trades") or 0, ", 95% 구간" if oos.get("ci") else ""), 13, INK, "start", 700))
        end = X(v)
        if oos.get("ci"):
            a, b = oos["ci"]
            s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(a), X(b), rows_y[2], rows_y[2], ACC))
            for c in (a, b):
                s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(c), X(c), rows_y[2] - 7, rows_y[2] + 7, ACC))
            end = X(b)
        s.append("<circle cx='%.1f' cy='%d' r='6' fill='%s' stroke='#fff' stroke-width='2'/>" % (X(v), rows_y[2], ACC))
        s.append(t(end + 10, rows_y[2] + 4, "%+.3f" % v, 12, INK))
    s.append("<line x1='%d' x2='%d' y1='262' y2='262' stroke='%s'/>" % (L, L + pw, LINE))
    s.append("</svg>")
    return "".join(s)


def lab_section(lab):
    oos, st = lab.get("oos") or {}, lab.get("settings") or {}
    table_ = lab.get("table") or []
    idle = [r for r in table_ if not r.get("trades")]
    if oos.get("trades"):
        title = "실험실: 고른 규칙의 시험 기간 평균 %+.3fR (비용 뺀)" % oos["avg_R_net"]
    else:
        title = "실험실: 시험 기간 거래가 없습니다"
    out = ["<section><h3>%s</h3>" % esc(title)]
    out.append("<p class='sub'>시가 범위 돌파 규칙 %s가지를 종목 %d개, %s 거래일에 돌렸습니다. 앞 %s 거래일에서 성적이 가장 좋은 규칙을 "
               "고르고 뒤 %s 거래일에서 확인하기를 %d번. 1R = 진입가에서 손절가까지의 손실.</p>"
               % (lab.get("rules"), len(lab.get("symbols") or []), lab.get("sessions"), st.get("train"), st.get("test"),
                  len(lab.get("folds") or [])))
    svg = lab_svg(lab)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    else:
        out.append(skipped("거래가 난 규칙이 없어 그림은 뺐습니다."))
    if idle:
        out.append("<p class='note'>나머지 %d개 규칙은 이 자료에서 거래가 한 번도 나지 않아 점이 없습니다.</p>" % len(idle))
    if lab.get("verdict"):
        out.append(quote("실험실이 낸 판정 (파일 그대로)", lab["verdict"]))
    folds = lab.get("folds") or []
    if folds:
        out.append(details("워크포워드 %d번을 표로 보기" % len(folds), table(
            ["시험 기간", "고른 규칙", "학습 평균 R", "시험 평균 R", "시험 거래"],
            [("%s ~ %s" % tuple(f.get("test") or ["-", "-"]), f.get("rule"), "%+.3f" % (f.get("train_avg_R_net") or 0),
              "%+.3f" % f["test_avg_R_net"] if f.get("test_avg_R_net") is not None else "-", f.get("test_trades"))
             for f in folds], "num")))
    if table_:
        rows = sorted(table_, key=lambda r: -(r["avg_R_net"] if r.get("avg_R_net") is not None else -99))
        out.append(details("규칙 %d개를 모두 표로 보기" % len(table_), table(
            ["규칙", "거래", "비용 전 R", "비용 뒤 R", "승률", "보정 p"],
            [(r.get("rule"), r.get("trades"), "%+.3f" % r["avg_R"] if r.get("avg_R") is not None else "-",
              "%+.3f" % r["avg_R_net"] if r.get("avg_R_net") is not None else "-",
              pct(r["win_rate"]) if r.get("win_rate") is not None else "-",
              "%.3f" % r["p_holm"] if r.get("p_holm") is not None else "-") for r in rows], "num")))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 후보 하나

def tiles(sz, pl):
    items = []
    if sz.get("qty"):
        items.append(("수량", "%s주" % format(sz["qty"], ","), krx.won(sz.get("cost") or 0)))
        items.append(("손절 때", signed_won(-float(sz.get("max_loss") or 0)), "비용 포함 추정"))
        items.append(("목표 때", signed_won(float(sz.get("gain_at_target") or 0)), "비용 뺀 추정"))
    rr = sz.get("reward_risk_net") if sz.get("reward_risk_net") is not None else pl.get("reward_risk_net")
    if rr is not None:
        items.append(("비용 뺀 손익비", "%.2f" % float(rr), "목표 이익 / 손절 손실"))
    if not items:
        return ""
    return "<div class='tiles'>%s</div>" % "".join(
        "<div class='tile'><div class='tl'>%s</div><div class='tv'>%s</div><div class='ts'>%s</div></div>"
        % (esc(a), esc(b), esc(c)) for a, b, c in items)


def plan_line(pl):
    if not pl:
        return ""
    def why(label):
        # '2R (위험의 두 배)' 처럼 괄호가 든 이름은 앞부분만 (괄호 안에 괄호를 넣지 않는다)
        label = (label or "").split("(")[0].strip()
        return " (%s)" % label if label else ""
    bits = ["진입 %s" % px(pl.get("entry")), "손절 %s%s" % (px(pl.get("stop")), why(pl.get("stop_label"))),
            "목표 %s%s" % (px(pl.get("target")), why(pl.get("target_label")))]
    if pl.get("flat_by"):
        bits.append("%s 까지 정리" % pl["flat_by"])
    return " · ".join(bits)


def candidate_html(c, files, fan_id, level=2):
    """c: 후보 요약 (verdict, symbol, name, signal_time, signal_price, reasons, warnings, plan, size).
    files: 읽은 파일 dict (plan, sizing, risk, tm). 둘 다 없는 값은 건너뛴다."""
    pl = files.get("plan") or c.get("plan") or {}
    sz = files.get("sizing") or c.get("size") or {}
    verdict = c.get("verdict") or (files.get("risk") or {}).get("verdict") or "-"
    shown = "위험 점검 %s" % verdict if verdict in ("PASS", "BLOCK") else verdict
    head = "%s %s: %s" % (c.get("symbol") or pl.get("symbol") or "", c.get("name") or pl.get("name") or "", shown)
    if sz.get("qty"):
        head += ", %s주" % format(sz["qty"], ",")
    tag = "h1" if level == 1 else "h2"
    out = ["<article class='cand'><%s>%s</%s>" % (tag, esc(head), tag)]
    sig = ""
    if c.get("signal_time"):
        sig = "%s 시가 범위 돌파 신호 %s. " % (c["signal_time"], px(c.get("signal_price")))
    line = plan_line(pl)
    if sig or line:
        out.append("<p class='lead'>%s%s</p>" % (esc(sig), esc(line)))
    out.append(tiles(sz, pl))
    for label, items in (("이유", c.get("reasons") or []), ("주의", c.get("warnings") or [])):
        if items and not files.get("risk"):
            out.append("<div class='label'>%s</div><ul>%s</ul>" % (label, "".join("<li>%s</li>" % esc(x) for x in items)))
    if files.get("tm"):
        out.append(replay_section(files["tm"], fan_id))
    elif c.get("sim") and c["sim"].get("error"):
        out.append(skipped("재생 못 함: %s" % c["sim"]["error"]))
    if sz.get("qty") or sz.get("limits"):
        out.append(size_section(sz))
    if files.get("risk"):
        out.append(risk_section(files["risk"]))
    out.append("</article>")
    return "".join(out)


def load_candidate_files(d):
    """후보 폴더(trader-kr/today/<종목>)의 파일들. 없는 것은 None."""
    j = lambda name: read_json(os.path.join(d, name)) if d else None   # noqa: E731
    orders, risk = j("orders.json"), j("risk.json")
    res = ((risk or {}).get("results") or [None])[0]
    return {"plan": j("plan.json"), "sizing": (orders or {}).get("sizing"), "risk": res, "tm": j("timemachine.json")}


# ---------------------------------------------------------------- 쪽

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: %(INK)s; font-family: %(FONT)s; font-size: 15px; line-height: 1.6;
       word-break: keep-all; overflow-wrap: anywhere; -webkit-font-smoothing: antialiased; }
.top { height: 6px; background: %(ACC)s; }
main { max-width: 880px; margin: 0 auto; padding: 20px 24px 48px; }
.head { font-size: 13px; color: %(INK3)s; padding-bottom: 10px; border-bottom: 1px solid %(LINE)s; }
h1 { font-size: 26px; line-height: 1.35; margin: 26px 0 6px; letter-spacing: -0.01em; }
h2 { font-size: 20px; line-height: 1.4; margin: 34px 0 6px; padding-top: 18px; border-top: 1px solid %(LINE)s; }
h3 { font-size: 17px; line-height: 1.45; margin: 30px 0 6px; }
.lead { font-size: 15px; color: %(INK2)s; margin: 0 0 14px; }
.sub { color: %(INK2)s; margin: 0 0 12px; }
.note { font-size: 13px; color: %(INK3)s; margin: 8px 0; }
.skip { font-size: 13px; color: %(INK2)s; background: #F5F5F5; border-radius: 4px; padding: 8px 12px; }
.label { font-size: 13px; font-weight: 700; margin: 16px 0 6px; }
.cap { font-size: 12px; color: %(INK3)s; margin: 16px 0 6px; }
.box { border-left: 4px solid %(ACC)s; background: %(ACC_BG)s; border-radius: 4px; padding: 12px 16px; }
.mono { font-family: 'Cascadia Mono', Consolas, 'D2Coding', monospace; font-size: 13px; white-space: pre-wrap;
        word-break: keep-all; }
.tiles { display: flex; flex-wrap: wrap; gap: 12px; margin: 10px 0 6px; }
.tile { flex: 1 1 160px; border: 1px solid %(LINE)s; border-radius: 4px; padding: 10px 14px; }
.tl { font-size: 12px; color: %(INK3)s; }
.tv { font-size: 20px; font-weight: 700; }
.ts { font-size: 12px; color: %(INK3)s; }
.chart { position: relative; margin: 8px 0; overflow-x: auto; }
.chart svg { display: block; width: 100%%; min-width: 600px; height: auto; font-family: %(FONT)s; overflow: visible; }
.tw { overflow-x: auto; }
.chart svg:focus { outline: 2px solid %(ACC)s; outline-offset: 4px; }
.tip { position: absolute; top: 0; pointer-events: none; background: #fff; border: 1px solid %(LINE)s; border-radius: 4px;
       padding: 6px 10px; font-size: 12px; line-height: 1.5; box-shadow: 0 2px 6px rgba(0,0,0,0.08); white-space: nowrap; }
.tip b { font-size: 13px; }
.legend { font-size: 12px; color: %(INK2)s; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 14px; margin: 6px 0 0; }
.k { display: inline-block; width: 22px; height: 10px; margin-right: 6px; vertical-align: middle; }
.k.area { background: rgba(31,107,74,0.12); }
.k.area2 { background: rgba(31,107,74,0.28); }
.k.line { height: 2px; background: %(ACC)s; }
.k.dash { height: 0; border-top: 2px dashed %(INK)s; }
.badge { display: inline-block; font-weight: 700; border-radius: 4px; padding: 2px 10px; }
.badge.pass { background: %(ACC_BG)s; color: %(ACC)s; }
.badge.block { background: #F0F0F0; color: %(INK)s; }
ul { margin: 4px 0 10px; padding-left: 20px; }
li { margin: 2px 0; }
details { margin: 8px 0; font-size: 13px; }
summary { cursor: pointer; color: %(INK2)s; }
table { border-collapse: collapse; margin: 8px 0; font-size: 12px; width: 100%%; }
th { text-align: left; color: %(ACC)s; background: %(ACC_BG)s; font-weight: 700; padding: 5px 8px; }
td { border-top: 1px solid %(GRID)s; padding: 4px 8px; vertical-align: top; }
th, td { white-space: nowrap; }
table.num td { font-variant-numeric: tabular-nums; }
a { color: %(ACC)s; }
.nav { display: flex; flex-wrap: wrap; gap: 4px 20px; font-size: 14px; margin: 10px 0 0; }
.nav a { text-decoration: none; border-bottom: 1px solid %(LINE)s; }
.nav a:hover { border-bottom-color: %(ACC)s; }
.nav .here { font-weight: 700; color: %(INK)s; }
.intro { margin: 16px 0 0; font-size: 14px; }
.foot { margin-top: 40px; padding-top: 12px; border-top: 1px solid %(LINE)s; font-size: 12px; color: %(INK3)s; }
.foot p { margin: 4px 0; }
@media print { .top { -webkit-print-color-adjust: exact; print-color-adjust: exact; } details { display: none; } }
""" % dict(INK=INK, INK2=INK2, INK3=INK3, LINE=LINE, GRID=GRID, ACC=ACC, ACC_BG=ACC_BG, FONT=FONT)

# 재생 그림의 십자선과 숫자 상자. 글은 textContent 로만 넣는다.
JS = """
(function () {
  function fmt(v) { return Math.round(v).toLocaleString('ko-KR'); }
  document.querySelectorAll('svg[data-fan]').forEach(function (svg) {
    var src = document.getElementById(svg.getAttribute('data-fan'));
    if (!src) return;
    var d = JSON.parse(src.textContent), n = d.times.length, idx = -1;
    var xh = svg.querySelector('.xh'), hit = svg.querySelector('.hit');
    var tip = svg.parentNode.querySelector('.tip');
    function row(label, value) {
      var div = document.createElement('div'), b = document.createElement('b');
      b.textContent = value; div.appendChild(b); div.appendChild(document.createTextNode(' ' + label)); return div;
    }
    function show(j) {
      idx = Math.max(0, Math.min(n - 1, j));
      var x = d.left + d.width * idx / (n - 1), b = d.bands[idx];
      xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
      tip.textContent = '';
      tip.appendChild(row('', d.times[idx]));
      tip.appendChild(row('중앙값', fmt(b[2])));
      tip.appendChild(row('가운데 절반', fmt(b[1]) + ' ~ ' + fmt(b[3])));
      tip.appendChild(row('90%', fmt(b[0]) + ' ~ ' + fmt(b[4])));
      tip.hidden = false;
      var box = svg.getBoundingClientRect(), px = box.width * x / svg.viewBox.baseVal.width;
      var left = px + 12;
      if (left + tip.offsetWidth > box.width) left = px - tip.offsetWidth - 12;
      tip.style.left = Math.max(0, left) + 'px';
    }
    function hide() { xh.setAttribute('visibility', 'hidden'); tip.hidden = true; }
    hit.addEventListener('pointermove', function (e) {
      var p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
      var q = p.matrixTransform(svg.getScreenCTM().inverse());
      show(Math.round((q.x - d.left) / d.width * (n - 1)));
    });
    hit.addEventListener('pointerleave', hide);
    svg.addEventListener('focus', function () { show(idx < 0 ? 0 : idx); });
    svg.addEventListener('blur', hide);
    svg.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight') { show(idx + 1); e.preventDefault(); }
      if (e.key === 'ArrowLeft') { show(idx - 1); e.preventDefault(); }
    });
  });
})();
"""


def nav_html(nav):
    """nav: [(이름, 주소)], 주소가 None 이면 지금 보는 쪽."""
    if not nav:
        return ""
    items = ["<a href='%s'>%s</a>" % (esc(href), esc(label)) if href else "<span class='here'>%s</span>" % esc(label)
             for label, href in nav]
    return "<nav class='nav'>%s</nav>" % "".join(items)


def page(title, head_line, body, sources, data_note, nav=None, intro=None):
    made = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    top = nav_html(nav) + ("<div class='box intro'>%s</div>" % esc(intro) if intro else "")
    foot = ["<p>자료: %s</p>" % esc(", ".join(sources) if sources else "-"), "<p>%s</p>" % esc(data_note),
            "<p>%s</p>" % esc(NOTE_ADVICE), "<p>만든 시각 %s · python krcommon/htmlreport.py</p>" % esc(made)]
    return ("<!DOCTYPE html>\n<html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>%s</title><style>%s</style></head><body><div class='top'></div><main>"
            "<div class='head'>%s</div>%s%s<div class='foot'>%s</div></main><script>%s</script></body></html>\n"
            % (esc(title), CSS, esc(head_line), top, body, "".join(foot), JS))


# ---------------------------------------------------------------- 두 가지 화면

def today_page(summary, lines=None, root=".", synthetic=None, nav=None, intro=None):
    """trader-kr/today.json (summary) 과 후보 폴더들로 '오늘 장' 화면. lines 는 today.py 가 보인 글."""
    if not summary:
        raise ReportError("trader-kr/today.json 이 없습니다. 먼저 today.py 를 돌리세요")
    if synthetic is None:
        synthetic = summary.get("source") == "offline"
    cands = summary.get("candidates") or []
    now = summary.get("now") or ""
    head_line = "day-trader-skill-kr | 오늘 장 | %s%s" % (now[:16], " | 합성·저장 자료" if synthetic else "")
    body = []
    if cands:
        n_pass = sum(1 for c in cands if c.get("verdict") == "PASS")
        body.append("<h1>%s</h1>" % esc("후보 %d개: 통과 %d, 막힘·주문 없음 %d" % (len(cands), n_pass, len(cands) - n_pass)))
        scan = summary.get("scan") or {}
        if scan:
            body.append("<p class='lead'>%s</p>" % esc("스캔: %s, 본 종목 %s개, 시가 범위 돌파 %s종목. 신호가 가까운 후보부터 계획했습니다."
                                                    % (scan.get("candidates") or "-", scan.get("scanned") or "-",
                                                       scan.get("hits") or 0)))
        for i, c in enumerate(cands, 1):
            files = load_candidate_files(os.path.join(root, c["dir"]) if c.get("dir") else None)
            c2 = dict(c, symbol="%d. %s" % (i, c.get("symbol") or ""))
            body.append(candidate_html(c2, files, "fan%d" % i, level=2))
    else:
        first = (lines or ["오늘 장"])[0]
        body.append("<h1>%s</h1>" % esc(first))
    if lines:
        body.append(details("today.py 가 보인 글 그대로", "<div class='box mono'>%s</div>" % esc("\n".join(lines))))
    sources = ["trader-kr/today.json"] + ["%s/*.json" % c["dir"] for c in cands if c.get("dir")]
    return page("오늘 장 %s" % now[:16], head_line, "".join(body), sources, NOTE_SYNTH if synthetic else NOTE_TOSS,
                nav, intro)


def files_page(plan=None, orders=None, risk=None, timemachine=None, journal=None, lab=None, config=None,
               title="결과", synthetic=False, label_root=None, nav=None, intro=None):
    """파일 경로로 한 후보 + 일지 + 실험실 화면 (데모가 쓴다)."""
    pl, od, rk, tm = read_json(plan), read_json(orders), read_json(risk), read_json(timemachine)
    rows, lb = read_jsonl(journal), read_json(lab)
    cfg = krx.read_config(config) if config else dict(krx.CONFIG_DEFAULTS)
    res = ((rk or {}).get("results") or [None])[0]
    files = {"plan": pl, "sizing": (od or {}).get("sizing"), "risk": res, "tm": tm}
    if not any(files.values()) and not rows and not lb:
        raise ReportError("읽을 수 있는 결과 파일이 하나도 없습니다")
    day = (pl or {}).get("created_at") or (tm or {}).get("created_at") or ""
    head_line = "day-trader-skill-kr | %s | %s%s" % (title, day[:16], " | 합성 자료" if synthetic else "")
    body = []
    if any(files.values()):
        c = {"symbol": (pl or {}).get("symbol"), "name": (pl or {}).get("name"),
             "verdict": (res or {}).get("verdict") or "", "signal_time": (pl or {}).get("entry_time"),
             "signal_price": (pl or {}).get("entry")}
        body.append(candidate_html(c, files, "fan1", level=1))
    if rows:
        body.append(journal_section(rows, cfg))
    if lb:
        body.append(lab_section(lb))
    missing = [name for name, path, doc in (("계획", plan, pl), ("주문 제안", orders, od), ("위험 점검", risk, rk),
                                           ("타임머신", timemachine, tm), ("일지", journal, rows), ("실험실", lab, lb))
               if path and doc is None]
    if missing:
        body.append(skipped("못 읽어서 뺀 것: %s" % ", ".join(missing)))
    sources = [(os.path.relpath(p, label_root) if label_root else p).replace(os.sep, "/")
               for p in (plan, orders, risk, timemachine, journal, lab) if p]
    return page("day-trader-skill-kr %s" % title, head_line, "".join(body), sources, NOTE_SYNTH if synthetic else NOTE_TOSS,
                nav, intro)


def demo_page(folder, nav=None, intro=None):
    """demo.py 가 만든 폴더의 8단계 결과 한 쪽."""
    k = lambda *p: os.path.join(folder, "trader-kr", *p)   # noqa: E731
    return files_page(k("plan.json"), k("orders.json"), k("state", "risk.json"), k("timemachine.json"),
                      k("journal.jsonl"), k("lab.json"), k("config.json"), title="데모", synthetic=True,
                      label_root=folder, nav=nav, intro=intro)


def demo_only(folder):
    """공개용 쪽은 합성 자료로만: 데모 표시 파일과 각 파일의 자료 출처를 보고, 하나라도 아니면 멈춘다."""
    if not os.path.exists(os.path.join(folder, DEMO_MARK)):
        raise ReportError("%s 는 demo.py 가 만든 폴더가 아닙니다 (공개용 쪽은 합성 자료로만 만듭니다)" % folder)
    summary = read_json(os.path.join(folder, "trader-kr", "today.json"))
    if not summary or summary.get("source") != "offline":
        raise ReportError("오늘 장 요약이 없거나 합성 자료가 아닙니다: %s" % os.path.join(folder, "trader-kr", "today.json"))
    tms = [os.path.join(folder, "trader-kr", "timemachine.json")]
    tms += [os.path.join(folder, c["dir"], "timemachine.json") for c in summary.get("candidates") or [] if c.get("dir")]
    for p in tms:
        doc = read_json(p)
        if doc is not None and doc.get("source") != "offline":
            raise ReportError("합성 자료가 아닌 재생 파일이 있습니다: %s" % p)
    return summary


def site(folder, out_dir, repo=None):
    """데모 폴더로 공개용 쪽 두 개를 쓴다: index.html (8단계 결과), today.html (오늘 장 한 번에 보기)."""
    summary = demo_only(folder)
    tail = [("저장소", repo)] if repo else []
    index = demo_page(folder, [("데모 8단계 결과", None), ("오늘 장 한 번에 보기", "today.html")] + tail, SITE_INTRO)
    today = today_page(summary, None, folder, True, [("데모 8단계 결과", "index.html"), ("오늘 장 한 번에 보기", None)] + tail,
                       SITE_INTRO)
    return [write(os.path.join(out_dir, "index.html"), index), write(os.path.join(out_dir, "today.html"), today)]


def write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return path


def open_in_browser(path):
    return webbrowser.open("file://" + os.path.abspath(path).replace("\\", "/"))


def main(argv=None):
    krx.utf8_stdio()
    ap = argparse.ArgumentParser(description="결과를 그림이 든 HTML 한 장으로 (네트워크 안 씀, 새 판단 없음).")
    sub = ap.add_subparsers(dest="cmd")
    td = sub.add_parser("today", help="trader-kr/today.json 으로 (기본)")
    td.add_argument("--summary", default="trader-kr/today.json")
    td.add_argument("--out", default=TODAY_OUT)
    td.add_argument("--open", action="store_true")
    fl = sub.add_parser("files", help="파일 경로를 직접 준다 (데모)")
    for k in ("plan", "orders", "risk", "timemachine", "journal", "lab", "config"):
        fl.add_argument("--" + k)
    fl.add_argument("--title", default="결과")
    fl.add_argument("--synthetic", action="store_true", help="합성 자료라고 적는다")
    fl.add_argument("--out", default="trader-kr/report.html")
    fl.add_argument("--open", action="store_true")
    st = sub.add_parser("site", help="데모 폴더로 공개용 쪽 두 개 (합성 자료만)")
    st.add_argument("--demo", default="trader-kr-demo", help="demo.py 가 만든 폴더")
    st.add_argument("--out", default="_site")
    st.add_argument("--repo", help="머리 줄에 붙일 저장소 주소")
    ap.add_argument("--open", action="store_true", dest="open_top", help="만든 뒤 브라우저로 연다")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "site":
            for p in site(a.demo, a.out, a.repo):
                print("공개용 쪽을 %s 에 썼습니다." % p)
            return 0
        if a.cmd == "files":
            text = files_page(a.plan, a.orders, a.risk, a.timemachine, a.journal, a.lab, a.config, a.title, a.synthetic)
            out, want_open = a.out, a.open
        else:
            summary_path = getattr(a, "summary", "trader-kr/today.json")
            text = today_page(read_json(summary_path))
            out, want_open = getattr(a, "out", TODAY_OUT), getattr(a, "open", False) or a.open_top
        write(out, text)
    except (ReportError, krx.KrxError) as e:
        print("htmlreport.py: %s" % e, file=sys.stderr)
        return 1
    print("그림 화면을 %s 에 썼습니다. 브라우저로 여세요." % out)
    if want_open:
        open_in_browser(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
