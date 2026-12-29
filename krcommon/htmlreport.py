#!/usr/bin/env python3
"""결과를 그림이 든 HTML 한 장으로 만든다 (오늘 장 한 번에, 데모).

    python krcommon/htmlreport.py                 # trader-kr/today.json 으로 trader-kr/today/report.html
    python krcommon/htmlreport.py --open          # 만든 뒤 기본 브라우저로 연다
    python krcommon/htmlreport.py files --plan trader-kr/plan.json --orders trader-kr/orders.json \\
        --risk trader-kr/state/risk.json --timemachine trader-kr/timemachine.json \\
        --journal trader-kr/journal.jsonl --lab trader-kr/lab.json --out trader-kr/report.html
    python krcommon/htmlreport.py journal         # 본인 거래 일지를 trader-kr/journal.html 로 (추이 그림 포함)
    python krcommon/htmlreport.py lab             # 실험실 결과와 잠근 규칙(미래 검증)을 trader-kr/lab.html 로
    python krcommon/htmlreport.py files ... --en  # 영어로 (today, files, journal, lab 모두. 판정 문장은 파일 그대로 한국어)
    python krcommon/htmlreport.py site --demo trader-kr-demo --out _site --repo https://github.com/OWNER/REPO
                                                  # 데모 폴더로 공개용 쪽 (index.html, today.html, lab.html, csv.html, en/ 의 영어판 넷).
                                                  # --base 공개주소 를 더하면 사이트맵, 대표 주소, 링크 미리보기도

숫자는 각 스킬이 남긴 JSON 에서만 읽는다. 판정 문장과 95% 구간은 그 파일 값을 그대로 쓰고,
화면은 그 값으로 합계·건수·비율·선택별 평균과 그림 제목만 만든다.
표준 라이브러리만 쓰고 네트워크를 쓰지 않는다 (외부 글꼴·스크립트·이미지 없음. 공개용 csv.html 만 예외로, 방문자가 검정을 누르면
파이썬 실행 도구를 받는다: csvpage.py). 그림은 SVG 이고,
그림 묶음마다 바탕 숫자를 표로도 볼 수 있다. 파일 하나를 못 읽으면 그 부분만 빼고, 뺐다고 화면에 적는다.
점·막대에 마우스를 올리거나 그림을 골라(Tab) 화살표 키를 누르면 숫자 상자가 뜬다 (휴대폰은 누르면). 컴퓨터가 어두운
화면이면 그림도 어둡게. 휴대폰에서는 그림을 600px 아래로 줄이지 않고 옆으로 밀게 하고, 화면보다 넓은 그림·표 위에만 안내 줄을 붙인다.
토스증권 시세로 만든 화면은 본인 매매 참고용이다: 공유하거나 게시하지 않는다 (화면 아래에도 적는다).
site 는 demo.py 가 만든 합성 자료 폴더만 받는다: 데모 표시 파일이 없거나, 오늘 장 요약·타임머신 재생·미래 검증 결과
파일 중 하나라도 합성 자료 표시가 없으면 멈춘다.
"""

import argparse
import contextlib
import datetime
import html
import importlib.util
import json
import math
import os
import re
import sys
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from krcommon import glance, krx  # noqa: E402

ACC, ACC_BG = "#1F6B4A", "#EAF4EE"
INK, INK2, INK3, MUTE, LINE, GRID = "#262626", "#595959", "#7F7F7F", "#A6A6A6", "#D9D9D9", "#ECECEC"
W = 760                     # SVG 좌표 폭. 화면에서는 폭 100% 로 늘고 준다
# 어두운 화면 (컴퓨터 설정이 어두우면): 밝은 색 -> 어두운 색. 그림 속 색 속성도 이 표로 바꾼다 (CSS 가 속성을 이긴다).
# 초록과 회색 막대·점 (#3FB57F, #6E6E6E) 은 어두운 바탕 #171717 에서 색약 구분 ΔE 15.9, 대비 3:1 이상 (dataviz 검사기).
SURFACE_DARK = "#171717"
DARK = {"#fff": SURFACE_DARK, ACC: "#3FB57F", INK: "#E6E6E6", INK2: "#BDBDBD", INK3: "#6E6E6E", MUTE: "#4D4D4D",
        LINE: "#3A3A3A", GRID: "#2A2A2A"}
DARK_TEXT = {INK3: "#9A9A9A", MUTE: "#8A8A8A"}      # 글자로 쓴 회색은 더 밝게 (작은 글자도 읽히게)
FONT = "'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"
TODAY_OUT = "trader-kr/today/report.html"
DEMO_MARK = ".trader-kr-demo"   # demo.py 가 자기가 만든 폴더에 남기는 표시 (demo.MARK 와 같다)
SITE_INTRO = ("키 없는 데모가 GitHub Actions 에서 합성 종목 3개로 만든 화면입니다. 실제 시세가 아닙니다. "
              "같은 화면을 직접 만들려면 저장소를 받아 python krcommon/demo.py 를 돌리고 "
              "trader-kr-demo/trader-kr/report.html (실험실·미래 검증은 lab.html) 을 여세요.")

NOTE_SYNTH = "합성 자료 (키 없는 데모). 실제 시세가 아닙니다."
NOTE_TOSS = ("토스증권 시세로 계산한 숫자가 들어 있습니다. 본인 매매 참고용이고, 이 화면을 공유하거나 게시하지 마세요 "
             "(토스증권 Open API 이용 조건).")
NOTE_SAVED = ("저장된 파일로 계산한 숫자입니다. 파일에 합성 자료라는 표시가 없어 실제 시세 (토스증권 등) 로 다룹니다. "
              "본인 매매 참고용이고, 이 화면을 공유하거나 게시하지 마세요 (토스증권 Open API 이용 조건).")
NOTE_OWN = ("본인 거래 기록입니다 (토스증권에서 읽어 온 체결이 들어 있을 수 있습니다). 본인만 보고 공유하거나 게시하지 "
            "마세요.")
NOTE_EXAMPLE = ("예시 일지는 합성 자료입니다. 4단계 타임머신이 같은 규칙을 지난 거래일에 다시 적용한 거래를 일지 줄로 옮기고, "
                "늦은 진입 6건, 손절 어김 2건, 청산 시각 넘김 1건을 일부러 섞었습니다. 실제 거래가 아닙니다.")
MIN_TREND = 5                # 닫힌 거래가 이만큼은 있어야 추이를 그린다
NOTE_ADVICE = "주문은 내지 않았습니다. 교육과 도구일 뿐 투자 권유가 아닙니다 (not financial advice)."
# 영어판 (krcommon/htmlreport.py --en, 공개용 쪽의 en/)
SITE_INTRO_EN = ("Made by the keyless demo in GitHub Actions on three synthetic stocks. Not market prices. To make this "
                 "page yourself, clone the repository, run python krcommon/demo.py --en and open "
                 "trader-kr-demo/trader-kr/report.en.html (lab.en.html for the lab and forward test). Verdict sentences are copied from the scripts' files, "
                 "so they stay in Korean.")
NOTE_SYNTH_EN = "Synthetic data (keyless demo). Not market prices."
NOTE_TOSS_EN = ("Contains numbers computed from Toss Securities prices. For your own trading only: do not share or "
                "post this page (Toss Securities Open API terms).")
NOTE_SAVED_EN = ("Computed from saved files that are not marked synthetic, so they are treated as market prices (for "
                 "example Toss Securities). For your own trading only: do not share or post this page (Toss Securities "
                 "Open API terms).")
NOTE_OWN_EN = ("Your own trade record (it may include fills read from Toss Securities). Keep it to yourself: do not "
               "share or post it.")
NOTE_ADVICE_EN = "No order was placed. Education and tooling only, not financial advice."


class ReportError(Exception):
    pass


_LANG = ["ko"]


def tr(ko, en):
    """지금 쓰는 쪽의 언어로 (기본 한국어). 파일에서 옮긴 판정 문장은 번역하지 않는다."""
    return en if _LANG[0] == "en" else ko


@contextlib.contextmanager
def lang(code):
    """with lang("en"): 안에서 만든 쪽은 영어. 끝나면 원래 언어로."""
    old = _LANG[0]
    _LANG[0] = code
    try:
        yield
    finally:
        _LANG[0] = old


def english(fn, *args, **kw):
    with lang("en"):
        return fn(*args, **kw)


def won(x):
    s = krx.won(x)
    return "KRW " + s[:-1] if _LANG[0] == "en" else s


def signed_won(x):
    return ("+" if x > 0 else "-" if x < 0 else "") + won(abs(x))


def plural(n, one, many=None):
    """영어 쪽 수 붙이기: plural(1, "trade") -> '1 trade'."""
    return "%s %s" % (format(n, ","), one if n == 1 else (many or one + "s"))


def shares(n):
    return tr("%s주" % format(n or 0, ","), plural(n or 0, "share"))


def stock_name(name):
    """합성 종목 이름은 영어 쪽에서 (synthetic) 으로."""
    if _LANG[0] == "en" and name and name.startswith("합성종목"):
        return "(synthetic)"
    return name or ""


LIMITS_EN = {"최대 손실": "Max loss per trade", "종목 한도": "Per-stock cap", "주문 한도": "Per-order cap", "현금": "Cash"}


STOP_RULES_EN = {"or_mid": "opening-range midpoint", "or_low": "opening-range low"}


def limit_name(name):
    return tr(name, LIMITS_EN.get(name, name)) if name else ""


def rule_text(v):
    """lab.py 의 name() 과 같은 꼴의 영어 이름."""
    stop = ("%g%%-stop" % v["pct"]) if v.get("stop") == "pct" else \
        {"or_mid": "mid-stop", "or_low": "low-stop"}.get(v.get("stop"), str(v.get("stop")))
    target = "%gR" % v["target_r"] if v.get("target_r") else "no-target"
    return "ORB%d %s %s%s%s" % (v["or_minutes"], stop, target, " vol%gx" % v["vol_x"] if v.get("vol_x") else "",
                                " cost-filter" if v.get("cost_filter") else "")


def rule_name(name, variants=None):
    """실험실 규칙 이름: 한국어 쪽은 파일 그대로, 영어 쪽은 표의 variant 로 다시 쓴다 (모르면 그대로)."""
    if _LANG[0] == "en" and variants and name in variants:
        return rule_text(variants[name])
    return name or ""


def en_won(s):
    return "KRW " + s[:-1] if s.endswith("원") else s


def flag_text(f):
    """journal.py 가 적은 어긴 것: 영어 쪽에서는 알려진 꼴만 옮긴다 (모르는 것은 그대로)."""
    if _LANG[0] != "en":
        return f
    m = re.match(r"^늦은 진입 (\d+)분$", f)
    if m:
        return "late entry (%s min)" % m.group(1)
    m = re.match(r"^수량 초과 \(손절 때 (.+), 한도 (.+)\)$", f)
    if m:
        return "oversized (loss at the stop %s, limit %s)" % (en_won(m.group(1)), en_won(m.group(2)))
    m = re.match(r"^손절 어김 \(손절가 (.+) 보다 (.+)원 아래에서 나옴\)$", f)
    if m:
        return "stop ignored (sold %s below the stop at %s)" % (m.group(2), m.group(1))
    m = re.match(r"^다음 날로 넘김 \((.+) 청산\)$", f)
    if m:
        return "held overnight (closed %s)" % m.group(1)
    m = re.match(r"^청산 시각 (.+) 를 넘김 \((.+) 청산\)$", f)
    if m:
        return "past the flat-by time %s (closed %s)" % m.groups()
    return f


def as_printed(what):
    """파일에서 옮긴 한국어 글의 이름표."""
    return tr("%s (파일 그대로)" % what[0], "%s (copied from the file, in Korean)" % what[1])


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def px(x):
    return krx.price_str(x) if x is not None else "-"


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


def t(x, y, s, size=13, fill=INK2, anchor="start", weight=400, cls=None):
    return ("<text x='%.1f' y='%.1f' font-size='%d' fill='%s' text-anchor='%s' font-weight='%d'%s>%s</text>"
            % (x, y, size, fill, anchor, weight, " class='%s'" % cls if cls else "", esc(s)))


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
         % (W, H, fan_id, esc(tr("재생 경로의 가격 범위. 표로 보기에 같은 숫자가 있습니다",
                                 "Price range of the replayed paths. The table view has the same numbers")))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1'/>" % (L, L + pw, Y(v), Y(v), GRID))
        s.append(t(L - 8, Y(v) + 4, px(v), 11, INK3, "end"))
    s.append("<polygon points='%s' fill='%s' fill-opacity='0.12'/>" % (area(4, 0), ACC))
    s.append("<polygon points='%s' fill='%s' fill-opacity='0.28'/>" % (area(3, 1), ACC))
    s.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='2' stroke-linejoin='round' "
             "stroke-linecap='round'/>" % (" ".join("%.1f,%.1f" % (X(j), Y(bands[j][2])) for j in range(n)), ACC))
    labels = []
    if target is not None:
        tr_ = pl.get("target_r")
        labels.append((target, tr("목표 %s%s", "target %s%s") % (px(target), " (%gR)" % tr_ if tr_ else "")))
    if stop is not None:
        labels.append((stop, tr("손절 %s", "stop %s") % px(stop)))
    for v, name in labels:
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
                 % (L, L + pw, Y(v), Y(v), INK))
        s.append(t(L + pw + 8, Y(v) + 4, name, 12, INK, "start", 700))
    if entry is not None:
        s.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s' stroke='#fff' stroke-width='2'/>" % (X(0), Y(entry), INK))
        s.append(t(X(0) + 10, Y(entry) - 10, tr("진입 %s", "entry %s") % px(entry), 12, INK, "start", 700))
    s.append("<text x='%.1f' y='%.1f' font-size='12' fill='%s' font-weight='700'>%s</text>"
             % (L + pw + 8, Y(bands[-1][2]) + 4, ACC, esc(tr("중앙값 %s", "median %s") % px(round(bands[-1][2])))))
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
        W, H, esc(tr("한쪽에 닿은 재생 중 목표 먼저 %s, 손절 먼저 %s", "Of the replays that touched a side: target first %s, "
                     "stop first %s") % (pct(share), pct(1 - share))))]
    wa = W * share
    segs = [(0, wa - 1, ACC, tr("목표 먼저 %s", "target first %s") % pct(share), "on-acc"),
            (wa + 1, W - wa - 1, INK3, tr("손절 먼저 %s", "stop first %s") % pct(1 - share), "on-grey")]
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
            s.append(t(x0, y + 18, label, 12, "#fff", "start", 700, tc))
    if be is not None:
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (bx, bx, y - 8, y + bh + 6, INK))
        label = tr("본전 %s", "break-even %s") % pct(be)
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
    reps = format(mc.get("replays") or 0, ",")
    if _LANG[0] == "en":
        title = "Rest of the day replayed %s times" % reps
        if mc.get("p_target") is not None and mc.get("p_stop") is not None:
            title += ": target first %s, stop first %s" % (pct(mc["p_target"], 1), pct(mc["p_stop"], 1))
    else:
        head = (tm.get("verdict") or "").split(":")[0].strip()
        title = "남은 장 %s번 재생: %s" % (reps, head) if head else "남은 장 %s번 재생" % reps
    out = ["<section><h3>%s</h3>" % esc(title)]
    pool = mc.get("pool_sessions")
    if pool:
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "지난 %s 거래일 (%s ~ %s) 의 같은 시각 5분봉을 뽑아 %s 까지 이어 붙인 경로입니다. "
            "예측이 아니라 그 거래일들의 움직임을 다시 쓴 것입니다.",
            "Each path strings together five-minute bars drawn from the same time of day in the last %s sessions "
            "(%s to %s), up to %s. Not a forecast: it reuses how those sessions moved.")
            % (pool, mc.get("pool_from") or "-", mc.get("pool_to") or "-", mc.get("until") or "-")))
    svg, data = fan_svg(tm, fan_id)
    if svg:
        out.append("<div class='legend'><span class='k area'></span>%s<span class='k area2'></span>%s"
                   "<span class='k line'></span>%s<span class='k dash'></span>%s</div>" % tuple(esc(x) for x in (
                       tr("경로의 90%", "90% of paths"), tr("가운데 절반", "middle half"), tr("중앙값", "median"),
                       tr("손절·목표", "stop and target"))))
        out.append("<div class='chart'>%s<div class='tip' hidden></div></div>%s" % (svg, data))
        rows = [(x, px(round(b[0])), px(round(b[1])), px(round(b[2])), px(round(b[3])), px(round(b[4])))
                for x, b in zip(mc["band_times"], mc["bands"])]
        out.append(details(tr("가격 띠를 표로 보기 (경로 %s개)", "See the price band as a table (%s paths)")
                           % format(mc.get("band_paths") or 0, ","),
                           table([tr("시각", "Time"), "5%", "25%", tr("중앙값", "Median"), "75%", "95%"], rows, "num")))
    else:
        out.append(skipped(tr("재생 경로의 가격 띠가 파일에 없어 이 그림은 뺐습니다.",
                              "The file has no price band for the replays, so this chart is left out.")))
    bar = touch_svg(mc)
    if bar:
        out.append("<div class='label'>%s</div><div class='chart'>%s</div>"
                   % (esc(tr("한쪽에 닿은 재생 중 먼저 닿은 쪽", "Of the replays that touched a side, which came first")), bar))
        out.append("<p class='note'>%s</p>" % esc(tr(
            "모든 재생 기준: 목표 먼저 %s · 손절 먼저 %s · 둘 다 닿지 않음 %s. 비용 뺀 평균 %+.3fR.",
            "All replays: target first %s · stop first %s · neither %s. Average %+.3fR after costs.")
            % (pct(mc.get("p_target") or 0, 1), pct(mc.get("p_stop") or 0, 1), pct(mc.get("p_neither") or 0, 1),
               float(mc.get("avg_R_net") or 0)) + same_bar_mc(mc)))
    if tm.get("verdict"):
        text = tm["verdict"]
        if _LANG[0] == "en" and tm.get("verdict_notes"):
            text = " ".join([text] + list(tm["verdict_notes"]))
        out.append(quote(as_printed(("타임머신이 낸 판정", "Time machine's verdict")), text))
    hist = tm.get("history") or {}
    block = history_block(hist)
    if hist.get("triggered") and not block:
        ci = hist.get("target_share_ci") or [None, None]
        line = tr("같은 규칙을 지난 %s 거래일에 다시 적용: 신호 %s번, 목표 %s · 손절 %s · 시간 청산 %s. 목표 비율 %s",
                  "The same rule on the past %s sessions: %s signals, target %s · stop %s · flat-by exit %s. "
                  "Target share %s") % (hist.get("sessions"), hist.get("triggered"), hist.get("target"), hist.get("stop"),
                                        hist.get("close"), pct(hist.get("target_share") or 0))
        if ci[0] is not None:
            line += tr(" (95%% 구간 %s~%s)", " (95%% CI %s to %s)") % (pct(ci[0]), pct(ci[1]))
        if _LANG[0] == "en" and hist.get("break_even_share") is not None:
            line += "; break-even %s" % pct(hist["break_even_share"])
        out.append("<p class='note'>%s.</p>" % esc(line))
    if _LANG[0] != "en":
        for note in tm.get("verdict_notes") or []:
            out.append("<p class='note'>%s</p>" % esc(note))
    out.append(block)
    out.append("</section>")
    return "".join(out)


def same_bar_mc(mc):
    """재생에서 한 5분봉이 손절과 목표에 다 닿은 비율 (타임머신은 손절로 센다). 예전 파일에는 없다."""
    if "same_bar_stop" not in mc:
        return ""
    if not mc["same_bar_stop"]:
        return tr(" 한 5분봉에서 손절과 목표가 다 닿은 재생은 없었습니다 (있으면 손절로 셉니다).",
                  " No replay had one 5-minute bar touch both stop and target (such replays count as stops).")
    return tr(" 한 5분봉에서 손절과 목표가 다 닿은 재생 %s 는 봉 안의 순서를 몰라 손절로 셌습니다. 모두 목표로 치면 목표 먼저 %s.",
              " %s of replays had one 5-minute bar touch both stop and target; the order inside the bar is unknown, so "
              "they count as stops. Counting them all as targets gives target first %s.") % (
        pct(mc.get("p_same_bar") or 0, 1), pct((mc.get("p_target") or 0) + (mc.get("p_same_bar") or 0), 1))


# ---------------------------------------------------------------- 그림: 같은 규칙을 지난 거래일에

OUTCOME_TM = {"target": ("목표", "target"), "stop": ("손절", "stop"), "close": ("시간 청산", "flat-by exit")}


def outcome_tm(code):
    pair = OUTCOME_TM.get(code)
    return tr(*pair) if pair else str(code)


def history_rows(hist):
    return sorted((x for x in hist.get("trades") or [] if x.get("R_net") is not None),
                  key=lambda x: (x.get("date") or "", x.get("time") or ""))


def history_svg(rows):
    """타임머신이 같은 규칙을 지난 거래일에 다시 적용한 거래마다 비용 뺀 R (날짜순 막대).
    목표는 초록, 손절은 회색, 시간 청산은 빈 막대 (색만으로 가르지 않게 모양도 다르다)."""
    lo, hi = r_range([x["R_net"] for x in rows])
    L, Rm, T, B, H = 46, 12, 12, 30, 230
    pw, ph = W - L - Rm, H - T - B
    n = len(rows)
    slot = pw / float(n)
    bw = max(3.0, min(12.0, slot * 0.6))

    def Y(v):
        return T + ph * (hi - v) / float(hi - lo)
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "같은 규칙을 지난 거래일에 다시 적용한 거래마다 비용 뺀 R", "R after costs for each trade of the same rule on past sessions")))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        s.append(t(L - 8, Y(v) + 4, "%g" % (v + 0.0), 11, INK3, "end"))
    for i, x in enumerate(rows):
        cx = L + slot * (i + 0.5)
        y0, y1 = sorted((Y(0), Y(x["R_net"])))
        tip = "%s %s %s: %+.2fR" % (x.get("date") or "", x.get("time") or "", outcome_tm(x.get("outcome")), x["R_net"])
        if x.get("outcome") in ("target", "stop"):
            s.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='%.1f' fill='%s'><title>%s</title></rect>"
                     % (cx - bw / 2.0, y0, bw, max(y1 - y0, 1.0), min(2.0, bw / 2.0),
                        ACC if x["outcome"] == "target" else INK3, esc(tip)))
        else:
            s.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='%.1f' fill='#fff' stroke='%s' "
                     "stroke-width='1.5'><title>%s</title></rect>"
                     % (cx - bw / 2.0 + 0.75, y0 - 1.5 if y1 - y0 < 3 else y0 + 0.75, bw - 1.5, max(y1 - y0 - 1.5, 3.0),
                        min(2.0, bw / 2.0), INK3, esc(tip)))
    s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
             % (L, L + pw, Y(0), Y(0), INK))
    for i in sorted(set(int(round(v)) for v in ticks(0, n - 1, 6))):
        s.append(t(L + slot * (i + 0.5), T + ph + 18, (rows[i].get("date") or "")[5:], 11, INK3, "middle"))
    s.append("</svg>")
    return "".join(s)


def share_side(hist):
    """목표 비율의 95% 구간이 본전 비율에 대해 어디 있나: 'in' | 'above' | 'below' | None."""
    ci, be = hist.get("target_share_ci"), hist.get("break_even_share")
    if not ci or be is None or hist.get("target_share") is None:
        return None
    return "in" if ci[0] <= be <= ci[1] else "above" if ci[0] > be else "below"


def share_svg(hist):
    """목표 비율 (목표 / (목표 + 손절)) 의 점과 95% 구간, 본전 비율의 세로선."""
    sh, (a, b), be = hist["target_share"], hist["target_share_ci"], hist["break_even_share"]
    L, Rm, H, y = 16, 16, 100, 58
    pw = W - L - Rm

    def X(v):
        return L + pw * v
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "목표 비율 %s, 95%% 구간 %s~%s, 본전 %s", "Target share %s, 95%% CI %s to %s, break-even %s")
        % (pct(sh), pct(a), pct(b), pct(be))))]
    for k in range(6):
        v = k / 5.0
        s.append("<line x1='%.1f' x2='%.1f' y1='30' y2='%d' stroke='%s'/>" % (X(v), X(v), y + 16, GRID))
        s.append(t(X(v), H - 6, pct(v), 11, INK3, "start" if k == 0 else "end" if k == 5 else "middle"))
    s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(a), X(b), y, y, ACC))
    for c in (a, b):
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(c), X(c), y - 7, y + 7, ACC))
    s.append("<line x1='%.1f' x2='%.1f' y1='24' y2='%d' stroke='%s' stroke-width='2'/>" % (X(be), X(be), y + 16, INK))
    label = tr("본전 %s (비용 전)", "break-even %s (before costs)") % pct(be)
    anchor = "start" if X(be) < 90 else "end" if X(be) > W - 90 else "middle"
    s.append(t(X(be), 16, label, 12, INK, anchor, 700))
    s.append("<circle cx='%.1f' cy='%d' r='6' fill='%s' stroke='#fff' stroke-width='2'><title>%s</title></circle>"
             % (X(sh), y, ACC, esc(tr("목표 비율 %s (95%% 구간 %s~%s)", "target share %s (95%% CI %s to %s)")
                                   % (pct(sh), pct(a), pct(b)))))
    s.append(t(X(b) + 10, y + 4, tr("목표 비율 %s", "target share %s") % pct(sh), 12, INK, "start", 700)
             if X(b) + 120 < W else t(X(a) - 10, y + 4, tr("목표 비율 %s", "target share %s") % pct(sh), 12, INK, "end", 700))
    s.append("</svg>")
    return "".join(s)


def history_block(hist):
    """같은 규칙을 지난 거래일에: 거래마다 R 막대, 목표 비율과 본전, 표. 거래가 MIN_TREND 건 미만이면 빈 글."""
    rows = history_rows(hist)
    if len(rows) < MIN_TREND:
        return ""
    title = tr("같은 규칙을 지난 %s 거래일에: %d건, 비용 뺀 평균 %+.3fR",
               "The same rule on the past %s sessions: %d trades, %+.3fR on average after costs") % (
        hist.get("sessions"), len(rows), hist.get("avg_R_net") if hist.get("avg_R_net") is not None else 0)
    ci = hist.get("avg_R_net_ci")
    if ci:
        title += tr(" (95%% 구간 %+.3f ~ %+.3f)", " (95%% CI %+.3f to %+.3f)") % tuple(ci)
    out = ["<h3>%s</h3>" % esc(title)]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "신호 %s번: 목표 %s · 손절 %s · 시간 청산 %s. 가로축은 거래 순서(날짜순)이고 막대 하나가 거래 하나입니다.",
        "%s signals: target %s · stop %s · flat-by exit %s. Across: trades in date order, one bar per trade.")
        % (hist.get("triggered"), hist.get("target"), hist.get("stop"), hist.get("close"))))
    out.append("<div class='legend'><span class='k bar'></span>%s<span class='k bar grey'></span>%s"
               "<span class='k bar hollow'></span>%s<span class='k dash'></span>%s</div>" % tuple(esc(x) for x in (
                   tr("목표", "target"), tr("손절", "stop"), tr("시간 청산", "flat-by exit"), "0R")))
    out.append("<div class='chart'>%s</div>" % history_svg(rows))
    sb = hist.get("same_bar") or {}
    if sb.get("minutes"):
        # 타임머신이 같은 5분봉 안의 순서를 1분봉으로 가린 건수 (파일 값 그대로)
        if sb.get("bars"):
            line = tr("한 5분봉에서 손절과 목표가 다 닿은 거래 %d건: 1분봉으로 목표 %d, 손절 %d, 못 가려 손절로 센 것 %d.",
                      "%d trades had one 5-minute bar touch both stop and target: by 1-minute bars %d target, %d stop, "
                      "%d left unresolved and counted as stops.") % (sb["bars"], sb["target"], sb["stop"], sb["unresolved"])
        else:
            line = tr("한 5분봉에서 손절과 목표가 다 닿은 거래는 없었습니다 (있으면 1분봉으로 먼저 닿은 쪽을 가립니다).",
                      "No trade had one 5-minute bar touch both stop and target (such bars are settled with 1-minute bars).")
        out.append("<p class='note'>%s</p>" % esc(line))
    side = share_side(hist)
    if side:
        sh, (a, b), be = hist["target_share"], hist["target_share_ci"], hist["break_even_share"]
        if side == "in":
            head = tr("목표 비율 %s: 95%% 구간 %s~%s 가 본전 %s 를 포함해 본전과 구별되지 않습니다",
                      "Target share %s: its 95%% CI (%s to %s) includes break-even (%s), so it cannot be told apart "
                      "from break-even") % (pct(sh), pct(a), pct(b), pct(be))
        else:
            head = tr("목표 비율 %s: 95%% 구간 %s~%s 전체가 본전 %s %s",
                      "Target share %s: its whole 95%% CI (%s to %s) is %s break-even (%s)")
            head = head % ((pct(sh), pct(a), pct(b), pct(be), "위" if side == "above" else "아래") if _LANG[0] != "en"
                           else (pct(sh), pct(a), pct(b), "above" if side == "above" else "below", pct(be)))
        out.append("<div class='label'>%s</div>" % esc(head))
        out.append("<p class='note'>%s</p>" % esc(tr(
            "목표 비율 = 목표 ÷ (목표 + 손절), 시간 청산은 뺍니다. 본전 = 1 ÷ (1 + 목표 R), 비용을 빼기 전 기준입니다.",
            "Target share = target ÷ (target + stop); flat-by exits are left out. Break-even = 1 ÷ (1 + target R), "
            "before costs.")))
        out.append("<div class='chart'>%s</div>" % share_svg(hist))
    out.append(details(tr("지난 거래일 거래 %d건을 표로 보기", "See the %d past trades as a table") % len(rows), table(
        [tr("날짜", "Date"), tr("신호", "Signal"), tr("진입", "Entry"), tr("손절", "Stop"), tr("목표", "Target"),
         tr("결과", "Outcome"), "R", tr("R (비용 뺀)", "R after costs")],
        [(x.get("date"), x.get("time"), px(x.get("entry")), px(x.get("stop")), px(x.get("target")),
          outcome_tm(x.get("outcome")), "%+.2f" % x["R"] if x.get("R") is not None else "-", "%+.2f" % x["R_net"])
         for x in rows], "num")))
    return "".join(out)


# ---------------------------------------------------------------- 그림: 수량 한도

def limits_svg(limits):
    rows = sorted(limits, key=lambda r: r.get("shares") or 0)
    top = max([r.get("shares") or 0 for r in rows] + [1])
    L = max([96] + [text_w(limit_name(r.get("name")), 13) + 14 for r in rows])
    rh, bh = 40, 20
    bw = W - L - 140
    H = rh * len(rows) + 4
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("한도별로 살 수 있는 수량. 가장 작은 것이 수량을 정합니다",
                     "Shares each limit allows. The smallest one sets the size")))]
    for k, r in enumerate(rows):
        y = k * rh + 6
        bind = bool(r.get("binds"))
        w = max(bw * (r.get("shares") or 0) / float(top), 2)
        col = ACC if bind else MUTE
        name = limit_name(r.get("name"))
        s.append(t(0, y + 15, name, 13, INK if bind else INK2, "start", 700 if bind else 400))
        s.append("<path d='M%d,%d h%.1f a4,4 0 0 1 4,4 v%d a4,4 0 0 1 -4,4 h-%.1f z' fill='%s'><title>%s</title></path>"
                 % (L, y, max(w - 4, 0), bh - 8, max(w - 4, 0), col, esc("%s: %s" % (name, shares(r.get("shares"))))))
        s.append(t(L + w + 8, y + 15, shares(r.get("shares")) + (tr(" · 수량을 정함", " · sets the size") if bind else ""),
                   13, INK if bind else INK2, "start", 700 if bind else 400))
    s.append("</svg>")
    return "".join(s)


def size_section(sz):
    limits = sz.get("limits") or []
    qty = sz.get("qty")
    bound = limit_name(sz.get("bound_by") or "")
    if limits:
        title = tr("수량 %s주: 한도 %d개 중 '%s' 이 정했습니다", "%s shares: of %d limits, '%s' set the size") % (
            format(qty or 0, ","), len(limits), bound)
    else:
        title = shares(qty)
    out = ["<section><h3>%s</h3>" % esc(title)]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "주당 위험 (진입가에서 손절가까지) 에 손절 때 비용을 더해, 거래당 최대 손실 안에 드는 만큼만 삽니다. "
        "종목 한도, 주문 한도, 현금도 함께 재고 가장 작은 수량을 씁니다.",
        "Risk per share (entry to stop) plus the costs at the stop decides how many shares fit inside the max loss per "
        "trade. The per-stock cap, the per-order cap and cash are checked too; the smallest count wins.")))
    if limits:
        out.append("<div class='chart'>%s</div>" % limits_svg(limits))
        ordered = sorted(limits, key=lambda r: r.get("shares") or 0)
        if _LANG[0] == "en":
            body = table(["Limit", "Amount", "Shares"],
                         [(limit_name(r.get("name")), won(r.get("krw") or 0), shares(r.get("shares"))) for r in ordered])
        else:
            body = table(["한도", "금액", "수량", "계산"],
                         [(r.get("name"), won(r.get("krw") or 0), shares(r.get("shares")), r.get("how") or "")
                          for r in ordered])
        out.append(details(tr("한도 계산을 표로 보기", "See the limits as a table"), body))
    else:
        out.append(skipped(tr("한도 표가 파일에 없어 그림은 뺐습니다 (수량 계산을 다시 돌리면 생깁니다).",
                              "The file has no limits table, so the chart is left out (rerun the sizing to get one).")))
    if sz.get("stop_slippage_per_share"):
        out.append("<p class='note'>%s</p>" % esc(tr("손절 때 호가창 밀림을 주당 %.1f원으로 어림해 손실에 넣었습니다.",
                                                     "Order-book slippage at the stop, estimated at KRW %.1f a share, "
                                                     "is included in the loss.") % float(sz["stop_slippage_per_share"])))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 위험 점검

def risk_section(res):
    verdict = res.get("verdict") or "-"
    reasons, warns, info = res.get("reasons") or [], res.get("warnings") or [], res.get("info") or []
    if verdict == "PASS":
        title = tr("위험 점검 PASS: 막는 이유 없음, 주의 %d건" % len(warns),
                   "Risk check PASS: nothing blocks it, %s" % plural(len(warns), "warning"))
    else:
        title = tr("위험 점검 %s: 막는 이유 %d개" % (verdict, len(reasons)),
                   "Risk check %s: %s" % (verdict, plural(len(reasons), "blocking reason")))
    out = ["<section><h3>%s</h3>" % esc(title)]
    badge = "<span class='badge %s'>%s %s</span>" % ("pass" if verdict == "PASS" else "block",
                                                     "✓" if verdict == "PASS" else "✕", esc(verdict))
    out.append("<p>%s</p>" % badge)
    for label, items in ((("막는 이유", "Blocking reasons"), reasons), (("주의", "Warnings"), warns),
                         (("확인한 것", "Checked"), info)):
        if items:
            name = label[0] if _LANG[0] != "en" else as_printed(label)
            out.append("<div class='label'>%s</div><ul>%s</ul>" % (esc(name), "".join("<li>%s</li>" % esc(x) for x in items)))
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
REASONS_EN = {"stop": "stop", "target": "target", "flat": "flat-by time", "gap": "gap", "manual": "by hand"}


def reason_text(code):
    if not code:
        return ""
    return tr(REASONS.get(code, code), REASONS_EN.get(code, code))


def journal_section(rows, cfg):
    if not rows:
        return ""
    jm = journal_module()
    s, ev = jm.summarize(rows, cfg)
    if s.get("closed"):
        title = tr("거래 일지: 닫힌 거래 %d건, 비용 뺀 손익 %s" % (s["closed"], signed_won(s.get("pnl_net") or 0)),
                   "Journal: %s, %s after costs" % (plural(s["closed"], "closed trade"), signed_won(s.get("pnl_net") or 0)))
        if s.get("avg_R_net") is not None:
            title += tr(" (평균 %+.2fR)", " (average %+.2fR)") % s["avg_R_net"]
    else:
        title = tr("거래 일지: 열린 거래 %d건" % s.get("open", 0), "Journal: %s" % plural(s.get("open", 0), "open trade"))
    out = ["<section><h3>%s</h3>" % esc(title)]
    if len(rows) > 12:
        out.append(details(tr("거래 %d건을 표로 보기", "See all %d trades as a table") % len(rows), journal_table(rows, cfg)))
    else:
        out.append(journal_table(rows, cfg))
    if s.get("closed", 0) < 20:
        out.append("<p class='note'>%s</p>" % esc(tr(
            "거래 몇 건으로는 규칙이 좋은지 나쁜지 알 수 없습니다. 재생과 실험실이 여러 거래일로 따집니다.",
            "A few trades cannot tell you whether the rule is good. The replays and the lab test it over many sessions.")))
    out.append("</section>")
    return "".join(out)


def week_of(day):
    d = datetime.date.fromisoformat(day)
    return d - datetime.timedelta(days=d.weekday())


def closed_in_order(rows, cfg):
    """닫혔고 R 을 잴 수 있는 거래를 날짜·진입 시각 순으로: [(줄, 평가)]."""
    jm = journal_module()
    pairs = [(r, jm.evaluate(r, cfg)) for r in rows]
    pairs = [(r, e) for r, e in pairs if e["closed"] and e.get("R_net") is not None]
    return sorted(pairs, key=lambda x: (x[0].get("date") or "", x[0].get("entry_time") or ""))


def cum_svg(pairs):
    """비용 뺀 R 누적: 모든 거래 (초록) 와 어긴 것 없는 거래만 (회색)."""
    n = len(pairs)
    allc, clean = [0.0], [0.0]
    for _, e in pairs:
        allc.append(allc[-1] + e["R_net"])
        clean.append(clean[-1] + (0.0 if e["flags"] else e["R_net"]))
    lo, hi = r_range(allc + clean)
    L, Rm, T, B, H = 46, 170, 12, 30, 260
    pw, ph = W - L - Rm, H - T - B

    def X(i):
        return L + pw * i / float(n)

    def Y(v):
        return T + ph * (hi - v) / float(hi - lo)
    sv = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("거래마다 더한 비용 뺀 R", "Cumulative R after costs, trade by trade")))]
    for v in ticks(lo, hi, 5):
        sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        sv.append(t(L - 8, Y(v) + 4, "%g" % (v + 0.0), 11, INK3, "end"))
    sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
              % (L, L + pw, Y(0), Y(0), INK))
    for series, col in ((clean, INK3), (allc, ACC)):
        sv.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='2' stroke-linejoin='round' "
                  "stroke-linecap='round'/>" % (" ".join("%.1f,%.1f" % (X(i), Y(v)) for i, v in enumerate(series)), col))
    for i, (r, e) in enumerate(pairs, 1):
        tip = "%s %s: %+.2fR%s" % (r.get("date"), r.get("entry_time") or "", e["R_net"],
                                   (" (" + "; ".join(flag_text(f) for f in e["flags"]) + ")") if e["flags"] else "")
        hollow = bool(e["flags"])
        sv.append("<circle cx='%.1f' cy='%.1f' r='%s' fill='%s' stroke='%s' stroke-width='%s'><title>%s</title></circle>"
                  % (X(i), Y(allc[i]), "4" if hollow else "2.5", "#fff" if hollow else ACC, ACC, "2" if hollow else "0",
                     esc(tip)))
    ends = sorted([(Y(allc[-1]), tr("모든 거래 %+.1fR", "all trades %+.1fR") % allc[-1], ACC),
                   (Y(clean[-1]), tr("어긴 것 없는 거래만 %+.1fR", "rule-following only %+.1fR") % clean[-1], INK2)])
    if abs(ends[0][0] - ends[1][0]) < 16:
        ends[1] = (ends[0][0] + 16, ends[1][1], ends[1][2])
    for y, label, col in ends:
        sv.append(t(L + pw + 8, y + 4, label, 12, col if col != ACC else INK, "start", 700))
    sv.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, T + ph, T + ph, LINE))
    for i in ticks(0, n, 6):
        sv.append(t(X(i), T + ph + 18, "%d" % i, 11, INK3, "middle"))
    sv.append("</svg>")
    return "".join(sv), allc[-1], clean[-1]


def weeks_svg(pairs):
    """주마다 거래 수 (연한 회색) 와 그중 어긴 것이 있는 거래 (초록)."""
    by = {}
    for r, e in pairs:
        w = week_of(r["date"])
        a, b = by.get(w, (0, 0))
        by[w] = (a + 1, b + (1 if e["flags"] else 0))
    weeks = sorted(by)
    top = max(a for a, _ in by.values())
    L, T, B, H = 30, 14, 30, 190
    pw, ph = W - L - 10, H - T - B
    slot = pw / float(len(weeks))
    bw = min(34.0, slot * 0.7)

    def Y(v):
        return T + ph * (1 - v / float(top))
    sv = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("주마다 거래 수와 어긴 것이 있는 거래 수", "Trades per week and trades that broke a rule")))]
    for v in ticks(0, top, 4):
        sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        sv.append(t(L - 6, Y(v) + 4, "%g" % v, 11, INK3, "end"))
    for k, w in enumerate(weeks):
        a, b = by[w]
        x = L + slot * k + (slot - bw) / 2.0
        label = tr("%s 주: 거래 %d건, 어긴 것 있음 %d건", "week of %s: %d trades, %d broke a rule") % (w.strftime("%m-%d"), a, b)
        sv.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='4' fill='%s'><title>%s</title></rect>"
                  % (x, Y(a), bw, T + ph - Y(a), LINE, esc(label)))
        if b:
            sv.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='4' fill='%s'><title>%s</title></rect>"
                      % (x + 4, Y(b), bw - 8, T + ph - Y(b), ACC, esc(label)))
        if k % max(1, len(weeks) // 7) == 0:
            sv.append(t(x + bw / 2.0, T + ph + 18, w.strftime("%m-%d"), 11, INK3, "middle"))
    sv.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, T + ph, T + ph, LINE))
    sv.append("</svg>")
    return "".join(sv)


def costs_svg(s):
    """비용 전 손익 -> 낸 비용 -> 비용 뺀 손익 (원)."""
    g, c, n = float(s.get("pnl_gross") or 0), float(s.get("costs") or 0), float(s.get("pnl_net") or 0)
    lo, hi = min(0.0, g, n, g - c), max(0.0, g, n)
    pad = (hi - lo) * 0.12 or 1
    lo, hi = lo - (pad if lo < 0 else 0), hi + pad
    L, T, B, H = 70, 26, 50, 240
    pw, ph = W - L - 20, H - T - B
    bw = pw / 3.0 * 0.5

    def Y(v):
        return T + ph * (hi - v) / float(hi - lo)
    sv = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("비용 전 손익, 낸 비용, 비용 뺀 손익", "Profit before costs, costs paid, profit after costs")))]
    for v in ticks(lo, hi, 4):
        sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        sv.append(t(L - 8, Y(v) + 4, format(int(round(v)), ","), 11, INK3, "end"))
    sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
              % (L, L + pw, Y(0), Y(0), INK))
    bars = [(tr("비용 전 손익", "before costs"), 0.0, g, INK3), (tr("낸 비용", "costs paid"), g, g - c, MUTE),
            (tr("비용 뺀 손익", "after costs"), 0.0, n, ACC)]
    for k, (name, a, b, col) in enumerate(bars):
        x = L + pw / 3.0 * k + (pw / 3.0 - bw) / 2.0
        y0, y1 = min(Y(a), Y(b)), max(Y(a), Y(b))
        value = signed_won(b - a) if k == 1 else signed_won(b)
        sv.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='4' fill='%s'><title>%s</title></rect>"
                  % (x, y0, bw, max(y1 - y0, 1), col, esc("%s %s" % (name, value))))
        below = (b - a) < 0           # 음수 막대는 숫자를 막대 아래에 (0 선과 겹치지 않게)
        sv.append(t(x + bw / 2.0, y1 + 16 if below else y0 - 8, value, 12, INK, "middle", 700))
        sv.append(t(x + bw / 2.0, T + ph + 40, name, 12, INK2, "middle"))
        if k == 0:
            sv.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-dasharray='2 3'/>"
                      % (x + bw, x + pw / 3.0 + (pw / 3.0 - bw) / 2.0, Y(g), Y(g), INK3))
    sv.append("</svg>")
    return "".join(sv)


def journal_table(pairs_or_rows, cfg):
    jm = journal_module()
    out = []
    for r in pairs_or_rows:
        e = jm.evaluate(r, cfg)
        entry = "%s (%s)" % (px(r.get("entry_price")), r.get("entry_time") or "-")
        if r.get("plan_entry"):
            entry += tr(", 계획 %s", ", plan %s") % px(r["plan_entry"])
        if e.get("closed"):
            ex = "%s (%s)" % (px(r.get("exit_price")), ", ".join(x for x in (r.get("exit_time"), reason_text(r.get("reason"))) if x))
            pnl = signed_won(e.get("pnl_net") or 0)
            rr = "%+.2f" % e["R_net"] if e.get("R_net") is not None else "-"
        else:
            ex, pnl, rr = tr("열림", "open"), "-", "-"
        out.append((r.get("date") or "-", "%s %s" % (r.get("symbol") or "", stock_name(r.get("name"))),
                    shares(r.get("qty")), entry, ex, pnl, rr,
                    "; ".join(flag_text(f) for f in e.get("flags") or []) or tr("없음", "none")))
    return table([tr("날짜", "Date"), tr("종목", "Stock"), tr("수량", "Qty"), tr("진입", "Entry"), tr("청산", "Exit"),
                  tr("비용 뺀 손익", "P&L after costs"), tr("R (비용 뺀)", "R after costs"), tr("어긴 것", "Broken rules")],
                 out, "num")


def journal_trend_section(rows, cfg, example=False):
    """닫힌 거래가 MIN_TREND 건 이상이면 추이 그림 셋. 아니면 빈 글."""
    pairs = closed_in_order(rows, cfg)
    if len(pairs) < MIN_TREND:
        return ""
    jm = journal_module()
    s, _ = jm.summarize(rows, cfg)
    svg, total, clean = cum_svg(pairs)
    broke = [e for _, e in pairs if e["flags"]]
    prefix = tr("예시 일지 (합성)", "Example journal (synthetic)") if example else tr("거래 일지 추이", "Journal over time")
    title = tr("%s %d건: 비용 뺀 R 합계 %+.1f, 어긴 것이 있는 %d건이 그중 %+.1f",
               "%s, %d trades: %+.1fR after costs in total; the %d trades that broke a rule account for %+.1fR") % (
        prefix, len(pairs), total, len(broke), total - clean)
    out = ["<section><h2>%s</h2>" % esc(title)]
    if example:
        out.append("<div class='box'>%s</div>" % esc(tr(NOTE_EXAMPLE,
            "The example journal is synthetic. Each trade is one the time machine got by applying the same rule to "
            "past sessions; six late entries, two ignored stops and one missed flat-by time were mixed in on purpose. "
            "These are not real trades.")))
    out.append("<h3>%s</h3>" % esc(tr("거래마다 더한 비용 뺀 R", "Cumulative R after costs, trade by trade")))
    out.append("<p class='sub'>%s</p>" % esc(tr("가로축은 거래 순서(날짜순), 세로축은 그때까지 더한 R 입니다. 점에 마우스를 올리면 그 거래가 나옵니다.",
                                                 "Across: trades in date order. Up: R added up so far. Hover a dot to see the trade.")))
    out.append("<div class='legend'><span class='k line'></span>%s<span class='k line grey'></span>%s</div>" % (
        esc(tr("모든 거래 (빈 점은 어긴 것이 있는 거래)", "all trades (hollow dots broke a rule)")),
        esc(tr("어긴 것 없는 거래만 더함", "only trades that followed the rules"))))
    out.append("<div class='chart'>%s</div>" % svg)
    items = [(tr("늦은 진입", "Late entries"), s.get("late", {}).get("count", 0),
              tr("신호 %d분 뒤 넘어 산 것", "bought more than %d min after the signal") % journal_module().LATE_MINUTES),
             (tr("손절 어김", "Stops ignored"), s.get("stop_breaches", {}).get("count", 0),
              tr("더 잃은 돈 %s", "%s extra loss") % won(s.get("stop_breaches", {}).get("extra_loss", 0))),
             (tr("청산 시각 넘김", "Flat-by missed"), s.get("flat_violations", 0), tr("정리 시각 뒤에 판 것", "sold after the flat-by time")),
             (tr("수량 초과", "Oversized"), s.get("oversize", 0), tr("최대 손실 한도를 넘는 수량", "more shares than the max loss allows"))]
    out.append("<div class='tiles'>%s</div>" % "".join(
        "<div class='tile'><div class='tl'>%s</div><div class='tv'>%s</div><div class='ts'>%s</div></div>"
        % (esc(a), esc(tr("%d건", "%d") % b), esc(c)) for a, b, c in items))
    out.append("<h3>%s</h3>" % esc(tr("주마다 거래 수, 그중 어긴 것이 있는 거래", "Trades per week, and those that broke a rule")))
    out.append("<div class='legend'><span class='k bar light'></span>%s<span class='k bar'></span>%s</div>" % (
        esc(tr("거래", "trades")), esc(tr("어긴 것이 있는 거래", "broke a rule"))))
    out.append("<div class='chart'>%s</div>" % weeks_svg(pairs))
    if s.get("closed"):
        share = (float(s["costs"]) / s["pnl_gross"]) if s.get("pnl_gross") and s["pnl_gross"] > 0 else None
        head = tr("비용이 가져간 돈 %s", "Costs took %s") % won(s.get("costs") or 0)
        if share is not None:
            head += tr(" (비용 전 이익의 %s)", " (%s of the profit before costs)") % pct(share)
        out.append("<h3>%s</h3>" % esc(head))
        out.append("<div class='chart'>%s</div>" % costs_svg(s))
    if example:             # 본인 일지는 위 거래 일지 절에 표가 이미 있다
        out.append(details(tr("거래 %d건을 표로 보기", "See all %d trades as a table") % len(rows), journal_table(rows, cfg)))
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
    placed = []
    for v in vals:
        level = 0
        while any(abs(X(v) - X(u)) < 11 and lv == level for u, lv in placed):
            level += 1
        placed.append((v, level))
    step = 10
    base = 40 + step * max(lv for _, lv in placed)
    rows_y = [base, base + 78, base + 144]
    axis = base + 170
    H = axis + 38
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "규칙별 비용 뺀 평균 R 과 고른 규칙의 성적", "Average R after costs per rule, and how the picked rules did")))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%.1f' x2='%.1f' y1='4' y2='%d' stroke='%s'/>" % (X(v), X(v), axis, GRID))
        s.append(t(X(v), axis + 20, "%g" % (v + 0.0), 11, INK3, "middle"))
    s.append("<line x1='%.1f' x2='%.1f' y1='4' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
             % (X(0), X(0), axis, INK))
    s.append(t(X(0) + 6, 16, tr("0 보다 큰 쪽 (남는 규칙)", "above 0 (rules that make money)"), 11, INK2))
    s.append(t(L, 16, tr("전 기간, 거래가 난 규칙 %d개 (점 하나가 규칙 하나)",
                         "Whole period, %d rules that traded (one dot per rule)") % len(vals), 13, INK, "start", 700))
    for v, level in placed:
        s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='#fff' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(v), rows_y[0] - level * step, INK2, esc("%+.3fR" % v)))
    if oos.get("chosen_train_avg_R_net") is not None:
        v = oos["chosen_train_avg_R_net"]
        s.append(t(L, rows_y[1] - 22, tr("고른 규칙, 고를 때 (학습 기간 평균)", "Picked rules, when picked (train average)"),
                   13, INK, "start", 700))
        s.append("<circle cx='%.1f' cy='%d' r='6' fill='#fff' stroke='%s' stroke-width='2.5'/>" % (X(v), rows_y[1], ACC))
        s.append(t(X(v) + 12, rows_y[1] + 4, "%+.3f" % v, 12, INK))
    if oos.get("avg_R_net") is not None:
        v = oos["avg_R_net"]
        s.append(t(L, rows_y[2] - 22, tr("고른 규칙, 확인할 때 (시험 기간 %d건%s)", "Picked rules, when checked (%d test trades%s)")
                   % (oos.get("trades") or 0, tr(", 95% 구간", ", 95% CI") if oos.get("ci") else ""), 13, INK, "start", 700))
        end = X(v)
        if oos.get("ci"):
            a, b = oos["ci"]
            s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(a), X(b), rows_y[2], rows_y[2], ACC))
            for c in (a, b):
                s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (X(c), X(c), rows_y[2] - 7, rows_y[2] + 7, ACC))
            end = X(b)
        s.append("<circle cx='%.1f' cy='%d' r='6' fill='%s' stroke='#fff' stroke-width='2'/>" % (X(v), rows_y[2], ACC))
        s.append(t(end + 10, rows_y[2] + 4, "%+.3f" % v, 12, INK))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append("</svg>")
    return "".join(s)


def zero_axis(s, X, lo, hi, y0, y1, label_y):
    """눈금선, 눈금 글자, 0 의 점선."""
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s'/>" % (X(v), X(v), y0, y1, GRID))
        s.append(t(X(v), label_y, "%g" % (v + 0.0), 11, INK3, "middle"))
    s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
             % (X(0), X(0), y0, y1, INK))


def r_range(vals):
    lo, hi = min(vals + [0.0]), max(vals + [0.0])
    pad = (hi - lo) * 0.08 or 0.1
    return lo - pad, hi + pad


def folds_svg(folds, variants=None):
    """워크포워드마다 고른 규칙의 학습 평균 R (빈 점) 과 시험 평균 R (찬 점)."""
    rows = [f for f in folds if f.get("rule") and f.get("train_avg_R_net") is not None
            and f.get("test_avg_R_net") is not None]
    if not rows:
        return None
    lo, hi = r_range([f["train_avg_R_net"] for f in rows] + [f["test_avg_R_net"] for f in rows])
    right = [tr("%+.3f, %d건", "%+.3f, %d trades") % (f["test_avg_R_net"], f.get("test_trades") or 0) for f in rows]
    L, Rm, top, rh = 250, max([96] + [text_w(x, 12) + 24 for x in right]), 34, 50
    pw = W - L - Rm
    H = top + rh * len(rows) + 28

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("워크포워드마다 고를 때와 확인할 때의 비용 뺀 평균 R", "Train and test average R after costs per round")))]
    zero_axis(s, X, lo, hi, top - 8, top + rh * len(rows), top + rh * len(rows) + 18)
    s.append("<circle cx='%d' cy='10' r='5' fill='#fff' stroke='%s' stroke-width='2.5'/>" % (L + 6, ACC))
    s.append(t(L + 16, 14, tr("고를 때 (학습 기간)", "when picked (train)"), 12, INK2))
    s.append("<circle cx='%d' cy='10' r='5' fill='%s'/>" % (L + 176, ACC))
    s.append(t(L + 186, 14, tr("확인할 때 (시험 기간)", "when checked (test)"), 12, INK2))
    for i, f in enumerate(rows):
        y = top + rh * i + rh / 2.0
        a, b = f["train_avg_R_net"], f["test_avg_R_net"]
        s.append(t(0, y - 6, tr("%s ~ %s", "%s to %s") % tuple(f.get("test") or ["-", "-"]), 11, INK3))
        s.append(t(0, y + 11, rule_name(f["rule"], variants), 12, INK))
        s.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2'/>" % (X(a), X(b), y, y, MUTE))
        s.append("<circle cx='%.1f' cy='%.1f' r='6' fill='#fff' stroke='%s' stroke-width='2.5'><title>%s</title></circle>"
                 % (X(a), y, ACC, esc(tr("고를 때 %+.3f", "when picked %+.3f") % a)))
        s.append("<circle cx='%.1f' cy='%.1f' r='6' fill='%s' stroke='#fff' stroke-width='2'><title>%s</title></circle>"
                 % (X(b), y, ACC, esc(tr("확인할 때 %+.3f (%d건)", "when checked %+.3f (%d trades)") % (b, f.get("test_trades") or 0))))
        s.append(t(L + pw + 12, y + 4, right[i], 12, INK))
    s.append("</svg>")
    return "".join(s)


def stop_label(v):
    if v.get("stop") == "pct":
        return tr("진입가 아래 %g%%", "%g%% below entry") % v.get("pct", 0)
    return {"or_mid": tr("범위 중간값", "range midpoint"), "or_low": tr("범위 저가", "range low")}.get(v.get("stop"), str(v.get("stop")))


def knob_dims():
    """규칙을 이루는 선택 다섯: (열쇠, 이름, 값 -> 글)."""
    return [("or_minutes", tr("시가 범위", "Opening range"), lambda v: tr("%d분", "%d min") % v["or_minutes"]),
            ("stop", tr("손절", "Stop"), stop_label),
            ("target_r", tr("목표", "Target"), lambda v: "%gR" % v["target_r"] if v.get("target_r") else tr("목표 없음", "none")),
            ("vol_x", tr("거래량 조건", "Volume filter"),
             lambda v: tr("범위 평균의 %g배 이상", "%gx the range average") % v["vol_x"] if v.get("vol_x") else tr("없음", "none")),
            ("cost_filter", tr("비용 필터", "Cost filter"), lambda v: tr("켬", "on") if v.get("cost_filter") else tr("끔", "off"))]


def knob_groups(table_):
    """[(이름, [(값 글, [비용 뺀 평균 R, ...], [규칙 이름, ...])])]: 값이 둘 이상인 선택만."""
    traded = [r for r in table_ if r.get("trades") and r.get("avg_R_net") is not None and r.get("variant")]
    out = []
    for key, title, fmt in knob_dims():
        order, groups = [], {}
        for r in traded:
            k = r["variant"].get(key)
            if k not in groups:
                order.append(k)
                groups[k] = (fmt(r["variant"]), [], [])
            groups[k][1].append(r["avg_R_net"])
            groups[k][2].append(rule_name(r.get("rule") or "", {r.get("rule"): r["variant"]}))
        if len(order) > 1:
            out.append((title, [groups[k] for k in order]))
    return out


def knobs_svg(groups):
    vals = [v for _, rows in groups for _, vs, _ in rows for v in vs]
    if not vals:
        return None
    lo, hi = r_range(vals)
    L, Rm, rh, gh, top = 200, 104, 34, 24, 6
    pw = W - L - Rm
    n_rows = sum(len(rows) for _, rows in groups)
    bottom = top + gh * len(groups) + rh * n_rows
    H = bottom + 26

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (
        W, H, esc(tr("규칙을 이루는 선택별 비용 뺀 평균 R", "Average R after costs by rule setting")))]
    zero_axis(s, X, lo, hi, top, bottom, bottom + 18)
    y = top
    for title, rows in groups:
        s.append(t(0, y + 16, title, 13, INK, "start", 700))
        y += gh
        for label, vs, names in rows:
            cy = y + rh / 2.0
            s.append(t(14, cy + 4, label, 12, INK2))
            lanes = {}
            for v, nm in sorted(zip(vs, names)):
                # 가까운 점은 위아래 줄로 비켜 놓는다 (겹쳐 하나로 보이지 않게)
                for dy in (0, -7, 7, -14, 14):
                    if all(abs(X(v) - x) >= 9 for x in lanes.get(dy, [])):
                        break
                lanes.setdefault(dy, []).append(X(v))
                s.append("<circle cx='%.1f' cy='%.1f' r='3.5' fill='%s' stroke='#fff' stroke-width='1'><title>%s</title></circle>"
                         % (X(v), cy + dy, INK3, esc("%s: %+.3f" % (nm, v))))
            m = sum(vs) / float(len(vs))
            s.append("<rect x='%.1f' y='%.1f' width='3' height='16' rx='1.5' fill='%s'><title>%s</title></rect>"
                     % (X(m) - 1.5, cy - 8, ACC, esc(tr("평균 %+.3f (규칙 %d개)", "mean %+.3f (%d rules)") % (m, len(vs)))))
            s.append(t(L + pw + 10, cy + 4, tr("평균 %+.2f", "mean %+.2f") % m, 12, INK))
            y += rh
    s.append("</svg>")
    return "".join(s)


def pbo_svg(pb):
    """과최적화 확률 (CSCV): 조합마다 고른 규칙이 나머지 반쪽에서 놓인 순위, 10칸.
    중간 이하는 회색, 위는 초록, 가운데 점선. 막대에 마우스를 올리면 조합 수."""
    hist = pb.get("rank_hist") or []
    total = sum(hist)
    if len(hist) != 10 or not total:
        return None
    top = max(hist)
    L, T, B, H = 46, 30, 52, 230
    pw, ph = W - L - 12, H - T - B
    slot = pw / 10.0
    bw = slot * 0.72

    def Y(v):
        return T + ph * (1 - v / float(top))
    sv = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "반쪽에서 고른 규칙이 나머지 반쪽에서 놓인 순위, 조합 수", "Where the rule picked on one half ranked on the other half, "
        "number of splits")))]
    for v in ticks(0, top, 4):
        sv.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        sv.append(t(L - 6, Y(v) + 4, format(int(v), ","), 11, INK3, "end"))
    for k, n in enumerate(hist):
        x = L + slot * k + (slot - bw) / 2.0
        if n:
            tip = tr("나머지 반쪽 순위 %d~%d%%: 조합 %s가지 (%s)", "rank on the other half %d to %d%%: %s splits (%s)") % (
                10 * k, 10 * (k + 1), format(n, ","), pct(n / float(total)))
            sv.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='4' fill='%s'><title>%s</title></rect>"
                      % (x, Y(n), bw, T + ph - Y(n), INK3 if k < 5 else ACC, esc(tip)))
        sv.append(t(x + bw / 2.0, T + ph + 17, "%d~%d%%" % (10 * k, 10 * (k + 1)), 11, INK3, "middle"))
    mid = L + pw / 2.0
    sv.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='4 4'/>"
              % (mid, mid, T - 10, T + ph, INK))
    sv.append(t(mid, T - 16, tr("중간", "middle"), 12, INK, "middle", 700))
    sv.append(t(L, T + ph + 40, tr("← 다른 규칙보다 못함 (PBO 에 셈)", "← worse than the other rules (counted in PBO)"),
                12, INK2, "start"))
    sv.append(t(L + pw, T + ph + 40, tr("다른 규칙보다 나음 →", "better than the other rules →"), 12, INK2, "end"))
    sv.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, T + ph, T + ph, LINE))
    sv.append("</svg>")
    return "".join(sv)


def pbo_block(lab, variants=None):
    """실험실의 과최적화 확률 (lab.json 의 pbo). 풀이 글은 lab.py 가 쓴 pbo_text 를 그대로 옮긴다."""
    pb = lab.get("pbo") or {}
    if pb.get("pbo") is None:
        return ""
    out = ["<h3>%s</h3>" % esc(tr("과최적화 확률 (PBO) %s: 반쪽에서 고른 규칙이 나머지 반쪽에서 중간 이하였던 비율",
                                  "Probability of backtest overfitting (PBO) %s: how often the rule picked on one half "
                                  "ranked at or below the middle on the other half") % pct(pb["pbo"]))]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "거래일 %s일을 %s일씩 %s조각으로 나누고, 반쪽 %s조각을 고르는 %s가지마다 워크포워드와 같은 기준 (거래 %s건 이상, "
        "거래당 비용 뺀 평균 R 최대) 으로 규칙을 골라 나머지 반쪽에서 몇 등인지 봤습니다 (CSCV, Bailey 외 2017). "
        "막대는 그 순위가 놓인 자리이고, 오른쪽일수록 다른 규칙보다 나았습니다.",
        "%s sessions cut into %s chunks of %s; for each of the %s ways to take %s chunks as one half, the rule is picked "
        "the way the walk-forward picks it (at least %s trades, highest average R after costs per trade) and ranked on the "
        "other half (CSCV, Bailey et al. 2017). Bars show where that rank fell; further right is better than the other "
        "rules.") % ((pb.get("sessions_used"), pb.get("block_sessions"), pb.get("blocks"), pb.get("blocks", 0) // 2,
                      format(pb.get("combinations") or 0, ","), pb.get("min_trades")) if _LANG[0] != "en" else
                     (pb.get("sessions_used"), pb.get("blocks"), pb.get("block_sessions"),
                      format(pb.get("combinations") or 0, ","), pb.get("blocks", 0) // 2, pb.get("min_trades")))))
    svg = pbo_svg(pb)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    skipped = (pb.get("skipped_no_pick") or 0) + (pb.get("skipped_no_test_trades") or 0)
    note = tr("고른 규칙의 나머지 반쪽 평균 R 이 0 보다 작았던 조합 %s.", "Splits where the picked rule lost on the other "
              "half: %s.") % pct(pb["loss_share"])
    if pb.get("dropped_oldest"):
        note += tr(" 조각 크기를 맞추려고 가장 오래된 %d일은 뺐습니다.", " The oldest %d sessions were left out so the chunks "
                   "are the same size.") % pb["dropped_oldest"]
    if skipped:
        note += tr(" 조합 %s가지는 고를 규칙이 없거나 확인 반쪽 거래가 없어 뺐습니다.", " %s splits were left out (no rule to "
                   "pick, or no trades on the other half).") % format(skipped, ",")
    out.append("<p class='note'>%s</p>" % esc(note))
    if lab.get("pbo_text"):
        out.append(quote(as_printed(("실험실이 쓴 과최적화 풀이", "The lab's note on overfitting")), lab["pbo_text"]))
    hist = pb.get("rank_hist") or []
    total = sum(hist)
    if total:
        out.append(details(tr("순위 10칸을 표로 보기", "See the 10 rank bins as a table"), table(
            [tr("나머지 반쪽 순위", "Rank on the other half"), tr("조합", "Splits"), tr("비율", "Share")],
            [("%d~%d%%" % (10 * k, 10 * (k + 1)), format(n, ","), pct(n / float(total))) for k, n in enumerate(hist)],
            "num")))
    return "".join(out)


YEAR_SESSIONS = 250


def dsr_svg(ds, variants=None):
    """여러 번 고른 것을 감안한 샤프 (DSR): 규칙마다 거래일당 샤프 (회색 점), 가장 높은 규칙 (초록 점),
    실력이 없어도 기대되는 최고 샤프 SR0 (초록 선), 0 (점선). 점에 마우스를 올리면 규칙과 샤프."""
    rows = ds.get("sharpes") or []
    if not rows or ds.get("sr0") is None or ds.get("best_sharpe") is None:
        return None
    best, sr0 = ds["best_sharpe"], ds["sr0"]
    lo, hi = r_range([r["sharpe"] for r in rows] + [sr0])
    L, Rm = 12, 12
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)

    def halo(svg_text):
        # 0 점선·SR0 선을 지나는 글자 뒤에 바탕색 테두리 (어두운 화면에서는 #fff 가 바탕색으로 바뀐다)
        return svg_text.replace("<text ", "<text stroke='#fff' stroke-width='5' stroke-linejoin='round' paint-order='stroke' ", 1)
    picked = next((i for i, r in enumerate(rows) if r["rule"] == ds.get("best_rule")), None)
    placed, levels = [], {}
    for i in sorted(range(len(rows)), key=lambda i: rows[i]["sharpe"]):
        if i == picked:
            continue
        level = 0
        while any(abs(X(rows[i]["sharpe"]) - X(u)) < 10 and lv == level for u, lv in placed):
            level += 1
        placed.append((rows[i]["sharpe"], level))
        levels[i] = level
    step = 10
    yb = 78 + step * max([lv for _, lv in placed] or [0])
    axis = yb + 86
    H = axis + 40
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "규칙별 거래일당 샤프와 실력이 없어도 기대되는 최고 샤프", "Sharpe per session for each rule, and the highest Sharpe "
        "expected with no skill")))]
    zero_axis(s, X, lo, hi, 26, axis, axis + 18)
    s.append(t(L, 16, tr("규칙 %d개의 거래일당 샤프 (점 하나가 규칙 하나)", "Sharpe per session, %d rules (one dot per rule)")
               % len(rows), 13, INK, "start", 700))
    s.append("<line x1='%.1f' x2='%.1f' y1='30' y2='%d' stroke='%s' stroke-width='2'/>" % (X(sr0), X(sr0), axis, ACC))
    right = X(sr0) > L + pw * 0.6
    s.append(halo(t(X(sr0) + (-8 if right else 8), 44, tr("실력이 없어도 기대되는 최고 SR0 %+.3f", "highest expected with no "
               "skill, SR0 %+.3f") % sr0, 12, INK, "end" if right else "start", 700)))
    for i, r in enumerate(rows):
        if i == picked:
            continue
        s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='#fff' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(r["sharpe"]), yb - levels[i] * step, INK3, esc(tr("%s: %+.3f (거래 %d건)", "%s: %+.3f "
                    "(%d trades)") % (rule_name(r["rule"], variants), r["sharpe"], r.get("trades") or 0))))
    xb = X(best)
    s.append("<circle cx='%.1f' cy='%d' r='7' fill='%s' stroke='#fff' stroke-width='2'><title>%s</title></circle>"
             % (xb, yb, ACC, esc(tr("%s: %+.3f (거래 %d건, 가장 높음)", "%s: %+.3f (%d trades, the highest)") % (
                 rule_name(ds.get("best_rule"), variants), best, ds.get("best_trades") or 0))))
    left_side = xb > L + pw * 0.6
    s.append(halo(t(xb + (-10 if left_side else 10), yb + 26, tr("샤프가 가장 높은 규칙 %+.3f", "highest Sharpe %+.3f") % best,
               12, INK, "end" if left_side else "start", 700)))
    gy = yb + 50
    a, b = sorted((xb, X(sr0)))
    s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5'/>" % (a, b, gy, gy, INK2))
    for c in (a, b):
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5'/>" % (c, c, gy - 5, gy + 5, INK2))
    gap = tr("SR0 와의 차이 %+.3f", "gap to SR0 %+.3f") % (best - sr0)
    mid = (a + b) / 2.0
    if b - a >= text_w(gap, 12) + 12:
        s.append(halo(t(mid, gy + 20, gap, 12, INK2, "middle")))
    else:
        s.append(halo(t(b + 8, gy + 4, gap, 12, INK2) if b < L + pw * 0.6 else t(a - 8, gy + 4, gap, 12, INK2, "end")))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append(t(L + pw, axis + 34, tr("거래일당 샤프 (평균 / 표준편차) →", "Sharpe per session (mean / standard deviation) →"),
               11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def dsr_block(lab, variants=None):
    """실험실의 여러 번 고른 것을 감안한 샤프 (lab.json 의 dsr). 풀이 글은 lab.py 가 쓴 dsr_text 를 그대로 옮긴다."""
    ds = lab.get("dsr") or {}
    if ds.get("dsr") is None:
        return ""
    M = ds.get("rules_with_sharpe") or 0
    out = ["<h3>%s</h3>" % esc(tr(
        "여러 번 고른 것을 감안한 샤프 (DSR) %s: 가장 좋아 보인 규칙의 참 샤프가 0 보다 클 확률",
        "Deflated Sharpe ratio (DSR) %s: the chance that the best-looking rule's true Sharpe is above zero, once picking "
        "it out of %d is allowed for") % ((pct(ds["dsr"], 1),) if _LANG[0] != "en" else (pct(ds["dsr"], 1), M)))]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙마다 거래일별 비용 뺀 R 을 더한 줄 (거래 없는 날 0) 로 거래일 %s일의 샤프 (평균 / 표준편차) 를 냈습니다. "
        "규칙 %s개 중 샤프가 가장 높은 것을 고르면 실력이 없어도 0 보다 큰 값이 나옵니다. 고른 규칙의 샤프를 0 이 아니라 "
        "그 기대값 SR0 (초록 선, 규칙이 서로 독립이라고 친 값) 와 견주고, 거래일 수와 성적의 치우침·꼬리 (왜도, 첨도) "
        "까지 감안해 참 샤프가 0 보다 클 확률을 낸 것이 DSR 입니다 (Bailey·López de Prado 2014).",
        "Each rule's daily result is the sum of its R after costs that day (0 on days with no trade); its Sharpe over "
        "%s sessions is mean / standard deviation. Picking the highest of %s Sharpes gives a number above zero even "
        "with no skill. DSR compares the picked rule's Sharpe with that expected maximum, SR0 (green line, assuming "
        "the rules are independent), instead of with zero, and allows for the number of sessions and for skewed or "
        "fat-tailed results (Bailey and López de Prado 2014).") % (ds.get("sessions"), M)))
    svg = dsr_svg(ds, variants)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    note = tr("고른 규칙의 거래일별 성적: 왜도 %.2f, 첨도 %.2f (정규분포면 0, 3).", "The picked rule's daily results: "
              "skewness %.2f, kurtosis %.2f (0 and 3 for a normal distribution).") % (ds["skew"], ds["kurt"])
    if ds.get("dsr_implied") is not None:
        note += tr(" 규칙끼리 거래일별 성적의 평균 상관 %.2f 로 어림한 독립 시도 약 %.1f개를 쓰면 SR0 %+.3f, DSR %s.",
                   " Using the average correlation of the rules' daily results (%.2f), about %.1f independent tries: "
                   "SR0 %+.3f, DSR %s.") % (ds["avg_corr"], ds["implied_trials"], ds["sr0_implied"],
                                             pct(ds["dsr_implied"], 1))
        if ds.get("corr_unstable"):
            note += tr(" 거래일이 규칙 쌍의 수보다 적어 이 어림은 참고만 합니다.", " There are fewer sessions than rule "
                       "pairs, so that estimate is for reference only.")
    if "mintrl_zero" in ds:
        if ds["mintrl_zero"] is None:
            note += tr(" 최소 기록 길이 (MinTRL, Bailey·López de Prado 2012): 샤프가 0 이하라 거래일을 늘려도 95% 에 닿지 않습니다.",
                       " Minimum track record length (MinTRL, Bailey and López de Prado 2012): with a Sharpe at or below "
                       "zero, no number of sessions reaches 95%.")
        else:
            note += tr(" 최소 기록 길이 (MinTRL, Bailey·López de Prado 2012): 지금 샤프·왜도·첨도가 그대로라면 참 샤프가 0 보다 "
                       "크다고 95%% 로 말하려면 거래일 %s일%s.", " Minimum track record length (MinTRL, Bailey and López de "
                       "Prado 2012): at today's Sharpe, skewness and kurtosis, %s sessions to say at 95%% that the true Sharpe "
                       "is above zero%s.") % (
                format(ds["mintrl_zero"], ","),
                (tr(", SR0 를 넘는다고 말하려면 %s일 (SR0 는 지금 값)", "; %s to say it beats SR0 (SR0 held at today's value)")
                 % format(ds["mintrl_sr0"], ",")) if ds.get("mintrl_sr0") is not None else
                tr(", SR0 를 넘는다고 말하는 데는 거래일을 늘려도 닿지 않음", "; no number of sessions is enough to say it beats SR0"))
            if (ds.get("sessions") or 0) <= 30 or ds["mintrl_zero"] <= 30:
                note += tr(" 논문은 식에 넣는 샤프·왜도·첨도를 30개 넘는 관측에서 내야 한다고 적었습니다.", " The paper says the "
                           "Sharpe, skewness and kurtosis fed into it should come from more than 30 observations.")
    if (ds.get("rules") or 0) > M:
        note += tr(" 거래가 없는 등 성적이 변하지 않아 샤프를 낼 수 없는 규칙 %d개는 뺐습니다.", " %d rules whose daily "
                   "result never changed (for example, no trades) have no Sharpe and are left out.") % (ds["rules"] - M)
    out.append("<p class='note'>%s</p>" % esc(note))
    if lab.get("dsr_text"):
        out.append(quote(as_printed(("실험실이 쓴 샤프 풀이", "The lab's note on the deflated Sharpe")), lab["dsr_text"]))
    rows = sorted(ds.get("sharpes") or [], key=lambda r: -r["sharpe"])
    if rows:
        out.append(details(tr("규칙 %d개의 샤프를 표로 보기", "See the %d rules' Sharpe ratios as a table") % len(rows), table(
            [tr("규칙", "Rule"), tr("거래일당 샤프", "Sharpe per session"), tr("1년 환산 (%d거래일)", "Annualized (%d "
                                                                          "sessions)") % YEAR_SESSIONS, tr("거래", "Trades")],
            [(rule_name(r["rule"], variants) + (tr(" (가장 높음)", " (highest)") if r["rule"] == ds.get("best_rule") else ""),
              "%+.3f" % r["sharpe"], "%+.2f" % (r["sharpe"] * math.sqrt(YEAR_SESSIONS)), format(r.get("trades") or 0, ","))
             for r in rows], "num")))
    return "".join(out)


def rw_svg(rw, variants=None, tip=None, axis_note=None):
    """여러 규칙 동시 검정 (Romano-Wolf): 규칙마다 t 값 (회색 점, 통과한 규칙은 초록 점), 첫 단계 문턱 (초록 선),
    0 (점선). 점에 마우스를 올리면 규칙, t 값, 조정 p. tip(줄) 과 axis_note 는 거래 대신 수익률을 넣은 쪽 (webcheck.py) 이
    숫자 상자와 축 글을 바꿀 때 준다."""
    rows = rw.get("rows") or []
    if not rows or rw.get("d1") is None:
        return None
    d1 = rw["d1"]
    lo, hi = r_range([r["t"] for r in rows] + [d1])
    L, Rm = 12, 12
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)

    def halo(svg_text):
        return svg_text.replace("<text ", "<text stroke='#fff' stroke-width='5' stroke-linejoin='round' paint-order='stroke' ", 1)
    placed, levels = [], {}
    for i in sorted(range(len(rows)), key=lambda i: rows[i]["t"]):
        level = 0
        while any(abs(X(rows[i]["t"]) - X(u)) < 10 and lv == level for u, lv in placed):
            level += 1
        placed.append((rows[i]["t"], level))
        levels[i] = level
    step = 10
    yb = 78 + step * max([lv for _, lv in placed] or [0])
    axis = yb + 46
    H = axis + 40
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "규칙별 t 값과 여러 규칙을 함께 본 첫 단계 문턱", "t value for each rule, and the first-step cut-off for testing "
        "the rules together")))]
    zero_axis(s, X, lo, hi, 26, axis, axis + 18)
    s.append(t(L, 16, tr("규칙 %d개의 t 값 (점 하나가 규칙 하나, 초록 점은 통과)", "t value, %d rules (one dot per rule; "
                         "green passed)") % len(rows), 13, INK, "start", 700))
    s.append("<line x1='%.1f' x2='%.1f' y1='30' y2='%d' stroke='%s' stroke-width='2'/>" % (X(d1), X(d1), axis, ACC))
    right = X(d1) > L + pw * 0.6
    s.append(halo(t(X(d1) + (-8 if right else 8), 44, tr("첫 단계 문턱 %+.2f", "first-step cut-off %+.2f") % d1, 12, INK,
                    "end" if right else "start", 700)))
    for i, r in enumerate(rows):
        s.append("<circle cx='%.1f' cy='%.1f' r='%s' fill='%s' stroke='#fff' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(r["t"]), yb - levels[i] * step, "6" if r.get("reject") else "4.5", ACC if r.get("reject") else INK3,
                    esc(tip(r) if tip else tr("%s: t %+.2f, 조정 p %.3f (거래 %d건)", "%s: t %+.2f, adjusted p %.3f (%d trades)") % (
                        rule_name(r["rule"], variants), r["t"], r["p_adj"], r.get("trades") or 0))))
    top = rows[0]
    xt = X(top["t"])
    left_side = xt > L + pw * 0.6
    s.append(halo(t(xt + (-10 if left_side else 10), yb + 26, tr("t 가 가장 큰 규칙 %+.2f", "largest t %+.2f") % top["t"],
                    12, INK, "end" if left_side else "start", 700)))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append(t(L + pw, axis + 34, axis_note or tr("t = 거래일별 평균 / 표준오차 (자기상관 포함) →",
                                                  "t = mean per session / standard error (with autocorrelation) →"), 11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def block_table(res, rows):
    """덩어리 평균 길이를 바꿔 다시 낸 요약 (lab.json 의 by_block) 을 작은 표로. rows = [(줄 이름, 키, 글 모양 함수)]."""
    bb = res.get("by_block") or []
    if not bb:
        return ""
    main = round(1 / res["q"]) if res.get("q") else None
    head = [tr("덩어리 평균 길이", "Average block length")] + [
        (tr("%d일 (위 계산)", "%d sessions (above)") if r["block"] == main else tr("%d일", "%d sessions")) % r["block"]
        for r in bb]
    body = [[label] + ["-" if r.get(key) is None else f(r[key]) for r in bb] for label, key, f in rows]
    return "<div class='cap'>%s</div>%s" % (esc(tr(
        "덩어리 길이를 바꿔 보면 (표준오차도 그 길이로 다시 냄, 시드는 같음)",
        "With other block lengths (standard errors recomputed for each length, same seed)")), table(head, body, "num"))


def signed2(v):
    return "%+.2f" % v


def p3(v):
    return "%.3f" % v


def rw_block(lab, variants=None):
    """여러 규칙 동시 검정 (lab.json 의 rw). 풀이 글은 lab.py 가 쓴 rw_text 를 그대로 옮긴다."""
    rw = lab.get("rw") or {}
    rows = rw.get("rows") or []
    if not rows:
        return ""
    out = ["<h3>%s</h3>" % esc(tr(
        "여러 규칙 동시 검정 (Romano-Wolf): 규칙 %d개 중 평균이 0 보다 크다고 말할 수 있는 것 %d개",
        "Testing the rules together (Romano-Wolf): %d of %d rules can be said to have an average above zero") % (
        (rw["tested"], rw["rejected"]) if _LANG[0] != "en" else (rw["rejected"], rw["tested"])))]
    # v0.22.0 과 v0.23.0 이 쓴 lab.json 은 다시 뽑은 쪽에도 원자료의 표준오차를 썼다
    again = tr(". 표준오차도 뽑을 때마다 다시 냄", "; the standard errors are recomputed on every redraw") if (
        "on each redraw" in (rw.get("method") or "")) else ""
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙마다 거래일별 비용 뺀 R 합 (거래 없는 날 0) 의 평균을 표준오차 (거래일끼리 이어지는 정도까지 넣은 값) 로 나눈 "
        "t 값입니다. 규칙이 많으면 실력이 없어도 몇 개는 우연히 크게 나옵니다. 거래일을 덩어리째 %s번 다시 뽑아 (정상 "
        "부트스트랩, 덩어리 평균 길이 %g일%s) 같은 날 규칙끼리 닮은 정도는 그대로 두고 며칠씩 이어지는 흔들림은 어느 정도 감안하면서, "
        "실력 없는 규칙이 하나라도 통과할 확률이 %s 를 넘지 않게 하는 단계별 검정을 했습니다 (Romano·Wolf 2005. 논문의 이 성질 "
        "(정리 4.1) 은 거래일이 많을 때의 것이고 덩어리도 거래일과 함께 길어져야 합니다. 여기서는 덩어리 길이를 고정해 근사입니다). 초록 선은 첫 단계 문턱으로, t 가 가장 큰 규칙은 이 선을 넘어야 통과합니다.",
        "Each rule's t value is its average daily R after costs (0 on days with no trade) divided by its standard error, "
        "which allows for how sessions follow one another. With many rules, a few come out large by luck alone. Sessions "
        "are redrawn in blocks %s times (stationary bootstrap, average block length %g sessions%s): this keeps how the rules "
        "move together on the same day and partly allows for runs of several days. The rules are tested step by step so "
        "that the chance that any rule with no skill passes stays at or below %s (Romano and Wolf 2005; the paper's "
        "result (Theorem 4.1) is for many sessions, and the blocks must grow along with them; here the block length is "
        "fixed, so it is approximate). The green line is the first-step cut-off: the rule with the largest t passes "
        "only if it clears it.") % (
        format(rw.get("boot") or 0, ","), round(1 / rw["q"], 2) if rw.get("q") else 1, again, pct(rw.get("level") or 0))))
    svg = rw_svg(rw, variants)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    note = tr("조정 p 는 Romano·Wolf (2016) 의 방법으로 냈고, %s 이하이면 통과입니다. 다시 뽑을 때 시드 %s.",
              "Adjusted p values follow Romano and Wolf (2016); %s or less passes. Redraw seed %s.") % (
        pct(rw.get("level") or 0), rw.get("seed"))
    if rw.get("skipped_few_days"):
        note += tr(" 거래가 난 거래일이 %d일보다 적은 규칙 %d개는 뺐습니다.", " %d rules that traded on fewer than %d "
                   "sessions are left out.") % ((rw["min_days"], rw["skipped_few_days"]) if _LANG[0] != "en" else
                                                (rw["skipped_few_days"], rw["min_days"]))
    if rw.get("skipped_flat"):
        note += tr(" 거래일별 성적이 늘 같은 규칙 %d개는 뺐습니다.", " %d rules whose daily result never changed are left "
                   "out.") % rw["skipped_flat"]
    if rw.get("skipped_no_trades"):
        note += tr(" 거래가 없는 규칙 %d개는 뺐습니다.", " %d rules with no trades are left out.") % rw["skipped_no_trades"]
    out.append("<p class='note'>%s</p>" % esc(note))
    out.append(block_table(rw, [(tr("첫 단계 문턱 t", "First-step cut-off t"), "d1", signed2),
                                (tr("가장 큰 t", "Largest t"), "top_t", signed2),
                                (tr("통과한 규칙", "Rules that pass"), "rejected", str)]))
    if lab.get("rw_text"):
        out.append(quote(as_printed(("실험실이 쓴 동시 검정 풀이", "The lab's note on testing the rules together")),
                         lab["rw_text"]))
    out.append(details(tr("규칙 %d개의 t 값과 조정 p 를 표로 보기", "See the %d rules' t values and adjusted p as a table")
                       % len(rows), table(
        [tr("규칙", "Rule"), tr("t 값", "t value"), tr("조정 p", "Adjusted p"), tr("거래", "Trades"), tr("통과", "Passed")],
        [(rule_name(r["rule"], variants), "%+.2f" % r["t"], "%.3f" % r["p_adj"], format(r.get("trades") or 0, ","),
          tr("예", "yes") if r.get("reject") else tr("아니오", "no")) for r in rows], "num")))
    return "".join(out)


def spa_svg(sp, variants=None):
    """가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen SPA): 규칙마다 t 값 (점 하나가 규칙 하나, 평균이 뚜렷이 0 아래인
    규칙은 빈 점), 그 경계 (회색 점선), 0 = 매매 안 함 (점선), 통계량이 0 보다 크면 5% 문턱 (초록 선).
    점에 마우스를 올리면 규칙, t 값, 거래일당 평균."""
    rows = sp.get("rows") or []
    if not rows or sp.get("cut") is None:
        return None
    cut = -sp["cut"]
    crit = (sp.get("crit") or {}).get("consistent") if sp.get("above_zero") else None
    lo, hi = r_range([r["t"] for r in rows] + [cut] + ([crit] if crit is not None else []))
    L, Rm = 12, 12
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)

    def halo(svg_text):
        return svg_text.replace("<text ", "<text stroke='#fff' stroke-width='5' stroke-linejoin='round' paint-order='stroke' ", 1)

    def side(x):
        return x > L + pw * 0.6
    placed, levels = [], {}
    for i in sorted(range(len(rows)), key=lambda i: rows[i]["t"]):
        level = 0
        while any(abs(X(rows[i]["t"]) - X(u)) < 10 and lv == level for u, lv in placed):
            level += 1
        placed.append((rows[i]["t"], level))
        levels[i] = level
    step = 10
    yb = 96 + step * max([lv for _, lv in placed] or [0])
    axis = yb + 46
    H = axis + 40
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "규칙별 t 값과 매매 안 함 (0), 평균이 뚜렷이 0 아래인 경계", "t value for each rule against not trading (0), and the "
        "line below which a rule's average is clearly under zero")))]
    zero_axis(s, X, lo, hi, 26, axis, axis + 18)
    s.append(t(L, 16, tr("규칙 %d개의 t 값 (점 하나가 규칙 하나, 빈 점은 평균이 뚜렷이 0 아래)", "t value, %d rules (one dot "
                         "per rule; hollow dots have an average clearly below zero)") % len(rows), 13, INK, "start", 700))
    s.append("<line x1='%.1f' x2='%.1f' y1='30' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='2 3'/>"
             % (X(cut), X(cut), axis, INK3))
    s.append(halo(t(X(cut) + (-8 if side(X(cut)) else 8), 44, tr("뚜렷이 0 아래 경계 %+.2f", "clearly-below-zero line %+.2f")
                    % cut, 12, INK2, "end" if side(X(cut)) else "start")))
    s.append(halo(t(X(0) + (-8 if side(X(0)) else 8), 62, tr("0 = 매매 안 함", "0 = not trading"), 12, INK,
                    "end" if side(X(0)) else "start", 700)))
    if crit is not None:
        s.append("<line x1='%.1f' x2='%.1f' y1='30' y2='%d' stroke='%s' stroke-width='2'/>" % (X(crit), X(crit), axis, ACC))
        s.append(halo(t(X(crit) + (-8 if side(X(crit)) else 8), 80, tr("5%% 문턱 %+.2f", "5%% cut-off %+.2f") % crit, 12, INK,
                        "end" if side(X(crit)) else "start", 700)))
    for i, r in enumerate(rows):
        s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='%s' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(r["t"]), yb - levels[i] * step, "#fff" if r.get("poor") else INK3, INK3 if r.get("poor") else "#fff",
                    esc(tr("%s: t %+.2f, 거래일당 평균 %+.3fR (거래 %d건)", "%s: t %+.2f, average %+.3fR per session (%d trades)")
                        % (rule_name(r["rule"], variants), r["t"], r["mean"], r.get("trades") or 0))))
    top = rows[0]
    xt = X(top["t"])
    s.append(halo(t(xt + (-10 if side(xt) else 10), yb + 26, tr("t 가 가장 큰 규칙 %+.2f", "largest t %+.2f") % top["t"],
                    12, INK, "end" if side(xt) else "start", 700)))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append(t(L + pw, axis + 34, tr("t = 거래일별 평균 / 표준오차 (자기상관 포함) →",
                                     "t = mean per session / standard error (with autocorrelation) →"), 11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def spa_block(lab, variants=None):
    """가장 좋은 규칙이 매매 안 함보다 나은가 (lab.json 의 spa). 풀이 글은 lab.py 가 쓴 spa_text 를 그대로 옮긴다."""
    sp = lab.get("spa") or {}
    rows = sp.get("rows") or []
    if not rows:
        return ""
    out = ["<h3>%s</h3>" % esc(tr(
        "가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen SPA): %s",
        "Does the best rule beat not trading? (Hansen SPA): %s") % (
        tr("나은 규칙이 있다고 말할 수 있음 (%s 수준)", "some rule can be shown to (%s level)") % pct(sp.get("level") or 0)
        if sp.get("reject") else
        tr("나은 규칙이 있다고 말할 수 없음", "no rule can be shown to")))]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙 %d개 가운데 거래일별 비용 뺀 R 합의 참 평균 (기대값) 이 0 (매매 안 함) 보다 크다고 말할 수 있는 규칙이 하나라도 "
        "있는지 한 번에 봅니다. 거래일을 덩어리째 %s번 다시 뽑아 (정상 부트스트랩, 덩어리 평균 길이 %g일) 같은 날 규칙끼리 닮은 "
        "정도는 그대로 두고, 며칠씩 이어지는 흔들림은 어느 정도 감안합니다. 평균이 뚜렷이 0 아래인 규칙은 문턱을 잡을 때 제 "
        "평균대로 두어, 나쁜 규칙이 많아도 문턱이 덜 올라가게 합니다 (Hansen 2005). 어느 규칙이 나은지까지는 말하지 않습니다.",
        "One test of whether any of the %d rules can be shown to have a true (expected) average daily R after costs above "
        "0 (not trading). Sessions are redrawn in blocks %s times (stationary bootstrap, average block length %g "
        "sessions): this keeps how the rules move together on the same day and partly allows for runs of several days. "
        "Rules whose average is clearly below zero keep their own average when the cut-off is set, so many poor rules "
        "raise it less (Hansen 2005). The test does not say which rule is better.") % (sp["tested"], format(sp.get("boot") or 0, ","), round(1 / sp["q"], 2) if sp.get("q") else 0)))
    svg = spa_svg(sp, variants)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    pv = sp.get("p") or {}
    note = tr("p 값 %.3f (하한 %.3f, 모든 규칙의 평균을 0 으로 둔 상한 %.3f), %s 이하이면 나은 규칙이 있다고 봅니다. "
              "다시 뽑을 때 시드 %s.",
              "p value %.3f (lower %.3f; upper %.3f with every rule's average set to 0); %s or less means some rule beats "
              "not trading. Redraw seed %s.") % (
        pv.get("consistent", 1), pv.get("lower", 1), pv.get("upper", 1), pct(sp.get("level") or 0), sp.get("seed"))
    if not sp.get("above_zero"):
        note += tr(" 평균이 0 보다 큰 규칙이 없으면 통계량이 0 이고, 논문 (2.2절) 은 이때 기각하지 않는다고 적었습니다. p 1 은 "
                   "실험실이 그 경우에 적는 값입니다.",
                   " With no rule above zero the statistic is 0, and the paper (section 2.2) says not to reject then; p = 1 "
                   "is what the lab writes in that case.")
    if sp.get("skipped_few_days"):
        note += tr(" 거래가 난 거래일이 %d일보다 적은 규칙 %d개는 뺐습니다.", " %d rules that traded on fewer than %d "
                   "sessions are left out.") % ((sp["min_days"], sp["skipped_few_days"]) if _LANG[0] != "en" else
                                                (sp["skipped_few_days"], sp["min_days"]))
    if sp.get("skipped_flat"):
        note += tr(" 거래일별 성적이 늘 같은 규칙 %d개는 뺐습니다.", " %d rules whose daily result never changed are left "
                   "out.") % sp["skipped_flat"]
    if sp.get("skipped_no_trades"):
        note += tr(" 거래가 없는 규칙 %d개는 뺐습니다.", " %d rules with no trades are left out.") % sp["skipped_no_trades"]
    out.append("<p class='note'>%s</p>" % esc(note))
    spec = [(tr("p 값", "p value"), "p", p3)]
    if any(r.get("above_zero") for r in sp.get("by_block") or []):
        spec.append((tr("%s 문턱 t", "%s cut-off t") % pct(sp.get("level") or 0), "crit", signed2))
    spec.append((tr("가장 큰 t", "Largest t"), "top_t", signed2))
    out.append(block_table(sp, spec))
    if lab.get("spa_text"):
        out.append(quote(as_printed(("실험실이 쓴 SPA 풀이", "The lab's note on the SPA test")), lab["spa_text"]))
    out.append(details(tr("규칙 %d개의 t 값을 표로 보기", "See the %d rules' t values as a table") % len(rows), table(
        [tr("규칙", "Rule"), tr("t 값", "t value"), tr("거래일당 평균 R", "Average R per session"), tr("거래", "Trades"),
         tr("뚜렷이 0 아래", "Clearly below zero")],
        [(rule_name(r["rule"], variants), "%+.2f" % r["t"], "%+.3f" % r["mean"], format(r.get("trades") or 0, ","),
          tr("예", "yes") if r.get("poor") else tr("아니오", "no")) for r in rows], "num")))
    return "".join(out)


def halo(svg_text):
    """글자 뒤에 흰 테두리 (점과 겹쳐도 읽히게)."""
    return svg_text.replace("<text ", "<text stroke='#fff' stroke-width='5' stroke-linejoin='round' paint-order='stroke' ", 1)


def stack(xs, X, gap=10, spans=None):
    """가로 자리가 가까운 점은 위로 쌓는다. spans 가 있으면 그 점은 (왼쪽 값, 오른쪽 값) 구간 전체를 차지한다
    (깎인 샤프의 선이 다른 선·점과 겹치지 않게). (점마다 층, 가장 높은 층)."""
    placed, levels = [], {}
    for i in sorted(range(len(xs)), key=lambda i: xs[i]):
        lo, hi = (spans or {}).get(i, (xs[i], xs[i]))
        a, b = X(lo) - gap / 2.0, X(hi) + gap / 2.0
        level = 0
        while any(lv == level and a < q and p < b for p, q, lv in placed):
            level += 1
        placed.append((a, b, level))
        levels[i] = level
    return levels, max([lv for _, _, lv in placed] or [0])


def mcs_svg(mc, variants=None):
    """가장 좋은 것과 구별되지 않는 묶음 (MCS): 후보마다 거래일당 평균 R (찬 점은 묶음 안, 빈 점은 밖, 검은 점은 매매 안 함),
    0 = 매매 안 함 (점선). 점에 마우스를 올리면 후보, 평균, MCS p."""
    rows = mc.get("rows") or []
    if not rows:
        return None
    lo, hi = r_range([r["mean"] for r in rows])
    L, Rm = 12, 12
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    levels, top_level = stack([r["mean"] for r in rows], X)
    step = 10
    yb = 78 + step * top_level
    axis = yb + 46
    H = axis + 40
    pc = pct(1 - (mc.get("level") or 0))
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "후보별 거래일당 평균 R 과 가장 좋은 것과 구별되지 않는 묶음", "Average R per session for each candidate, and the set "
        "that cannot be told apart from the best")))]
    zero_axis(s, X, lo, hi, 26, axis, axis + 18)
    s.append(t(L, 16, tr("후보 %d개의 거래일당 평균 R (찬 점은 %s 묶음 안, 빈 점은 밖, 검은 점은 매매 안 함)",
                         "Average R per session, %d candidates (filled: in the %s set; hollow: out; black: not trading)")
               % (len(rows), pc), 13, INK, "start", 700))
    right = X(0) > L + pw * 0.6
    s.append(halo(t(X(0) + (-8 if right else 8), 44, tr("0 = 매매 안 함", "0 = not trading"), 12, INK,
                    "end" if right else "start", 700)))
    for i, r in enumerate(rows):
        if r.get("no_trade"):
            fill, stroke, rad = INK, "#fff", "5.5"
        elif r.get("in_set"):
            fill, stroke, rad = INK3, "#fff", "4.5"
        else:
            fill, stroke, rad = "#fff", INK3, "4.5"
        s.append("<circle cx='%.1f' cy='%.1f' r='%s' fill='%s' stroke='%s' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(r["mean"]), yb - levels[i] * step, rad, fill, stroke,
                    esc(tr("%s: 거래일당 평균 %+.3fR, MCS p %.3f (%s)", "%s: average %+.3fR per session, MCS p %.3f (%s)")
                        % (rule_name(r["rule"], variants) if not r.get("no_trade") else tr("매매 안 함", "Not trading"),
                           r["mean"], r["mcs_p"], tr("묶음 안", "in the set") if r.get("in_set") else tr("묶음 밖", "out")))))
    out_ = [r for r in rows if not r.get("in_set")]
    if out_:
        edge = max(r["mean"] for r in out_)
        xe = X(edge)
        side = xe > L + pw * 0.6
        s.append(halo(t(xe + (-10 if side else 10), yb + 26, tr("묶음 밖 가운데 가장 높은 평균 %+.3f",
                                                                "highest average outside the set %+.3f") % edge,
                        12, INK, "end" if side else "start", 700)))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append(t(L + pw, axis + 34, tr("거래일별 비용 뺀 R 합의 평균 →", "mean of daily R after costs →"), 11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def mcs_block(lab, variants=None):
    """가장 좋은 것과 구별되지 않는 묶음 (lab.json 의 mcs). 풀이 글은 lab.py 가 쓴 mcs_text 를 그대로 옮긴다."""
    mc = lab.get("mcs") or {}
    rows = mc.get("rows") or []
    if not rows:
        return ""
    pc = pct(1 - (mc.get("level") or 0))
    out = ["<h3>%s</h3>" % esc(tr(
        "가장 좋은 것과 구별되지 않는 묶음 (MCS): 매매 안 함 %s, 규칙 %d개 남음",
        "Which candidates cannot be told apart from the best? (MCS): not trading %s, %d rules stay") % (
        tr("묶음 안", "in the set") if mc.get("no_trade_in") else tr("묶음 밖", "out of the set"), mc.get("rules_in") or 0))]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙 %d개와 매매 안 함을 놓고, 거래일별 비용 뺀 R 합의 참 평균이 가장 높은 것을 거래일이 많을 때 %s 이상의 확률로 "
        "담는 묶음을 냅니다 (덩어리 길이를 고정하니 근사). 지금 묶음에서 가장 못한 것을 하나씩 지우다가 남은 것끼리 구별되지 않으면 멈춥니다 (Hansen·Lunde·"
        "Nason 2011). 거래일은 덩어리째 %s번 다시 뽑았습니다 (정상 부트스트랩, 덩어리 평균 길이 %g일). 묶음 안에 있다고 좋은 "
        "규칙이라는 뜻은 아닙니다. 자료가 적으면 구별할 힘이 없어 묶음이 커집니다.",
        "Takes the %d rules plus not trading and builds a set that, with many sessions, holds the one with the highest "
        "true average daily R after costs with probability %s or more (approximately, as the block length is fixed). The worst candidate is removed one at a time "
        "until the rest cannot be told apart (Hansen, Lunde and Nason 2011). Sessions are redrawn in blocks %s times "
        "(stationary bootstrap, average block length %g sessions). Being in the set does not make a rule good: with "
        "little data the test has little power to tell them apart, so the set stays large.") % (
        mc.get("tested") or 0, pc, format(mc.get("boot") or 0, ","), round(1 / mc["q"], 2) if mc.get("q") else 1)))
    svg = mcs_svg(mc, variants)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    note = tr("MCS p 가 %.2f 이상이면 묶음 안입니다 (논문 정리 3). MCS p 는 그것이 가장 좋을 확률이 아닙니다. 다시 뽑을 때 시드 %s.",
              "A candidate stays in the set when its MCS p is %.2f or more (the paper's Theorem 3). An MCS p is not the "
              "probability that the candidate is the best. Redraw seed %s.") % (mc.get("level") or 0, mc.get("seed"))
    if mc.get("skipped_few_days"):
        note += tr(" 거래가 난 거래일이 %d일보다 적은 규칙 %d개는 뺐습니다.", " %d rules that traded on fewer than %d "
                   "sessions are left out.") % ((mc["min_days"], mc["skipped_few_days"]) if _LANG[0] != "en" else
                                                (mc["skipped_few_days"], mc["min_days"]))
    if mc.get("skipped_flat"):
        note += tr(" 거래일별 성적이 늘 같은 규칙 %d개는 뺐습니다.", " %d rules whose daily result never changed are left "
                   "out.") % mc["skipped_flat"]
    if mc.get("skipped_no_trades"):
        note += tr(" 거래가 없는 규칙 %d개는 뺐습니다.", " %d rules with no trades are left out.") % mc["skipped_no_trades"]
    out.append("<p class='note'>%s</p>" % esc(note))
    out.append(block_table(mc, [(tr("묶음에 남은 것", "Candidates in the set"), "size", str),
                                (tr("매매 안 함의 MCS p", "MCS p of not trading"), "no_trade_p", p3),
                                (tr("매매 안 함", "Not trading"), "no_trade_in",
                                 lambda v: tr("묶음 안", "in the set") if v else tr("묶음 밖", "out"))]))
    if lab.get("mcs_text"):
        out.append(quote(as_printed(("실험실이 쓴 MCS 풀이", "The lab's note on the model confidence set")), lab["mcs_text"]))
    out.append(details(tr("후보 %d개의 MCS p 를 표로 보기", "See the %d candidates' MCS p values as a table") % len(rows), table(
        [tr("후보", "Candidate"), tr("거래일당 평균 R", "Average R per session"), tr("MCS p", "MCS p"),
         tr("지운 차례", "Removed at step"), tr("묶음 안", "In the set")],
        [(rule_name(r["rule"], variants) if not r.get("no_trade") else tr("매매 안 함", "Not trading"), "%+.3f" % r["mean"],
          "%.3f" % r["mcs_p"], "-" if r.get("t") is None else str(r["out_step"]),
          tr("예", "yes") if r.get("in_set") else tr("아니오", "no")) for r in rows], "num")))
    return "".join(out)


def haircut_svg(hc, variants=None):
    """여러 번 시험한 만큼 깎은 샤프 (Harvey·Liu): 규칙마다 연 환산 샤프 (회색 점), 샤프가 0 보다 큰 규칙은 BHY 로 깎은
    샤프 (초록 점) 와 잇는 선. 점에 마우스를 올리면 규칙, 샤프, 깎은 샤프."""
    rows = hc.get("rows") or []
    if not rows:
        return None
    cut = [r for r in rows if "hsr_year_bhy" in r]
    lo, hi = r_range([r["sharpe_year"] for r in rows] + [r["hsr_year_bhy"] for r in cut])
    L, Rm = 12, 12
    pw = W - L - Rm

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    spans = {i: (r["hsr_year_bhy"], r["sharpe_year"]) for i, r in enumerate(rows) if "hsr_year_bhy" in r}
    levels, top_level = stack([r["sharpe_year"] for r in rows], X, spans=spans)
    step = 10
    yb = 78 + step * top_level
    axis = yb + 46
    H = axis + 40
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "규칙별 연 환산 샤프와 여러 번 시험한 만큼 깎은 샤프", "Annualized Sharpe ratio for each rule, and the Sharpe ratio "
        "after the multiple-testing haircut")))]
    zero_axis(s, X, lo, hi, 26, axis, axis + 18)
    s.append(t(L, 16, tr("규칙 %d개의 연 환산 샤프 (회색 점, 초록 점은 BHY 로 깎은 샤프)", "Annualized Sharpe ratio, %d rules "
                         "(gray; green is after the BHY haircut)") % len(rows), 13, INK, "start", 700))
    for i, r in enumerate(rows):
        y = yb - levels[i] * step
        if "hsr_year_bhy" in r:
            s.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5'/>"
                     % (X(r["sharpe_year"]), X(r["hsr_year_bhy"]), y, y, ACC))
            s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='#fff' stroke-width='1.5'><title>%s</title></circle>"
                     % (X(r["hsr_year_bhy"]), y, ACC, esc(tr("%s: BHY 로 깎은 샤프 %+.2f (%.0f%% 깎임)",
                                                              "%s: Sharpe %+.2f after the BHY haircut (%.0f%% cut)") % (
                         rule_name(r["rule"], variants), r["hsr_year_bhy"], 100 * r["cut_bhy"]))))
        s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='#fff' stroke-width='1.5'><title>%s</title></circle>"
                 % (X(r["sharpe_year"]), y, INK3, esc(tr("%s: 연 환산 샤프 %+.2f, 한 번 시험 p %.4f (거래 %d건)",
                                                        "%s: annualized Sharpe %+.2f, single-test p %.4f (%d trades)") % (
                     rule_name(r["rule"], variants), r["sharpe_year"], r["p"], r.get("trades") or 0))))
    b = rows[0]
    xb = X(b["sharpe_year"])
    side = xb > L + pw * 0.6
    if b["sharpe"] > 0:
        label = tr("가장 높은 샤프 %+.2f → BHY %+.2f", "highest Sharpe %+.2f → BHY %+.2f") % (b["sharpe_year"], b["hsr_year_bhy"])
    else:
        label = tr("가장 높은 샤프 %+.2f: 0 이하라 깎을 것 없음", "highest Sharpe %+.2f: not above 0, nothing to cut") % (
            b["sharpe_year"])
    s.append(halo(t(xb + (-10 if side else 10), yb + 26, label, 12, INK, "end" if side else "start", 700)))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, axis, axis, LINE))
    s.append(t(L + pw, axis + 34, tr("연 환산 샤프 (거래일 샤프 × √250) →", "annualized Sharpe (per-session Sharpe × √250) →"),
               11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def haircut_block(lab, variants=None):
    """여러 번 시험한 만큼 깎은 샤프 (lab.json 의 haircut). 풀이 글은 lab.py 가 쓴 haircut_text 를 그대로 옮긴다."""
    hc = lab.get("haircut") or {}
    rows = hc.get("rows") or []
    if not rows:
        return ""
    b = rows[0]
    if b["sharpe"] > 0:
        head = tr("가장 높은 샤프 %+.2f → %+.2f (BHY, %.0f%% 깎임)", "highest Sharpe %+.2f → %+.2f (BHY, %.0f%% cut)") % (
            b["sharpe_year"], b["hsr_year_bhy"], 100 * b["cut_bhy"])
    else:
        head = tr("샤프가 0 보다 큰 규칙이 없어 깎을 것 없음", "no rule has a Sharpe ratio above 0, nothing to cut")
    out = ["<h3>%s</h3>" % esc(tr("여러 번 시험한 만큼 깎은 샤프 (Harvey·Liu): %s", "Sharpe ratio after the multiple-testing "
                                  "haircut (Harvey and Liu): %s") % head)]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙마다 샤프를 한 번만 시험했을 때의 p 로 바꾸고, 규칙 %d개를 시험한 만큼 p 를 키운 뒤 (본페로니, 홀름, BHY) 같은 p 를 "
        "주는 샤프로 되돌립니다 (Harvey·Liu 2015). 흔히 쓰는 '반으로 깎기' 와 달리 깎는 몫은 샤프와 시험한 수에 따라 "
        "달라집니다. 샤프가 0 보다 큰 규칙만 깎습니다.",
        "Each rule's Sharpe ratio is turned into a single-test p value, the p value is raised for the %d rules tried "
        "(Bonferroni, Holm, BHY), and it is turned back into the Sharpe ratio that would give that p (Harvey and Liu "
        "2015). Unlike the usual 'cut it in half', how much is cut depends on the Sharpe ratio and on how many rules were "
        "tried. Only rules with a Sharpe ratio above 0 are cut.") % hc.get("tested", 0)
        + ((tr(" 거래가 없어 샤프를 못 낸 규칙 %d개는 뺐습니다.", " %d rules with no Sharpe ratio (no trades) are left out.")
            % (hc["rules"] - hc["tested"])) if hc.get("rules", 0) > hc.get("tested", 0) else "")))
    svg = haircut_svg(hc, variants)
    if svg:
        out.append("<div class='chart'>%s</div>" % svg)
    note = tr("샤프는 DSR 칸의 샤프와 같습니다 (거래일 단위, 연 환산은 × √250). 논문은 롱숏 전략을 뒤집을 수 있어 양쪽 검정이지만, "
              "비용 낸 단타 규칙은 뒤집어 거래할 수 없어 한쪽 (평균 > 0) 으로 봅니다. 조정 p 가 0.5 이상이면 깎은 샤프는 0 입니다.",
              "The Sharpe ratio is the one in the deflated Sharpe section (per session; annualized × √250). The paper "
              "uses a two-sided test because a long-short strategy can be reversed; a day-trading rule after costs "
              "cannot, so the lab uses one side (average > 0). An adjusted p of 0.5 or more gives a cut Sharpe of 0.")
    out.append("<p class='note'>%s</p>" % esc(note))
    if lab.get("haircut_text"):
        out.append(quote(as_printed(("실험실이 쓴 샤프 깎기 풀이", "The lab's note on the Sharpe haircut")), lab["haircut_text"]))

    def hs(r, k):
        return "%+.2f" % r["hsr_year_" + k] if ("hsr_year_" + k) in r else "-"
    out.append(details(tr("규칙 %d개의 샤프와 깎은 샤프를 표로 보기", "See the %d rules' Sharpe ratios and haircuts as a table")
                       % len(rows), table(
        [tr("규칙", "Rule"), tr("연 환산 샤프", "Annualized Sharpe"), tr("한 번 시험 p", "Single-test p"),
         tr("본페로니", "Bonferroni"), tr("홀름", "Holm"), "BHY", tr("평균 깎임", "Average cut")],
        [(rule_name(r["rule"], variants), "%+.2f" % r["sharpe_year"], "%.4f" % r["p"], hs(r, "bonferroni"), hs(r, "holm"),
          hs(r, "bhy"), pct(r["cut_avg"]) if "cut_avg" in r else "-") for r in rows], "num")))
    return "".join(out)


def planted_svg(pl):
    """심은 우위 잡아내기: 칸 둘 (동시 검정, 워크포워드), 가로 = 거래당 심은 우위, 세로 = 잡아낸 비율. 지금 길이는 회색 선,
    더 긴 자료는 초록 선. 심지 않은 것 (빈 점) 은 잘못 통과한 비율이라 선에 잇지 않는다. 점에 마우스를 올리면 숫자."""
    lens, reps = pl.get("lengths") or [], pl.get("reps")
    edges = pl.get("edges") or []
    if not lens or not reps or len(edges) < 2:
        return None
    H, top, bot = 268, 52, 208
    pw, x0s = 300, (48, 432)
    colors = [INK3] + [ACC] * (len(lens) - 1) if len(lens) > 1 else [ACC]
    hi = max(edges)
    show = min([i for i, e in enumerate(edges) if e], key=lambda i: abs(edges[i] - 0.2))

    def Y(v):
        return bot - (bot - top) * v
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "거래당 심은 우위에 따라 동시 검정과 워크포워드가 잡아낸 비율",
        "Share of samples in which the Romano-Wolf test and the walk-forward find the planted edge, by its size")))]
    for x0, key, title in ((x0s[0], "rw", tr("동시 검정 (Romano-Wolf) 이 잡아낸 비율", "Found by the Romano-Wolf test")),
                           (x0s[1], "wf", tr("워크포워드가 잡아낸 비율", "Found by the walk-forward"))):
        def X(e, x0=x0):
            return x0 + 14 + (pw - 28) * e / hi
        s.append(t(x0, 18, title, 13, INK, "start", 700))
        for v in (0, 0.25, 0.5, 0.75, 1):
            s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (x0, x0 + pw, Y(v), Y(v), GRID if v else LINE))
            s.append(t(x0 - 6, Y(v) + 4, pct(v), 11, INK3, "end"))
        for e in edges:
            s.append(t(X(e), bot + 18, "%+.1fR" % e if e else tr("없음", "none"), 11, INK3, "middle"))
        labels = []
        for li, (x, c) in enumerate(zip(lens, colors)):
            got = {r["edge"]: r[key] for r in x["rows"] if r.get(key) is not None}
            pts = [(e, k / float(reps)) for e, k in got.items()]
            line = [(e, v) for e, v in pts if e]
            if not line:
                continue
            s.append("<polyline fill='none' stroke='%s' stroke-width='2' stroke-linejoin='round' points='%s'/>" % (
                c, " ".join("%.1f,%.1f" % (X(e), Y(v)) for e, v in line)))
            for e, v in pts:
                tip = (tr("%(T)d 거래일, 거래당 %(e)+.1fR: %(p)s 잡아냄 (%(n)d번 중 %(k)d번)",
                          "%(T)d sessions, %(e)+.1fR a trade: found in %(p)s (%(k)d of %(n)d samples)") if e else
                       tr("%(T)d 거래일, 심은 우위 없음: %(p)s 잘못 통과 (%(n)d번 중 %(k)d번)",
                          "%(T)d sessions, nothing planted: false pass in %(p)s (%(k)d of %(n)d samples)")) % {
                              "T": x["sessions"], "e": e, "p": "%.0f%%" % (100.0 * got[e] / reps), "n": reps, "k": got[e]}
                s.append("<circle cx='%.1f' cy='%.1f' r='4.5' fill='%s' stroke='%s' stroke-width='%s'><title>%s</title></circle>"
                         % (X(e), Y(v), c if e else "#fff", "#fff" if e else c, "1.5" if e else "2", esc(tip)))
            for e, v in pts:
                if e == edges[show]:
                    last = li and li == len(lens) - 1
                    labels.append(halo(t(X(e) + (-10 if last else 10), Y(v) + 4, tr("%d 거래일 %s", "%d sessions %s") % (
                        x["sessions"], "%.0f%%" % (100.0 * got[e] / reps)), 12, INK, "end" if last else "start", 700)))
        s += labels
    s.append(t(W - 28, bot + 44, tr("거래당 심은 우위 (비용 뺀 R) →. 빈 점은 아무것도 심지 않았을 때 잘못 통과한 비율",
                                    "edge planted per trade (R after costs) →; hollow dots: false passes with nothing planted"),
               11, INK3, "end"))
    s.append("</svg>")
    return "".join(s)


def planted_block(lab):
    """심은 우위 잡아내기 (lab.json 의 planted, lab.py run --planted 일 때만). 풀이 글은 planted_text 를 그대로 옮긴다."""
    pl = lab.get("planted") or {}
    lens, reps, edges = pl.get("lengths") or [], pl.get("reps"), pl.get("edges") or []
    svg = planted_svg(pl)
    if not svg:
        return ""
    show = min([i for i, e in enumerate(edges) if e], key=lambda i: abs(edges[i] - 0.2))
    out = ["<h3>%s</h3>" % esc(tr("심은 우위 잡아내기: 거래당 %+.1fR 우위를 동시 검정이 알아본 비율 %s",
                                  "Can the lab find an edge that is there? %+.1fR a trade, found by the Romano-Wolf test: %s")
                               % (edges[show], ", ".join(tr("%d 거래일 %s", "%d sessions %s") % (
                                   x["sessions"], "%.0f%%" % (100.0 * x["rows"][show]["rw"] / reps)) for x in lens)))]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "통과한 규칙이 없다는 답은 우위가 없어서일 수도, 자료가 짧아 못 본 것일 수도 있습니다. 그래서 답을 아는 자료로 시험합니다. "
        "규칙마다 거래당 평균을 0 으로 맞추고 거래일을 하루씩 다시 뽑아 자료를 길이마다 %d개 만든 뒤, 시가 범위·손절·목표가 같은 규칙 한 "
        "묶음의 모든 거래에 같은 우위를 더해 (묶음은 차례로 바꿈) 두 검정을 다시 돌렸습니다.",
        "When no rule passes, there may be no edge, or the data may be too short to show it. So the lab is tested on data "
        "where the answer is known. Each rule's average per trade is set to zero, sessions are redrawn one by one to make "
        "%d samples for each length, the same edge is added to every trade of one group of rules (same opening range, stop "
        "and target; a different group in turn), and both tests are run again.") % reps))
    out.append("<div class='chart'>%s</div>" % svg)
    out.append("<p class='note'>%s</p>" % esc(tr(
        "워크포워드는 고른 규칙의 시험 기간 평균 R 의 95%% 구간 아래쪽이 0 보다 큰지를 봅니다 (여기서만 구간을 정규 근사로 냄. 고른 규칙이 심은 "
        "묶음인지는 따지지 않음). "
        "동시 검정은 자료마다 거래일을 %d번 다시 뽑습니다. 시드 %s.",
        "The walk-forward counts as finding it when the low end of the 95%% interval for the picked rules' test average is "
        "above zero (normal approximation, here only), whether or not a picked rule was a planted one. The Romano-Wolf test redraws sessions %d times per sample. Seed %s.")
        % (pl.get("boot") or 0, pl.get("seed"))))
    if lab.get("planted_text"):
        out.append(quote(as_printed(("실험실이 쓴 심은 우위 풀이", "The lab's note on the planted edge")), lab["planted_text"]))

    def share(k):
        return "-" if k is None else "%.0f%%" % (100.0 * k / reps)      # lab.py 의 표와 같은 식 (반올림까지)
    rows = []
    for x in lens:
        for key, label in (("rw", tr("동시 검정", "Romano-Wolf")), ("wf", tr("워크포워드", "walk-forward"))):
            rows.append([tr("%d 거래일, %s", "%d sessions, %s") % (x["sessions"], label)] + [share(r.get(key)) for r in x["rows"]])
    out.append(details(tr("잡아낸 비율을 표로 보기", "See the shares as a table"), table(
        [tr("거래당 심은 우위", "Edge planted per trade")] + ["%+.1fR" % e if e else tr("없음 (잘못 통과)", "none (false pass)")
                                                       for e in edges], rows, "num")))
    return "".join(out)


def glance_block(lab, linked):
    """질문 하나에 한 줄로 줄인 표. linked 는 이 쪽에 그림이 있는 항목들: 질문을 누르면 그 그림으로 간다."""
    en = _LANG[0] == "en"
    out = []
    for r in glance.rows(lab, en):
        q = esc(r["q"])
        if r["key"] in linked:
            q = "<a href='#lab-%s'>%s</a>" % (r["key"], q)
        a = "<span class='badge pass'>%s</span>" % esc(r["a"]) if r["found"] else "<b>%s</b>" % esc(r["a"])
        out.append("<tr><td>%s<span class='how'>%s</span></td><td>%s</td><td>%s</td></tr>" % (
            q, esc(glance.METHOD[r["key"]][en]), a, esc(r["n"])))
    return ("<h3>%s</h3><p class='sub'>%s</p><table class='glance'><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
        esc(tr("한눈에 보기", "At a glance")),
        esc(tr("판정 문장은 앞의 두 줄로 만들고 나머지는 참고입니다. 줄마다 묻는 것이 달라 몇 개를 통과했는지는 세지 않습니다. 밑줄 친 "
               "질문을 누르면 그 그림으로 갑니다.",
               "The verdict uses the first two lines; the rest is for reference. Each line asks something different, so there is no "
               "count of tests passed. An underlined question jumps to its chart.")),
        "".join("<th>%s</th>" % esc(x) for x in (tr("질문", "Question"), tr("이 자료의 답", "Answer on this data"),
                                                 tr("근거 숫자", "Numbers"))), "".join(out)))


def lab_section(lab, head="h3"):
    oos, st = lab.get("oos") or {}, lab.get("settings") or {}
    table_ = lab.get("table") or []
    variants = {r.get("rule"): r["variant"] for r in table_ if r.get("variant")}
    idle = [r for r in table_ if not r.get("trades")]
    if oos.get("trades"):
        title = tr("실험실: 고른 규칙의 시험 기간 평균 %+.3fR (비용 뺀)",
                   "Strategy lab: the picked rules averaged %+.3fR after costs in the test periods") % oos["avg_R_net"]
    else:
        title = tr("실험실: 시험 기간 거래가 없습니다", "Strategy lab: no trades in the test periods")
    out = ["<section><%s>%s</%s>" % (head, esc(title), head)]
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "시가 범위 돌파 규칙 %s가지를 종목 %d개, %s 거래일에 돌렸습니다. 앞 %s 거래일에서 성적이 가장 좋은 규칙을 "
        "고르고 뒤 %s 거래일에서 확인하기를 %d번. 1R = 진입가에서 손절가까지의 손실.",
        "%s opening-range breakout rules on %d stocks over %s sessions. Each round picks the best rule on %s sessions "
        "and checks it on the next %s; %d rounds. 1R = the loss from entry to stop.")
        % (lab.get("rules"), len(lab.get("symbols") or []), lab.get("sessions"), st.get("train"), st.get("test"),
           len(lab.get("folds") or []))))
    svg = lab_svg(lab)
    folds = lab.get("folds") or []
    fsvg = folds_svg(folds, variants)
    blocks = [(k, f(lab, variants)) for k, f in (("pbo", pbo_block), ("dsr", dsr_block), ("rw", rw_block), ("spa", spa_block),
                                                 ("mcs", mcs_block), ("haircut", haircut_block),
                                                 ("planted", lambda x, _: planted_block(x)))]
    out.append(glance_block(lab, {k for k, b in blocks + [("table", svg), ("oos", fsvg)] if b}))
    if svg:
        out.append("<div class='chart' id='lab-table'>%s</div>" % svg)
    else:
        out.append(skipped(tr("거래가 난 규칙이 없어 그림은 뺐습니다.", "No rule traded, so the chart is left out.")))
    if idle:
        out.append("<p class='note'>%s</p>" % esc(tr("나머지 %d개 규칙은 이 자료에서 거래가 한 번도 나지 않아 점이 없습니다.",
                                                     "The other %d rules never traded on this data, so they have no dot.")
                                                  % len(idle)))
    if lab.get("verdict"):
        out.append(quote(as_printed(("실험실이 낸 판정", "The lab's verdict")), lab["verdict"]))
    if fsvg:
        done = [f for f in folds if f.get("rule") and f.get("test_avg_R_net") is not None]
        down = sum(1 for f in done if f["test_avg_R_net"] < f["train_avg_R_net"])
        out.append("<h3 id='lab-oos'>%s</h3>" % esc(tr("워크포워드 %d번: 확인할 때 성적이 고를 때보다 낮았던 것 %d번",
                                            "Walk-forward, %d rounds: the test score fell below the train score %d times")
                                         % (len(done), down)))
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "앞 거래일에서 가장 잘된 규칙을 고르고(빈 점), 바로 뒤 거래일에만 적용했습니다(찬 점). 시험 거래가 몇 건뿐인 번은 "
            "흔들림이 큽니다.",
            "Each round picks the best rule on the earlier sessions (hollow dot) and applies it only to the next "
            "sessions (filled dot). Rounds with only a few test trades swing a lot.")))
        out.append("<div class='chart'>%s</div>" % fsvg)
    out += ["<div id='lab-%s'>%s</div>" % (k, b) for k, b in blocks if b]
    groups = knob_groups(table_)
    ksvg = knobs_svg(groups) if groups else None
    if ksvg:
        allv = [v for _, rows in groups for _, vs, _ in rows for v in vs]
        if max(allv) < 0:
            head = tr("규칙을 이루는 선택 %d가지를 어느 쪽으로 바꿔도 비용 뺀 평균 R 이 0 위로 올라가지 않았습니다",
                      "None of the %d settings that make up a rule lifts the average R after costs above zero") % len(groups)
        else:
            head = tr("규칙을 이루는 선택 %d가지별 비용 뺀 평균 R", "Average R after costs by each of the %d rule settings") % len(groups)
        out.append("<h3>%s</h3>" % esc(head))
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "점 하나가 규칙 하나(전 기간, 고르기 전 성적)이고, 초록 막대가 그 줄의 평균입니다. 고르기 전 성적이라 참고용입니다.",
            "Each dot is one rule (whole period, before any picking); the green bar is the row's mean. "
            "Before-picking scores, for reference only.")))
        out.append("<div class='chart'>%s</div>" % ksvg)
    if folds:
        out.append(details(tr("워크포워드 %d번을 표로 보기", "See the %d walk-forward rounds as a table") % len(folds), table(
            [tr("시험 기간", "Test period"), tr("고른 규칙", "Picked rule"), tr("학습 평균 R", "Train avg R"),
             tr("시험 평균 R", "Test avg R"), tr("시험 거래", "Test trades")],
            [(tr("%s ~ %s", "%s to %s") % tuple(f.get("test") or ["-", "-"]), rule_name(f.get("rule"), variants),
              "%+.3f" % (f.get("train_avg_R_net") or 0),
              "%+.3f" % f["test_avg_R_net"] if f.get("test_avg_R_net") is not None else "-", f.get("test_trades"))
             for f in folds], "num")))
    if table_:
        rows = sorted(table_, key=lambda r: -(r["avg_R_net"] if r.get("avg_R_net") is not None else -99))
        out.append(details(tr("규칙 %d개를 모두 표로 보기", "See all %d rules as a table") % len(table_), table(
            [tr("규칙", "Rule"), tr("거래", "Trades"), tr("비용 전 R", "R before costs"), tr("비용 뒤 R", "R after costs"),
             tr("승률", "Win rate"), tr("보정 p", "Holm p")],
            [(rule_name(r.get("rule"), variants), r.get("trades"), "%+.3f" % r["avg_R"] if r.get("avg_R") is not None else "-",
              "%+.3f" % r["avg_R_net"] if r.get("avg_R_net") is not None else "-",
              pct(r["win_rate"]) if r.get("win_rate") is not None else "-",
              "%.3f" % r["p_holm"] if r.get("p_holm") is not None else "-") for r in rows], "num")))
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- 미래 검증 (lab.py forward)

OUTCOME_FWD = {"stop": ("손절", "stop"), "gap": ("갭 손절", "gap stop"), "target": ("목표", "target"),
               "flat": ("시간 청산", "flat-by exit")}
FORWARD_NOTE = "잠근 뒤의 성적도 한 구간의 과거입니다. 미래를 약속하지 않습니다."
FORWARD_NOTE_EN = "Results after the lock are still one stretch of the past. They promise nothing about the future."


def outcome_fwd(code):
    pair = OUTCOME_FWD.get(code)
    return tr(*pair) if pair else str(code)


def bar_end(slot):
    """5분봉 번호 -> 그 봉이 끝나는 시각 (lab.py forward_report 와 같다)."""
    m = 9 * 60 + 5 * (int(slot) + 1)
    return "%02d:%02d" % (m // 60, m % 60)


def forward_svg(res):
    """잠근 뒤 거래마다 더한 비용 뺀 R. 가로축은 판정 건수까지 그려, 남은 거래를 회색 칸으로 보인다."""
    trades = [x for x in res.get("trades") or [] if x.get("R_net") is not None]
    judge = int(res.get("judge_trades") or 0)
    n = len(trades)
    if not n:
        return None
    cum = [0.0]
    for x in trades:
        cum.append(cum[-1] + x["R_net"])
    N = max(n, judge)
    lo, hi = r_range(cum)
    end = tr("지금 %+.1fR, %d건", "now %+.1fR, %d trades") % (cum[-1], n)
    L, Rm, T, B, H = 46, text_w(end, 12) + 20, 30, 30, 270      # 끝 글자(지금 ...)는 오른쪽 여백에
    pw, ph = W - L - Rm, H - T - B

    def X(i):
        return L + pw * i / float(N)

    def Y(v):
        return T + ph * (hi - v) / float(hi - lo)
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "잠근 뒤 거래마다 더한 비용 뺀 R, 판정까지 남은 거래", "Cumulative R after costs since the lock, and the trades "
        "left before the verdict")))]
    for v in ticks(lo, hi, 5):
        s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s'/>" % (L, L + pw, Y(v), Y(v), GRID))
        s.append(t(L - 8, Y(v) + 4, "%g" % (v + 0.0), 11, INK3, "end"))
    if judge > n:
        s.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='%s' fill-opacity='0.6'/>"
                 % (X(n), T, X(judge) - X(n), ph, GRID))
        left = tr("판정까지 %d건 남음", "%d to go") % (judge - n)
        if text_w(left, 12) + 12 < X(judge) - X(n):
            # 위·가운데·아래 중 0R 선과 선 끝 점에서 가장 먼 자리 (글자 가운데 = 기준선 - 4)
            ly = max((T + 18, T + ph / 2.0 + 4, T + ph - 10),
                     key=lambda y: min(abs(y - 4 - Y(0)), abs(y - 4 - Y(cum[-1]))))
            s.append(t((X(n) + X(judge)) / 2.0, ly, left, 12, INK2, "middle"))
    if judge:
        s.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='4 4'/>"
                 % (X(judge), X(judge), T - 8, T + ph, INK2))
        s.append(t(X(judge), T - 14, tr("판정 %d건", "verdict at %d") % judge, 12, INK, "end" if judge == N else "middle",
                   700))
    s.append("<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1.5' stroke-dasharray='6 5'/>"
             % (L, L + pw, Y(0), Y(0), INK))
    s.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='2' stroke-linejoin='round' "
             "stroke-linecap='round'/>" % (" ".join("%.1f,%.1f" % (X(i), Y(v)) for i, v in enumerate(cum)), ACC))
    for i, x in enumerate(trades, 1):
        tip = "%d. %s %s %s %s: %+.2fR (%s %+.2fR)" % (
            i, x.get("date") or "", x.get("symbol") or "", bar_end(x.get("slot") or 0), outcome_fwd(x.get("outcome")),
            x["R_net"], tr("누적", "running total"), cum[i])
        s.append("<circle cx='%.1f' cy='%.1f' r='2.5' fill='%s'><title>%s</title></circle>" % (X(i), Y(cum[i]), ACC, esc(tip)))
    if judge and n >= judge:
        s.append("<circle cx='%.1f' cy='%.1f' r='6' fill='#fff' stroke='%s' stroke-width='2.5'><title>%s</title></circle>"
                 % (X(judge), Y(cum[judge]), ACC, esc(tr("처음 %d건 합계 %+.2fR", "first %d trades: %+.2fR in total")
                                                     % (judge, cum[judge]))))
    s.append(t(L + pw + 8, Y(cum[-1]) + 4, end, 12, INK, "start", 700))
    s.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s'/>" % (L, L + pw, T + ph, T + ph, LINE))
    for i in ticks(0, N, 6):
        s.append(t(X(i), T + ph + 18, "%d" % i, 11, INK3, "middle"))
    s.append("</svg>")
    return "".join(s)


def forward_ci_svg(st):
    """판정 기준을 그대로: 비용 뺀 평균 R 의 95% 구간이 0 의 오른쪽에 있어야 넘는다."""
    rows = []
    if st.get("ci") and st.get("avg_R_net") is not None:
        rows.append((tr("지금까지 %d건", "so far, %d trades") % st["trades"], st["avg_R_net"], st["ci"], INK3))
    j = st.get("judged")
    if j and j.get("ci") and j.get("avg_R_net") is not None:
        rows.append((tr("판정에 쓴 처음 %d건", "first %d trades (the verdict)") % j["trades"], j["avg_R_net"], j["ci"], ACC))
    if not rows:
        return None
    lo, hi = r_range([v for _, m, ci, _ in rows for v in (m, ci[0], ci[1])])
    right = [tr("%+.3f (%+.3f ~ %+.3f)", "%+.3f (%+.3f to %+.3f)") % (m, ci[0], ci[1]) for _, m, ci, _ in rows]
    L, Rm, top, rh = 170, max([110] + [text_w(x, 12) + 20 for x in right]), 34, 40
    pw = W - L - Rm
    H = top + rh * len(rows) + 28

    def X(v):
        return L + pw * (v - lo) / float(hi - lo)
    s = ["<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>" % (W, H, esc(tr(
        "비용 뺀 평균 R 과 95% 구간, 0 선", "Average R after costs with its 95% CI, and the zero line")))]
    zero_axis(s, X, lo, hi, top - 8, top + rh * len(rows), top + rh * len(rows) + 18)
    note = tr("구간 전체가 이 선 오른쪽이어야 넘음", "the whole CI must sit right of this line to pass")
    if X(0) + 8 + text_w(note, 11) <= L + pw:
        s.append(t(X(0) + 6, 16, note, 11, INK2))
    else:
        s.append(t(X(0) - 6, 16, note, 11, INK2, "end"))
    for k, (label, m, ci, col) in enumerate(rows):
        y = top + rh * k + rh / 2.0
        s.append(t(0, y + 4, label, 12, INK, "start", 700 if col == ACC else 400))
        s.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2'/>" % (X(ci[0]), X(ci[1]), y, y, col))
        for c in ci:
            s.append("<line x1='%.1f' x2='%.1f' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2'/>" % (X(c), X(c), y - 7, y + 7, col))
        s.append("<circle cx='%.1f' cy='%.1f' r='6' fill='%s' stroke='#fff' stroke-width='2'><title>%s</title></circle>"
                 % (X(m), y, col, esc("%s: %s" % (label, right[k]))))
        s.append(t(L + pw + 12, y + 4, right[k], 12, INK))
    s.append("</svg>")
    return "".join(s)


def forward_cost_line(c):
    c = c or {}
    return tr("비용: 수수료 %s, 매도세 %s, 손절·시간 청산 %d칸 밀림, 갭은 시가 체결.",
              "Costs: commission %s, sell tax %s, stops and flat-by exits slip %d tick(s), gaps fill at the open.") % (
        krx.pct_str(c.get("commission_rate") or 0, 3), krx.pct_str(c.get("sell_tax_rate") or 0, 2), c.get("slip_ticks") or 0)


def forward_title(name, res):
    st = res.get("stats") or {}
    n, judge, j = st.get("trades") or 0, res.get("judge_trades") or 0, st.get("judged")
    code = res.get("verdict")
    if code in ("PASS", "FAIL") and j and j.get("ci"):
        if code == "PASS":
            return tr("미래 검증 %s: 넘음, 처음 %d건의 95%% 구간 아래쪽 %+.3f 가 0 보다 큽니다",
                      "Forward test %s: passed; the 95%% CI of the first %d trades starts at %+.3f, above 0") % (
                name, j["trades"], j["ci"][0])
        return tr("미래 검증 %s: 넘지 못함, 처음 %d건의 95%% 구간 아래쪽이 %+.3f 입니다",
                  "Forward test %s: did not pass; the 95%% CI of the first %d trades starts at %+.3f") % (
            name, j["trades"], j["ci"][0])
    if n:
        return tr("미래 검증 %s: 판정까지 %d건 남음 (지금 %d건 / %d건)",
                  "Forward test %s: %d more trades before the verdict (%d of %d so far)") % (
            name, max(judge - n, 0), n, judge)
    return tr("미래 검증 %s: 잠근 뒤 거래가 아직 없습니다", "Forward test %s: no trades since the lock yet") % name


def forward_section(name, res, lock):
    """잠근 규칙 하나 (lab.py forward lock / update 가 쓴 파일)."""
    doc = res or lock or {}
    variants = {lock["rule"]: lock["variant"]} if lock and lock.get("rule") and lock.get("variant") else None
    rule = rule_name(doc.get("rule"), variants)
    syms = doc.get("symbols") or []
    if res is None:
        out = ["<section><h2>%s</h2>" % esc(tr("미래 검증 %s: 아직 update 전입니다", "Forward test %s: not updated yet") % name)]
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "규칙 %s · 종목 %d개 · %s 에 잠금, 첫 대상 거래일 %s. 장 마감 뒤에 python trader-kr-lab/lab.py forward update "
            "--name %s 를 돌리세요.", "Rule %s · %d stocks · locked %s, first session %s. After the close, run "
            "python trader-kr-lab/lab.py forward update --name %s.")
            % (rule, len(syms), doc.get("locked_at"), doc.get("first_session"), name)))
        out.append("</section>")
        return "".join(out)
    st = res.get("stats") or {}
    judge = res.get("judge_trades") or 0
    n = st.get("trades") or 0
    out = ["<section><h2>%s</h2>" % esc(forward_title(name, res))]
    dates = res.get("dates") or []
    out.append("<p class='sub'>%s</p>" % esc(tr(
        "규칙 %s · 종목 %d개 (%s) · %s 에 잠금, %s 뒤 거래일만 · 거래일 %s · %s 에 다시 잼.",
        "Rule %s · %d stocks (%s) · locked %s, only sessions after %s · sessions %s · updated %s.")
        % (rule, len(syms), ", ".join(syms), res.get("locked_at"), res.get("after"),
           tr("%s ~ %s", "%s to %s") % tuple(dates) if len(dates) == 2 else tr("아직 없음", "none yet"),
           res.get("updated_at"))))
    out.append("<p class='note'>%s</p>" % esc(forward_cost_line(res.get("cost"))))
    if lock is not None and lock.get("hash") != res.get("hash"):
        out.append(skipped(tr("잠근 파일과 결과 파일의 지문이 다릅니다. python trader-kr-lab/lab.py forward update --name %s 를 "
                              "다시 돌리세요 (잠근 파일을 고쳤다면 update 가 멈춥니다).",
                              "The lock file and the result file carry different fingerprints. Run python "
                              "trader-kr-lab/lab.py forward update --name %s again (it stops if the lock was edited).")
                           % name))
    sessions = res.get("sessions") or {}
    items = [(tr("거래", "Trades"), tr("%d건", "%d") % n, tr("판정에 필요한 %d건 중", "of the %d the verdict needs") % judge),
             (tr("비용 뺀 평균 R", "Avg R after costs"), "%+.3f" % st["avg_R_net"] if st.get("avg_R_net") is not None else "-",
              (tr("95%% 구간 %+.3f ~ %+.3f", "95%% CI %+.3f to %+.3f") % tuple(st["ci"])) if st.get("ci")
              else tr("구간은 2건부터", "CI needs 2 trades")),
             (tr("승률", "Win rate"), pct(st["win_rate"]) if st.get("win_rate") is not None else "-",
              tr("비용 뺀 R 이 0 보다 큰 거래", "trades above 0R after costs")),
             (tr("거래일", "Sessions"), tr("%d일", "%d") % max(sessions.values()) if sessions else "-",
              tr("종목별로 센 가장 긴 것", "longest count across stocks"))]
    out.append("<div class='tiles'>%s</div>" % "".join(
        "<div class='tile'><div class='tl'>%s</div><div class='tv'>%s</div><div class='ts'>%s</div></div>"
        % (esc(a), esc(b), esc(c)) for a, b, c in items))
    fsvg = forward_svg(res)
    if fsvg:
        out.append("<h3>%s</h3>" % esc(tr("잠근 뒤 거래마다 더한 비용 뺀 R", "Cumulative R after costs since the lock")))
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "가로축은 잠근 뒤 거래 순서(날짜순), 세로축은 그때까지 더한 R 입니다. 회색 칸은 판정까지 남은 거래입니다. "
            "점에 마우스를 올리면 그 거래가 나옵니다.",
            "Across: trades since the lock, in date order. Up: R added up so far. The grey area is the trades left "
            "before the verdict. Hover a dot to see the trade.")))
        out.append("<div class='chart'>%s</div>" % fsvg)
    csvg = forward_ci_svg(st)
    if csvg:
        out.append("<h3>%s</h3>" % esc(tr(
            "판정 기준: 처음 %d건의 비용 뺀 평균 R, 그 95%% 구간 아래쪽이 0 보다 커야 넘음",
            "The verdict rule: over the first %d trades, the lower end of the 95%% CI of average R after costs must "
            "be above 0") % judge))
        out.append("<p class='sub'>%s</p>" % esc(tr(
            "판정은 그 건수가 쌓였을 때 한 번만 합니다 (좋을 때 멈추는 착시를 막으려고). 지금까지의 구간은 참고용입니다.",
            "The verdict is taken once, when that many trades are in (so a lucky stretch cannot end the test early). "
            "The CI so far is for reference.")))
        out.append("<div class='chart'>%s</div>" % csvg)
    if res.get("verdict_text"):
        out.append(quote(as_printed(("미래 검증 판정", "Forward-test verdict")), res["verdict_text"]))
    trades = res.get("trades") or []
    if trades:
        out.append(details(tr("잠근 뒤 거래 %d건을 표로 보기", "See the %d trades since the lock as a table") % len(trades), table(
            [tr("날짜", "Date"), tr("종목", "Stock"), tr("신호 봉", "Signal bar"), tr("진입", "Entry"), tr("청산", "Exit"),
             tr("결과", "Outcome"), tr("R (비용 뺀)", "R after costs")],
            [(x.get("date"), x.get("symbol"), bar_end(x.get("slot") or 0), px(x.get("entry")), px(x.get("exit")),
              outcome_fwd(x.get("outcome")), "%+.2f" % x["R_net"] if x.get("R_net") is not None else "-")
             for x in trades], "num")))
    out.append("<p class='note'>%s</p>" % esc(tr(FORWARD_NOTE, FORWARD_NOTE_EN)))
    out.append("</section>")
    return "".join(out)


def forward_files(dirname):
    """[(이름, 결과 또는 None, 잠근 파일)]: 잠근 파일(<이름>.lock.json) 기준, 이름순."""
    if not dirname or not os.path.isdir(dirname):
        return []
    names = sorted(f[:-len(".lock.json")] for f in os.listdir(dirname) if f.endswith(".lock.json"))
    return [(nm, read_json(os.path.join(dirname, nm + ".json")), read_json(os.path.join(dirname, nm + ".lock.json")))
            for nm in names]


# ---------------------------------------------------------------- 후보 하나

def tiles(sz, pl):
    items = []
    if sz.get("qty"):
        items.append((tr("수량", "Shares"), shares(sz["qty"]), won(sz.get("cost") or 0)))
        items.append((tr("손절 때", "At the stop"), signed_won(-float(sz.get("max_loss") or 0)),
                      tr("비용 포함 추정", "estimate, costs included")))
        items.append((tr("목표 때", "At the target"), signed_won(float(sz.get("gain_at_target") or 0)),
                      tr("비용 뺀 추정", "estimate, after costs")))
    rr = sz.get("reward_risk_net") if sz.get("reward_risk_net") is not None else pl.get("reward_risk_net")
    if rr is not None:
        items.append((tr("비용 뺀 손익비", "Reward:risk after costs"), "%.2f" % float(rr),
                      tr("목표 이익 / 손절 손실", "gain at target / loss at stop")))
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
    if _LANG[0] == "en":
        stop_why = why(STOP_RULES_EN.get(pl.get("stop_rule"), ""))
        target_why = why("%gR" % pl["target_r"] if pl.get("target_r") else "")
    else:
        stop_why, target_why = why(pl.get("stop_label")), why(pl.get("target_label"))
    bits = [tr("진입 %s", "Entry %s") % px(pl.get("entry")), tr("손절 %s%s", "stop %s%s") % (px(pl.get("stop")), stop_why),
            tr("목표 %s%s", "target %s%s") % (px(pl.get("target")), target_why)]
    if pl.get("flat_by"):
        bits.append(tr("%s 까지 정리", "out by %s") % pl["flat_by"])
    return " · ".join(bits)


def candidate_html(c, files, fan_id, level=2):
    """c: 후보 요약 (verdict, symbol, name, signal_time, signal_price, reasons, warnings, plan, size).
    files: 읽은 파일 dict (plan, sizing, risk, tm). 둘 다 없는 값은 건너뛴다."""
    pl = files.get("plan") or c.get("plan") or {}
    sz = files.get("sizing") or c.get("size") or {}
    verdict = c.get("verdict") or (files.get("risk") or {}).get("verdict") or "-"
    shown = tr("위험 점검 %s", "risk check %s") % verdict if verdict in ("PASS", "BLOCK") else verdict
    name = stock_name(c.get("name") or pl.get("name"))
    head = "%s %s: %s" % (c.get("symbol") or pl.get("symbol") or "", name, shown)
    if sz.get("qty"):
        head += ", " + shares(sz["qty"])
    tag = "h1" if level == 1 else "h2"
    out = ["<article class='cand'><%s>%s</%s>" % (tag, esc(head), tag)]
    sig = ""
    if c.get("signal_time"):
        sig = tr("%s 시가 범위 돌파 신호 %s. ", "%s opening-range breakout signal at %s. ") % (
            c["signal_time"], px(c.get("signal_price")))
    line = plan_line(pl)
    if sig or line:
        out.append("<p class='lead'>%s%s</p>" % (esc(sig), esc(line)))
    out.append(tiles(sz, pl))
    for label, items in ((("이유", "Reasons"), c.get("reasons") or []), (("주의", "Warnings"), c.get("warnings") or [])):
        if items and not files.get("risk"):
            name_ = label[0] if _LANG[0] != "en" else as_printed(label)
            out.append("<div class='label'>%s</div><ul>%s</ul>" % (esc(name_), "".join("<li>%s</li>" % esc(x) for x in items)))
    if files.get("tm"):
        out.append(replay_section(files["tm"], fan_id))
    elif c.get("sim") and c["sim"].get("error"):
        out.append(skipped(tr("재생 못 함: %s", "Could not replay: %s") % c["sim"]["error"]))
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

def dark_svg_css():
    """어두운 화면에서 그림 속 색 속성을 바꾸는 규칙 (속성 선택자. CSS 가 SVG 속성보다 앞선다)."""
    rules = []
    for light, dark in DARK.items():
        rules.append("svg [fill='%s'] { fill: %s; } svg [stroke='%s'] { stroke: %s; }" % (light, dark, light, dark))
    for light, dark in DARK_TEXT.items():
        rules.append("svg text[fill='%s'] { fill: %s; }" % (light, dark))
    rules.append("svg text.on-acc { fill: #0E2419; } svg text.on-grey { fill: #FFFFFF; }")   # 막대 위 글자
    return "\n  ".join(rules)


# 휴대폰 (폭 647px 이하): 그림은 글자가 읽히도록 600px 아래로 줄이지 않고 옆으로 민다. 화면보다 넓은 그림·표 위에만
# 스크립트가 안내 줄 (.swipe) 을 붙인다. CSS 안에는 한국어를 쓰지 않는다 (영어판 쪽에 그대로 실린다).
CSS = """
:root { color-scheme: light dark; --bg: #fff; --ink: %(INK)s; --ink2: %(INK2)s; --ink3: %(INK3)s; --mark3: %(INK3)s;
        --line: %(LINE)s; --grid: %(GRID)s; --acc: %(ACC)s; --acc-bg: %(ACC_BG)s; --soft: #F5F5F5;
        --area: rgba(31,107,74,0.12); --area2: rgba(31,107,74,0.28); --shadow: rgba(0,0,0,0.08); }
@media screen and (prefers-color-scheme: dark) {
  :root { --bg: %(BG_D)s; --ink: %(INK_D)s; --ink2: %(INK2_D)s; --ink3: %(INK3_T)s; --mark3: %(INK3_D)s; --line: %(LINE_D)s;
          --grid: %(GRID_D)s; --acc: %(ACC_D)s; --acc-bg: #1B2E24; --soft: #222222;
          --area: rgba(63,181,127,0.16); --area2: rgba(63,181,127,0.34); --shadow: rgba(0,0,0,0.5); }
  %(SVG_DARK)s
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font-family: %(FONT)s; font-size: 15px; line-height: 1.6;
       word-break: keep-all; overflow-wrap: anywhere; -webkit-font-smoothing: antialiased; }
.top { height: 6px; background: var(--acc); }
main { max-width: 880px; margin: 0 auto; padding: 20px 24px 48px; }
.head { font-size: 13px; color: var(--ink3); padding-bottom: 10px; border-bottom: 1px solid var(--line); }
h1 { font-size: 26px; line-height: 1.35; margin: 26px 0 6px; letter-spacing: -0.01em; }
h2 { font-size: 20px; line-height: 1.4; margin: 34px 0 6px; padding-top: 18px; border-top: 1px solid var(--line); }
h3 { font-size: 17px; line-height: 1.45; margin: 30px 0 6px; }
.lead { font-size: 15px; color: var(--ink2); margin: 0 0 14px; }
.sub { color: var(--ink2); margin: 0 0 12px; }
.note { font-size: 13px; color: var(--ink3); margin: 8px 0; }
.skip { font-size: 13px; color: var(--ink2); background: var(--soft); border-radius: 4px; padding: 8px 12px; }
.label { font-size: 13px; font-weight: 700; margin: 16px 0 6px; }
.cap { font-size: 12px; color: var(--ink3); margin: 16px 0 6px; }
.box { border-left: 4px solid var(--acc); background: var(--acc-bg); border-radius: 4px; padding: 12px 16px; }
.mono { font-family: 'Cascadia Mono', Consolas, 'D2Coding', monospace; font-size: 13px; white-space: pre-wrap;
        word-break: keep-all; }
.tiles { display: flex; flex-wrap: wrap; gap: 12px; margin: 10px 0 6px; }
.tile { flex: 1 1 160px; border: 1px solid var(--line); border-radius: 4px; padding: 10px 14px; }
.tl { font-size: 12px; color: var(--ink3); }
.tv { font-size: 20px; font-weight: 700; }
.ts { font-size: 12px; color: var(--ink3); }
.chart { position: relative; margin: 8px 0; overflow-x: auto; }
.chart svg { display: block; width: 100%%; min-width: 600px; height: auto; font-family: %(FONT)s; overflow: visible; }
.tw { overflow-x: auto; }
.chart svg:focus { outline: 2px solid var(--acc); outline-offset: 4px; }
.chart svg:focus:not(:focus-visible) { outline: none; }
svg .hl { fill: none; stroke: var(--ink); stroke-width: 1.5; pointer-events: none; }
.tip { position: absolute; top: 0; pointer-events: none; background: var(--bg); color: var(--ink); border: 1px solid var(--line);
       border-radius: 4px; padding: 6px 10px; font-size: 12px; line-height: 1.5; box-shadow: 0 2px 6px var(--shadow);
       white-space: nowrap; z-index: 1; }
.tip b { font-size: 13px; }
.legend { font-size: 12px; color: var(--ink2); display: flex; flex-wrap: wrap; align-items: center; gap: 4px 14px; margin: 6px 0 0; }
.k { display: inline-block; width: 22px; height: 10px; margin-right: 6px; vertical-align: middle; }
.k.area { background: var(--area); }
.k.area2 { background: var(--area2); }
.k.line { height: 2px; background: var(--acc); }
.k.dash { height: 0; border-top: 2px dashed var(--ink); }
.k.line.grey { background: var(--mark3); }
.k.bar { height: 10px; border-radius: 2px; background: var(--acc); }
.k.bar.light { background: var(--line); }
.k.bar.grey { background: var(--mark3); }
.k.bar.hollow { background: transparent; border: 1.5px solid var(--mark3); }
.badge { display: inline-block; font-weight: 700; border-radius: 4px; padding: 2px 10px; }
.badge.pass { background: var(--acc-bg); color: var(--acc); }
.badge.block { background: var(--soft); color: var(--ink); }
ul { margin: 4px 0 10px; padding-left: 20px; }
li { margin: 2px 0; }
details { margin: 8px 0; font-size: 13px; }
summary { cursor: pointer; color: var(--ink2); }
table { border-collapse: collapse; margin: 8px 0; font-size: 12px; width: 100%%; }
th { text-align: left; color: var(--acc); background: var(--acc-bg); font-weight: 700; padding: 5px 8px; }
td { border-top: 1px solid var(--grid); padding: 4px 8px; vertical-align: top; }
th, td { white-space: nowrap; }
table.num td { font-variant-numeric: tabular-nums; }
table.glance { font-size: 13px; margin-bottom: 20px; }
table.glance th, table.glance td { white-space: normal; padding: 7px 8px; }
table.glance td { font-variant-numeric: tabular-nums; }
.how { display: block; font-size: 12px; color: var(--ink3); }
@media (max-width: 600px) {
  table.glance thead { display: none; }
  table.glance tr { display: block; border-top: 1px solid var(--grid); padding: 8px 0; }
  table.glance td { display: block; border: 0; padding: 1px 0; }
}
a { color: var(--acc); }
.nav { display: flex; flex-wrap: wrap; gap: 4px 20px; font-size: 14px; margin: 10px 0 0; }
.nav a { text-decoration: none; border-bottom: 1px solid var(--line); }
.nav a:hover { border-bottom-color: var(--acc); }
.nav .here { font-weight: 700; color: var(--ink); }
.intro { margin: 16px 0 0; font-size: 14px; }
.foot { margin-top: 40px; padding-top: 12px; border-top: 1px solid var(--line); font-size: 12px; color: var(--ink3); }
.foot p { margin: 4px 0; }
.swipe { font-size: 12px; color: var(--ink3); margin: 6px 0 -2px; }
@media (max-width: 647px) {
  main { padding: 16px 16px 40px; }
  .tip { white-space: normal; width: max-content; max-width: 260px; }
}
@media print { .top { -webkit-print-color-adjust: exact; print-color-adjust: exact; } details { display: none; } }
""" % dict(INK=INK, INK2=INK2, INK3=INK3, LINE=LINE, GRID=GRID, ACC=ACC, ACC_BG=ACC_BG, FONT=FONT,
           BG_D=SURFACE_DARK, INK_D=DARK[INK], INK2_D=DARK[INK2], INK3_T=DARK_TEXT[INK3], INK3_D=DARK[INK3],
           LINE_D=DARK[LINE], GRID_D=DARK[GRID], ACC_D=DARK[ACC], SVG_DARK=dark_svg_css())

# 재생 그림의 십자선과 숫자 상자, 다른 그림의 점·막대 숫자 상자. 글은 textContent 로만 넣는다.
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
      tip.appendChild(row('__MEDIAN__', fmt(b[2])));
      tip.appendChild(row('__MID__', fmt(b[1]) + ' ~ ' + fmt(b[3])));
      tip.appendChild(row('__P90__', fmt(b[0]) + ' ~ ' + fmt(b[4])));
      tip.hidden = false;
      var box = svg.getBoundingClientRect(), px = box.width * x / svg.viewBox.baseVal.width, wrap = svg.parentNode;
      var v0 = wrap.scrollLeft, v1 = Math.min(box.width, v0 + wrap.clientWidth);
      var left = px + 12;
      if (left + tip.offsetWidth > v1) left = px - tip.offsetWidth - 12;
      tip.style.left = Math.max(v0, Math.min(left, v1 - tip.offsetWidth)) + 'px';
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
  // 점·막대의 숫자 상자. <title> 을 data-tip 으로 옮기고 (스크립트가 없으면 브라우저 기본 상자가 남는다),
  // 마우스가 가까운 표시에 오면 상자를 띄운다. 그림을 골라(Tab) 화살표 키로 하나씩 옮겨 다닌다.
  function tips(root) { root.querySelectorAll('.chart svg').forEach(function (svg) {
    if (svg.hasAttribute('data-fan')) return;
    var marks = [];
    Array.prototype.forEach.call(svg.querySelectorAll('title'), function (ti) {
      var m = ti.parentNode;
      if (m === svg) return;
      m.setAttribute('data-tip', ti.textContent);
      m.removeChild(ti);
      marks.push(m);
    });
    if (!marks.length) return;
    var wrap = svg.parentNode, tip = wrap.querySelector('.tip');
    if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; wrap.appendChild(tip); }
    var hl = document.createElementNS(svg.namespaceURI, 'rect');
    hl.setAttribute('class', 'hl'); hl.setAttribute('rx', '4'); hl.setAttribute('visibility', 'hidden');
    svg.appendChild(hl);
    svg.setAttribute('tabindex', '0');
    var boxes = null, order = null, pos = -1;
    function measure() {
      if (boxes) return;
      boxes = marks.map(function (m) { return m.getBBox(); });
      order = marks.map(function (m, i) { return i; }).sort(function (a, b) {
        return (boxes[a].x + boxes[a].width / 2) - (boxes[b].x + boxes[b].width / 2) || boxes[a].y - boxes[b].y;
      });
    }
    function show(k) {
      measure();
      var b = boxes[k], pad = 3;
      hl.setAttribute('x', b.x - pad); hl.setAttribute('y', b.y - pad);
      hl.setAttribute('width', b.width + 2 * pad); hl.setAttribute('height', b.height + 2 * pad);
      hl.setAttribute('visibility', 'visible');
      tip.textContent = marks[k].getAttribute('data-tip');
      tip.hidden = false;
      var r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
      var sx = r.width / vb.width, sy = r.height / vb.height;
      var v0 = wrap.scrollLeft, v1 = Math.min(r.width, v0 + wrap.clientWidth);   // 옆으로 민 그림의 보이는 부분
      var left = (b.x + b.width) * sx + 10;
      if (left + tip.offsetWidth > v1) left = b.x * sx - tip.offsetWidth - 10;
      left = Math.max(v0, Math.min(left, v1 - tip.offsetWidth));
      // 위에 자리가 없으면 아래, 아래도 그림 밖이면 표시 옆 위쪽에 둔다. 그림 상자 높이 안으로 맞춘다
      // (그림 상자는 가로로 넘치면 스크롤되게 해 두어서 위아래로 넘친 부분도 잘린다).
      var h = tip.offsetHeight, H = wrap.clientHeight;
      var top = b.y * sy - h - 8;
      if (top < 0) top = (b.y + b.height) * sy + 8;
      if (top + h > H) top = b.y * sy;
      top = Math.max(0, Math.min(top, H - h));
      tip.style.left = left + 'px';
      tip.style.top = top + 'px';
    }
    function hide() { hl.setAttribute('visibility', 'hidden'); tip.hidden = true; }
    function nearest(e) {
      measure();
      var p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
      var q = p.matrixTransform(svg.getScreenCTM().inverse()), best = -1, bd = 14;
      boxes.forEach(function (b, i) {
        var dx = Math.max(b.x - q.x, 0, q.x - b.x - b.width), dy = Math.max(b.y - q.y, 0, q.y - b.y - b.height);
        var d = Math.sqrt(dx * dx + dy * dy);
        if (d <= bd) { bd = d; best = i; }
      });
      return best;
    }
    function point(e) {
      var k = nearest(e);
      if (k < 0) { hide(); return; }
      pos = order.indexOf(k);
      show(k);
    }
    svg.addEventListener('pointermove', point);
    svg.addEventListener('pointerdown', point);
    svg.addEventListener('pointerleave', hide);
    svg.addEventListener('focus', function () { measure(); if (pos < 0) pos = 0; show(order[pos]); });
    svg.addEventListener('blur', hide);
    svg.addEventListener('keydown', function (e) {
      var step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key];
      if (e.key === 'Escape') { hide(); return; }
      if (e.key === 'Home') pos = 0;
      else if (e.key === 'End') pos = order.length - 1;
      else if (step) pos = Math.max(0, Math.min(order.length - 1, pos + step));
      else return;
      show(order[pos]);
      e.preventDefault();
    });
  }); }
  tips(document);
  // 화면보다 넓은 그림·표 (휴대폰) 위에만 안내 줄. 접힌 표는 펼칠 때, 화면을 돌리면 다시 잰다.
  function swipeHints() {
    var text = window.innerWidth < 648 ? '__SWIPE__' : '__SCROLL__';
    document.querySelectorAll('.chart, .tw').forEach(function (box) {
      var wide = box.clientWidth > 0 && box.scrollWidth > box.clientWidth + 1;
      var prev = box.previousElementSibling, has = prev && prev.className === 'swipe';
      if (wide && !has) {
        var p = document.createElement('p');
        p.className = 'swipe';
        p.textContent = text;
        box.parentNode.insertBefore(p, box);
      } else if (wide) {
        prev.textContent = text;
      } else if (!wide && has) {
        prev.parentNode.removeChild(prev);
      }
    });
  }
  swipeHints();
  window.addEventListener('resize', swipeHints);
  document.addEventListener('toggle', swipeHints, true);
  // csv.html 이 결과를 새로 그려 넣었을 때
  document.addEventListener('kr-new', function (e) { tips(e.target); swipeHints(); });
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
    foot = ["<p>%s %s</p>" % (esc(tr("자료:", "Data:")), esc(", ".join(sources) if sources else "-")),
            "<p>%s</p>" % esc(data_note), "<p>%s</p>" % esc(tr(NOTE_ADVICE, NOTE_ADVICE_EN)),
            "<p>%s</p>" % esc(tr("만든 시각 %s · python krcommon/htmlreport.py", "Made %s · python krcommon/htmlreport.py")
                              % made)]
    js = JS
    for key, ko, en in (("__MEDIAN__", "중앙값", "median"), ("__MID__", "가운데 절반", "middle half"),
                        ("__P90__", "90%", "90%"),
                        ("__SWIPE__", "옆으로 밀거나 휴대폰을 가로로 돌리면 전체가 보입니다 →",
                         "Swipe sideways, or turn the phone, to see all of it →"),
                        ("__SCROLL__", "옆으로 밀면 나머지가 보입니다 →", "Scroll sideways to see the rest →")):
        js = js.replace(key, tr(ko, en))
    return ("<!DOCTYPE html>\n<html lang='%s'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>%s</title><style>%s</style></head><body><div class='top'></div><main>"
            "<div class='head'>%s</div>%s%s<div class='foot'>%s</div></main><script>%s</script></body></html>\n"
            % (_LANG[0], esc(title), CSS, esc(head_line), top, body, "".join(foot), js))


# ---------------------------------------------------------------- 두 가지 화면

def data_note(synthetic, saved=False):
    """합성 자료가 아니면 공유하지 말라는 문구. saved 는 저장된 파일 (합성 표시 없음) 로 돌린 경우."""
    if synthetic:
        return tr(NOTE_SYNTH, NOTE_SYNTH_EN)
    if saved:
        return tr(NOTE_SAVED, NOTE_SAVED_EN)
    return tr(NOTE_TOSS, NOTE_TOSS_EN)


def today_page(summary, lines=None, root=".", synthetic=None, nav=None, intro=None):
    """trader-kr/today.json (summary) 과 후보 폴더들로 '오늘 장' 화면. lines 는 today.py 가 보인 글."""
    if not summary:
        raise ReportError("trader-kr/today.json 이 없습니다. 먼저 today.py 를 돌리세요")
    if synthetic is None:
        # "offline" 은 저장된 파일이라는 뜻일 뿐이다. 파일이 모두 합성 자료라고 적혀 있을 때만 합성으로 본다
        synthetic = summary.get("synthetic") is True
    saved = not synthetic and summary.get("source") == "offline"
    cands = summary.get("candidates") or []
    now = summary.get("now") or ""
    tag = (tr(" | 합성 자료", " | synthetic data") if synthetic
           else tr(" | 저장된 파일", " | saved files") if saved else "")
    head_line = "day-trader-skill-kr | %s | %s%s" % (tr("오늘 장", "today"), now[:16], tag)
    body = []
    if cands:
        n_pass = sum(1 for c in cands if c.get("verdict") == "PASS")
        body.append("<h1>%s</h1>" % esc(tr("후보 %d개: 통과 %d, 막힘·주문 없음 %d" % (len(cands), n_pass, len(cands) - n_pass),
                                          "%s: %d passed, %d blocked or no order" % (plural(len(cands), "candidate"), n_pass,
                                                                                     len(cands) - n_pass))))
        scan = summary.get("scan") or {}
        if scan:
            if _LANG[0] == "en":
                lead = ("Scan: %s stocks checked, %s broke out of the opening range. Candidates closest to their signal "
                        "were planned first." % (scan.get("scanned") or "-", scan.get("hits") or 0))
            else:
                lead = ("스캔: %s, 본 종목 %s개, 시가 범위 돌파 %s종목. 신호가 가까운 후보부터 계획했습니다."
                        % (scan.get("candidates") or "-", scan.get("scanned") or "-", scan.get("hits") or 0))
            body.append("<p class='lead'>%s</p>" % esc(lead))
        for i, c in enumerate(cands, 1):
            files = load_candidate_files(os.path.join(root, c["dir"]) if c.get("dir") else None)
            c2 = dict(c, symbol="%d. %s" % (i, c.get("symbol") or ""))
            body.append(candidate_html(c2, files, "fan%d" % i, level=2))
    else:
        first = (lines or [tr("오늘 장", "Today")])[0] if _LANG[0] != "en" else "Today: no candidates"
        body.append("<h1>%s</h1>" % esc(first))
    if lines:
        body.append(details(tr("today.py 가 보인 글 그대로", "What today.py printed (Korean)"),
                            "<div class='box mono'>%s</div>" % esc("\n".join(lines))))
    sources = ["trader-kr/today.json"] + ["%s/*.json" % c["dir"] for c in cands if c.get("dir")]
    return page(tr("오늘 장 %s", "Today %s") % now[:16], head_line, "".join(body), sources,
                data_note(synthetic, saved), nav, intro)


def files_page(plan=None, orders=None, risk=None, timemachine=None, journal=None, lab=None, config=None,
               title=None, synthetic=False, label_root=None, nav=None, intro=None, example_journal=None):
    """파일 경로로 한 후보 + 일지 + 실험실 화면 (데모가 쓴다)."""
    title = title or tr("결과", "results")
    pl, od, rk, tm = read_json(plan), read_json(orders), read_json(risk), read_json(timemachine)
    rows, lb = read_jsonl(journal), read_json(lab)
    cfg = krx.read_config(config) if config else dict(krx.CONFIG_DEFAULTS)
    res = ((rk or {}).get("results") or [None])[0]
    files = {"plan": pl, "sizing": (od or {}).get("sizing"), "risk": res, "tm": tm}
    if not any(files.values()) and not rows and not lb:
        raise ReportError("읽을 수 있는 결과 파일이 하나도 없습니다")
    day = (pl or {}).get("created_at") or (tm or {}).get("created_at") or ""
    head_line = "day-trader-skill-kr | %s | %s%s" % (title, day[:16],
                                                    tr(" | 합성 자료", " | synthetic data") if synthetic else "")
    body = []
    if any(files.values()):
        c = {"symbol": (pl or {}).get("symbol"), "name": (pl or {}).get("name"),
             "verdict": (res or {}).get("verdict") or "", "signal_time": (pl or {}).get("entry_time"),
             "signal_price": (pl or {}).get("entry")}
        body.append(candidate_html(c, files, "fan1", level=1))
    if rows:
        body.append(journal_section(rows, cfg))
        if not example_journal:
            body.append(journal_trend_section(rows, cfg))
    ex_rows = read_jsonl(example_journal) if example_journal else None
    if ex_rows:
        body.append(journal_trend_section(ex_rows, cfg, example=True))
    if lb:
        body.append(lab_section(lb))
    missing = [name for name, path, doc in ((tr("계획", "plan"), plan, pl), (tr("주문 제안", "order proposal"), orders, od),
                                           (tr("위험 점검", "risk check"), risk, rk),
                                           (tr("타임머신", "time machine"), timemachine, tm), (tr("일지", "journal"), journal, rows),
                                           (tr("실험실", "lab"), lab, lb))
               if path and doc is None]
    if missing:
        body.append(skipped(tr("못 읽어서 뺀 것: %s", "Left out because they could not be read: %s") % ", ".join(missing)))
    sources = [(os.path.relpath(p, label_root) if label_root else p).replace(os.sep, "/")
               for p in (plan, orders, risk, timemachine, journal, example_journal, lab) if p]
    return page("day-trader-skill-kr %s" % title, head_line, "".join(body), sources, data_note(synthetic), nav, intro)


def journal_page(journal="trader-kr/journal.jsonl", config="trader-kr/config.json", since=None):
    """본인 일지 한 쪽: 표와 (닫힌 거래가 MIN_TREND 건 이상이면) 추이 그림."""
    rows = read_jsonl(journal)
    if not rows:
        raise ReportError("일지가 없거나 비었습니다: %s (journal.py open 으로 적으세요)" % journal)
    if since:
        rows = [r for r in rows if (r.get("date") or "") >= since]
        if not rows:
            raise ReportError("%s 이후 거래가 없습니다" % since)
    cfg = krx.read_config(config) if config and os.path.exists(config) else dict(krx.CONFIG_DEFAULTS)
    body = journal_section(rows, cfg)
    trend = journal_trend_section(rows, cfg)
    if not trend:
        body += skipped(tr("닫힌 거래가 %d건 이상이면 추이 그림이 생깁니다.", "Trend charts appear once %d trades are closed.")
                        % MIN_TREND)
    head_line = "day-trader-skill-kr | %s | %s ~ %s" % (tr("거래 일지", "journal"), rows[0].get("date"), rows[-1].get("date"))
    return page(tr("거래 일지", "Journal"), head_line, body + trend, [journal], tr(NOTE_OWN, NOTE_OWN_EN))


def lab_page(lab="trader-kr/lab.json", forward_dir=os.path.join("trader-kr", "forward"), synthetic=False, nav=None,
             intro=None, label_root=None):
    """실험실 한 쪽: 잠근 규칙(미래 검증)마다 그림, 그리고 lab.py run --write 의 결과.
    synthetic 은 데모 폴더 (합성 자료) 일 때만: 아니면 공유하지 말라는 문구를 붙인다."""
    lb = read_json(lab)
    fw = forward_files(forward_dir)
    if lb is None and not fw:
        raise ReportError("%s 도, %s 의 잠근 규칙도 없습니다. lab.py run --write 나 lab.py forward lock 을 먼저 돌리세요"
                          % (lab, forward_dir))
    body = []
    if fw:
        codes = [(r or {}).get("verdict") for _, r, _ in fw]
        n_pass, n_fail = codes.count("PASS"), codes.count("FAIL")
        body.append("<h1>%s</h1>" % esc(tr("잠근 규칙 %d개: 넘음 %d, 넘지 못함 %d, 아직 %d",
                                          "%s: %d passed, %d did not pass, %d waiting")
                                       % (((len(fw),) if _LANG[0] != "en" else (plural(len(fw), "locked rule"),))
                                          + (n_pass, n_fail, len(fw) - n_pass - n_fail))))
        body.append("<p class='lead'>%s</p>" % esc(tr(
            "미래 검증은 잠근 날 뒤의 거래일에만 같은 규칙을 적용합니다. 판정은 잠글 때 정한 건수가 쌓이면 한 번만 합니다.",
            "A forward test applies the same rule only to sessions after the lock date. The verdict is taken once, "
            "when the number of trades fixed at the lock is reached.")))
        for nm, res, lock in fw:
            body.append(forward_section(nm, res, lock))
    if lb is not None:
        body.append(lab_section(lb, "h2" if fw else "h1"))
    else:
        body.append(skipped(tr("%s 가 없어 실험실 결과는 뺐습니다 (python trader-kr-lab/lab.py run ... --write).",
                               "%s is missing, so the lab results are left out (python trader-kr-lab/lab.py run ... "
                               "--write).") % lab))
    if not fw:
        body.append(skipped(tr("잠근 규칙이 없습니다. lab.py forward lock 으로 규칙을 잠그면 이 쪽에 미래 검증 그림이 생깁니다.",
                               "No locked rules. Lock one with lab.py forward lock and forward-test charts appear here.")))
    stamps = [(r or {}).get("updated_at") for _, r, _ in fw] + [(lb or {}).get("dates", [None, None])[-1]]
    stamp = max([x for x in stamps if x] or ["-"])
    head_line = "day-trader-skill-kr | %s | %s%s" % (tr("실험실·미래 검증", "lab and forward tests"), stamp,
                                                    tr(" | 합성 자료", " | synthetic data") if synthetic else "")

    def label(p):
        if label_root:
            p = os.path.relpath(p, label_root)
        return p.replace(os.sep, "/")
    sources = ([label(lab)] if lb is not None else []) + [label(os.path.join(forward_dir, nm + ext))
                                                          for nm, res, _ in fw for ext in ((".lock.json", ".json") if res
                                                                                           else (".lock.json",))]
    return page(tr("실험실·미래 검증", "Lab and forward tests"), head_line, "".join(body), sources,
                data_note(synthetic), nav, intro)


def demo_lab_page(folder, nav=None, intro=None):
    """demo.py 가 만든 폴더의 실험실과 미래 검증 (합성 자료)."""
    k = lambda *p: os.path.join(folder, "trader-kr", *p)   # noqa: E731
    return lab_page(k("lab.json"), k("forward"), synthetic=True, nav=nav, intro=intro, label_root=folder)


def demo_page(folder, nav=None, intro=None):
    """demo.py 가 만든 폴더의 8단계 결과 한 쪽."""
    k = lambda *p: os.path.join(folder, "trader-kr", *p)   # noqa: E731
    return files_page(k("plan.json"), k("orders.json"), k("state", "risk.json"), k("timemachine.json"),
                      k("journal.jsonl"), k("lab.json"), k("config.json"), title=tr("데모", "demo"), synthetic=True,
                      label_root=folder, nav=nav, intro=intro, example_journal=k("journal-example.jsonl"))


def demo_only(folder):
    """공개용 쪽은 합성 자료로만: 데모 표시 파일과 각 파일의 합성 자료 표시를 보고, 하나라도 아니면 멈춘다.
    "source": "offline" 은 저장된 파일이라는 뜻일 뿐이라 보지 않는다 (저장해 둔 토스증권 분봉도 offline 이다)."""
    if not os.path.exists(os.path.join(folder, DEMO_MARK)):
        raise ReportError("%s 는 demo.py 가 만든 폴더가 아닙니다 (공개용 쪽은 합성 자료로만 만듭니다)" % folder)
    summary = read_json(os.path.join(folder, "trader-kr", "today.json"))
    if not summary or summary.get("synthetic") is not True:
        raise ReportError("오늘 장 요약이 없거나 합성 자료가 아닙니다: %s" % os.path.join(folder, "trader-kr", "today.json"))
    tms = [os.path.join(folder, "trader-kr", "timemachine.json")]
    tms += [os.path.join(folder, c["dir"], "timemachine.json") for c in summary.get("candidates") or [] if c.get("dir")]
    for p in tms:
        doc = read_json(p)
        if doc is not None and doc.get("synthetic") is not True:
            raise ReportError("합성 자료가 아닌 재생 파일이 있습니다: %s" % p)
    for nm, res, _ in forward_files(os.path.join(folder, "trader-kr", "forward")):
        if res is None or res.get("synthetic") is not True:
            raise ReportError("합성 자료로 잰 결과가 아닌 미래 검증이 있습니다: %s" % nm)
    return summary


# 공개용 쪽마다 (파일, 한국어 (이름, 제목, 설명), 영어 (이름, 제목, 설명)). 제목과 설명은 검색 결과와 링크 미리보기에 나온다
SITE_PAGES = (
    ("index.html",
     ("데모 8단계 결과", "국내 주식 단타 한 건을 사기 전에 숫자로 따져 보기: 8단계 데모",
      "손절과 목표를 먼저 정하고 10,000번 재생, 수량 계산, 거래소 경고와 한도 점검까지 거치는 무료 공개 도구의 데모 화면입니다. 합성 자료로 만들었습니다."),
     ("Demo: the 8 steps", "Check one Korean stock day trade before you buy: the 8-step demo",
      "Demo of a free, open-source toolkit: stop and target first, 10,000 replays, position size from your maximum loss, and a PASS/BLOCK "
      "risk check. Made from synthetic data.")),
    ("today.html",
     ("오늘 장 한 번에 보기", "오늘 장 후보를 한 화면에서: 신호, 수량, 위험 점검 (데모)",
      "오늘 장의 후보마다 신호, 손절과 목표, 수량, 위험 점검 결과를 한 화면에 모은 데모입니다. 합성 자료로 만들었습니다."),
     ("Today in one view", "Today's candidates in one view: signal, size, risk check (demo)",
      "Demo page that puts each candidate's signal, stop, target, share count and risk check on one screen. Made from synthetic data.")),
    ("lab.html",
     ("실험실·미래 검증", "단타 규칙 48개, 운을 빼면 남는 것이 있나: 전략 실험실 (데모)",
      "시가 범위 돌파 규칙 48개를 워크포워드, PBO, Deflated Sharpe, Romano-Wolf, SPA, MCS 로 검정한 그림 화면입니다. 합성 자료로 만들었습니다."),
     ("Lab and forward tests", "48 day-trading rules: is anything left after luck? (strategy lab demo)",
      "Charts for walk-forward, PBO, deflated Sharpe ratio, Romano-Wolf, SPA and model confidence set tests on 48 opening-range breakout "
      "rules. Made from synthetic data.")),
    ("csv.html",
     ("내 CSV 검정하기", "내 백테스트가 운인지 CSV 한 장으로 확인하기 (무료, 설치 없음)",
      "규칙별 하루 수익률 CSV 를 고르면 시험한 규칙 수까지 감안해 운만으로도 나올 성적인지 브라우저 안에서 계산합니다. 파일은 기기 밖으로 나가지 않습니다. "
      "PBO, Deflated Sharpe, Romano-Wolf 포함."),
     ("Test your CSV", "Was my backtest just luck? Check it with one CSV (free, no install)",
      "Pick a CSV of daily returns per rule and see whether luck alone could have produced the results, given how many rules you tried. "
      "Includes PBO, deflated Sharpe ratio and Romano-Wolf. Runs in your browser: the file never leaves your device.")))
SOCIAL = "social-preview.png"                    # docs/ 의 1280x640 그림. 링크 미리보기에 쓴다


def page_url(base, code, name):
    """공개 주소. index.html 은 폴더 주소로 (같은 쪽이 두 주소로 잡히지 않게)."""
    return base + ("en/" if code == "en" else "") + ("" if name == "index.html" else name)


def with_meta(text, code, name, title, desc, base=None):
    """쪽의 제목을 바꾸고 검색 설명을 넣는다. base (공개 주소) 를 알면 대표 주소, 다른 언어 주소, 링크 미리보기도 넣는다."""
    head = ["<title>%s</title>" % esc(title), "<meta name='description' content='%s'>" % esc(desc)]
    if base:
        head.append("<link rel='canonical' href='%s'>" % esc(page_url(base, code, name)))
        head += ["<link rel='alternate' hreflang='%s' href='%s'>" % (h, esc(page_url(base, c, name))) for h, c in (
            ("ko", "ko"), ("en", "en"), ("x-default", "ko"))]
        head += ["<meta property='og:%s' content='%s'>" % (k, esc(v)) for k, v in (
            ("type", "website"), ("site_name", "day-trader-skill-kr"), ("title", title), ("description", desc),
            ("url", page_url(base, code, name)), ("locale", "en_US" if code == "en" else "ko_KR"), ("image", base + SOCIAL))]
        head.append("<meta name='twitter:card' content='summary_large_image'>")
    out, n = re.subn(r"<title>.*?</title>", lambda m: "".join(head), text, count=1, flags=re.S)
    if n != 1:
        raise ReportError("%s 에 제목이 없습니다" % name)
    return out


def sitemap(base):
    """검색 엔진에 낼 쪽 목록 (다른 언어의 같은 쪽도 함께)."""
    rows = []
    for name, _, _ in SITE_PAGES:
        links = "".join("<xhtml:link rel='alternate' hreflang='%s' href='%s'/>" % (c, esc(page_url(base, c, name))) for c in ("ko", "en"))
        rows += ["<url><loc>%s</loc>%s</url>" % (esc(page_url(base, c, name)), links) for c in ("ko", "en")]
    return ("<?xml version='1.0' encoding='UTF-8'?>\n<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9' "
            "xmlns:xhtml='http://www.w3.org/1999/xhtml'>\n%s\n</urlset>\n" % "\n".join(rows))


def site(folder, out_dir, repo=None, base=None):
    """데모 폴더로 공개용 쪽 여덟을 쓴다: index.html (8단계 결과), today.html (오늘 장 한 번에 보기), lab.html (실험실과 미래 검증),
    csv.html (본인 CSV 를 브라우저 안에서 검정, csvpage.py), en/ 아래 같은 쪽의 영어판 넷. csv.html 이 받아 쓰는 묶음과 예시 파일도 쓴다.
    base 는 공개 주소: 주면 사이트맵과 쪽마다 대표 주소, 링크 미리보기도 넣는다."""
    from krcommon import csvpage      # csvpage 가 이 파일을 불러 쓰므로 여기서 부른다
    summary = demo_only(folder)
    if base:
        if not re.match(r"https?://[^\s'\"<>]+$", base):
            raise ReportError("--base 는 https:// 로 시작하는 공개 주소입니다: %s" % base)
        base = base.rstrip("/") + "/"
    files = [(csvpage.BUNDLE_OUT, csvpage.bundle()[0]), (csvpage.EXAMPLE_OUT, csvpage.read(csvpage.EXAMPLE))]
    if base:
        files.append(("sitemap.xml", sitemap(base)))
    for k, code in enumerate(("ko", "en"), 1):
        en = code == "en"
        intro = SITE_INTRO_EN if en else SITE_INTRO
        for i, spec in enumerate(SITE_PAGES):
            name = spec[0]
            nav = [(p[k][0], None if i == j else p[0]) for j, p in enumerate(SITE_PAGES)]
            nav += [(("Repository" if en else "저장소"), repo)] if repo else []
            nav.append(("한국어", "../" + name) if en else ("English", "en/" + name))
            with lang(code):
                text = (demo_page(folder, nav, intro) if name == "index.html" else
                        today_page(summary, None, folder, True, nav, intro) if name == "today.html" else
                        demo_lab_page(folder, nav, intro) if name == "lab.html" else
                        csvpage.build(code, nav, repo, "../" if en else ""))
            files.append((("en/" if en else "") + name, with_meta(text, code, name, spec[k][1], spec[k][2], base)))
    out = [write(os.path.join(out_dir, *p.split("/")), text) for p, text in files]
    if base:
        with open(os.path.join(ROOT, "docs", SOCIAL), "rb") as fh:
            image = fh.read()
        with open(os.path.join(out_dir, SOCIAL), "wb") as fh:
            fh.write(image)
        out.append(os.path.join(out_dir, SOCIAL))
    return out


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
    fl.add_argument("--title")
    fl.add_argument("--synthetic", action="store_true", help="합성 자료라고 적는다")
    fl.add_argument("--out", default="trader-kr/report.html")
    fl.add_argument("--open", action="store_true")
    jn = sub.add_parser("journal", help="본인 거래 일지를 그림으로 (trader-kr/journal.html)")
    jn.add_argument("--journal", default="trader-kr/journal.jsonl")
    jn.add_argument("--config", default="trader-kr/config.json")
    jn.add_argument("--since", help="이 날짜(YYYY-MM-DD)부터")
    jn.add_argument("--out", default="trader-kr/journal.html")
    jn.add_argument("--open", action="store_true")
    lb = sub.add_parser("lab", help="실험실 결과와 잠근 규칙(미래 검증)을 그림으로 (trader-kr/lab.html)")
    lb.add_argument("--lab", default="trader-kr/lab.json", help="lab.py run --write 가 쓴 파일")
    lb.add_argument("--forward-dir", default=os.path.join("trader-kr", "forward"), help="lab.py forward 의 잠금·결과 폴더")
    lb.add_argument("--out", default="trader-kr/lab.html")
    lb.add_argument("--open", action="store_true")
    for p in (td, fl, jn, lb):
        p.add_argument("--en", action="store_true", help="영어로 (파일에서 옮긴 판정 문장은 한국어 그대로)")
    st = sub.add_parser("site", help="데모 폴더로 공개용 쪽 여덟 (합성 자료와 CSV 검정, 한국어와 영어)")
    st.add_argument("--demo", default="trader-kr-demo", help="demo.py 가 만든 폴더")
    st.add_argument("--out", default="_site")
    st.add_argument("--repo", help="머리 줄에 붙일 저장소 주소")
    st.add_argument("--base", help="공개 주소 (예: https://OWNER.github.io/REPO/). 사이트맵, 대표 주소, 링크 미리보기에 쓴다")
    ap.add_argument("--open", action="store_true", dest="open_top", help="만든 뒤 브라우저로 연다")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "site":
            for p in site(a.demo, a.out, a.repo, a.base):
                print("공개용 쪽을 %s 에 썼습니다." % p)
            return 0
        with lang("en" if getattr(a, "en", False) else "ko"):
            if a.cmd == "journal":
                text = journal_page(a.journal, a.config, a.since)
                out, want_open = a.out, a.open
            elif a.cmd == "lab":
                text = lab_page(a.lab, a.forward_dir)
                out, want_open = a.out, a.open
            elif a.cmd == "files":
                text = files_page(a.plan, a.orders, a.risk, a.timemachine, a.journal, a.lab, a.config, a.title,
                                  a.synthetic)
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
