#!/usr/bin/env python3
"""본인 백테스트 CSV 검정 (trader-kr-lab): 날짜와 규칙별 하루 수익률이 든 CSV 한 장을 실험실의 검정에 넣는다.
표준 라이브러리만 쓴다. 키도 네트워크도 쓰지 않는다. 주문을 내지 않는다.

    python csvcheck.py returns.csv                      # 첫 칸 날짜, 나머지 칸은 규칙마다 하루 수익률 (0.01 = 1%)
    python csvcheck.py returns.csv --unit pct           # 1 = 1% 로 적은 파일
    python csvcheck.py equity.csv --equity              # 하루 수익률 대신 누적 자산 곡선 (잔고, 1.00 1.02 ...)
    python csvcheck.py returns.csv --bench KOSPI        # KOSPI 칸을 모든 규칙에서 빼서 "지수보다 나은가" 를 묻는다
    python csvcheck.py returns.csv --tried 200          # 파일에 없는 것까지 모두 200개를 시험했을 때
    python csvcheck.py example-returns.csv              # 운만 있는 합성 규칙 12개 (같은 폴더의 예시)

파일:
  첫 줄은 이름, 첫 칸은 날짜 (2026-10-28, 2026/10/28, 2026.10.28, 20261028). 구분은 쉼표, 탭, 세미콜론. 날짜마다 한 줄이고,
  주나 달마다 한 줄이어도 된다. 빈칸은 쉰 날 (0) 로 친다. 비용을 뺀 수익률이어야 한다: 파일만 보고는 알 수 없다.
  시험했다가 버린 규칙도 넣어야 한다. 남긴 것만 넣으면 여기 나온 답은 실제보다 좋게 나온다. 읽을 수 없는 칸, 겹친 날짜가
  있으면 계산하지 않고 멈춘다. 누적 수익이나 가격처럼 보이는 칸이 있어도 멈추는데, 다 잡아내지는 못한다.

계산은 lab.py 와 같은 함수다 (번호는 trader-kr-lab/SKILL.md 의 "검증 방법"):
  전 기간      규칙마다 하루 평균이 0 보다 큰지의 한쪽 검정과 홀름 보정 (1번)
  워크포워드   앞에서부터 전체의 절반 길이의 창에서 하루 평균 (쉰 날은 0) 이 가장 큰 규칙을 고르고, 바로 뒤 (전체의 1/10, 5줄 이상.
               마지막 조각은 더 짧을 수 있다) 에만 적용하기를 되풀이한다 (2번). 그 창에서 성적이 난 줄이 10줄이 안 되는 규칙은
               고르지 않는다. 95% 구간은 그 성적을 덩어리째 (평균 4줄, 정상 부트스트랩) 2,000번 다시 뽑아 낸다
  PBO, DSR, Romano-Wolf, SPA, MCS, 샤프 깎기   4 ~ 9번. 거래당 R 대신 하루 수익률을 넣는다
  시험한 수    --tried 를 주거나 검정하지 못한 규칙이 있으면, 통과한 규칙마다 시험한 수만큼 곱한 p (본페로니) 도 5% 이하여야 센다
  알아볼 수 있는 크기   규칙 하나의 참 t 가 통과 문턱보다 0.84 (정규분포 80% 분위수) 크면 열 번에 여덟 번쯤 문턱을 넘는다.
               그 t 를 연 샤프로 바꾼 어림이다
성적이 난 줄이 10줄이 안 되거나 값이 늘 같은 규칙은 검정하지 않고 이름을 적는다. 검정한 규칙이 하나면 고르기를 보는 줄 (홀름,
워크포워드, PBO, DSR, SPA, MCS) 은 뜻이 없어 내지 않고, 하루 평균의 구간과 PSR·MinTRL, Romano-Wolf 문턱을 본다.
샤프는 하루 평균 / 하루 표준편차 (무위험 수익을 빼지 않음) 이고, 1년에 몇 줄인지는 날짜 간격으로 어림해 적는다 (--per-year 로 바꿈).
"""

import argparse
import concurrent.futures
import csv
import datetime
import io
import json
import math
import os
import pickle
import random
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab  # noqa: E402
from krcommon import glance, krx  # noqa: E402

MIN_ROWS = 30                 # MinTRL 논문 4절이 말하는 관측 30개
MIN_ACTIVE = lab.RW_MIN_DAYS  # 검정하고 고르려면 성적이 난 줄이 이만큼은 있어야 한다
CI_BOOT = 2000
SEED = 19
POWER = 0.8                   # 열 번에 여덟 번
ODD_SHARPE = 5.0              # 연 샤프가 이보다 높으면 파일부터 의심하라고 적는다
YEAR_GUESS = (250, 365, 52, 12)
BLANK = {"", "nan", "na", "n/a", "null", "none", "-"}
DATE = re.compile(r"^(\d{4})([-/.]?)(\d{1,2})\2(\d{1,2})\.?(?:[ T].*)?$")
METHOD = dict(glance.METHOD, size=("알아볼 수 있는 크기", "Detectable size"), one=("평균", "Mean"), psr=("PSR, MinTRL", "PSR, MinTRL"))
# 한 줄이 무엇인지에 따라 달라지는 말: 하루, 며칠, 성적 난 날, a day, days, daily
PERIOD = {"day": ("하루", "일", "날", "a day", "days", "daily"), "week": ("한 주", "주", "주", "a week", "weeks", "weekly"),
          "month": ("한 달", "개월", "달", "a month", "months", "monthly"), "row": ("한 줄", "줄", "줄", "a row", "rows", "per-row")}


class CheckError(Exception):
    """멈춘 까닭. str() 은 한국어, .en 은 영어."""

    def __init__(self, ko, en):
        super().__init__(ko)
        self.en = en


# ---------------------------------------------------------------- 읽기

def read_text(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        raise CheckError("파일을 읽지 못했습니다: %s" % e, "cannot read the file: %s" % e)
    codes = ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp949")   # 한글 엑셀의 "CSV (쉼표로 분리)" 는 cp949
    for enc in codes:
        try:
            return raw.decode(enc).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            pass
    raise CheckError("글자를 읽지 못했습니다. UTF-8 로 저장해 주세요", "cannot decode the text: save the file as UTF-8")


def parse_date(text):
    m = DATE.match(text.strip())
    if not m or (not m.group(2) and len(m.group(3) + m.group(4)) != 4):
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(3)), int(m.group(4)))
    except ValueError:
        return None


def parse_cell(cell):
    """(값 (빈칸이면 None, 숫자가 아니면 nan), % 를 붙였나)."""
    c = cell.strip().replace("\u2212", "-")
    if c.lower() in BLANK:
        return None, False
    try:
        v = float(c[:-1] if c.endswith("%") else c)
    except ValueError:
        v = float("nan")
    return (v if abs(v) <= 1e15 else float("nan")), c.endswith("%")


def read_table(path):
    """(규칙 이름들, 날짜들 (오래된 것부터), 규칙마다 값 목록 (빈칸은 None), % 를 붙인 칸이 있었나)."""
    text = read_text(path)
    head = text.lstrip().split("\n", 1)[0]
    sep = max(",\t;", key=head.count)
    try:
        rows = [(i, r) for i, r in enumerate(csv.reader(io.StringIO(text), delimiter=sep), 1) if any(c.strip() for c in r)]
    except csv.Error as e:
        raise CheckError("CSV 로 읽지 못했습니다: %s" % e, "cannot parse the file as CSV: %s" % e)
    if not rows:
        raise CheckError("빈 파일입니다", "the file is empty")
    names = [c.strip() for c in rows[0][1]][1:]
    while names and not names[-1]:
        names.pop()                                # 줄 끝에 남은 구분 글자
    if parse_date(rows[0][1][0]):
        raise CheckError("첫 줄에 이름이 없습니다. 첫 줄을 date,규칙이름,... 으로 적어 주세요", "the first line has no names: write date,rule_name,... on it")
    if not names:
        raise CheckError("날짜 말고 다른 칸이 없습니다. 첫 칸은 날짜, 그 뒤 칸은 규칙마다 하루 수익률입니다",
                         "there is no column after the dates: put one column of returns per rule")
    if not all(names):
        raise CheckError("이름이 빈 칸이 있습니다 (%d번째 칸)" % (names.index("") + 2), "column %d has no name" % (names.index("") + 2))
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise CheckError("같은 이름이 두 번 나옵니다: %s" % ", ".join(twice[:3]), "a name appears twice: %s" % ", ".join(twice[:3]))
    got, percent, plain = {}, False, False
    for line, r in rows[1:]:
        d = parse_date(r[0])
        if d is None:
            s = r[0].strip()[:20]
            raise CheckError("%d번째 줄의 날짜 %r 를 읽지 못했습니다. 2026-10-28 처럼 적어 주세요" % (line, s),
                             "line %d: cannot read the date %r, write it like 2026-10-28" % (line, s))
        if d in got:
            raise CheckError("%s 가 두 번 나옵니다 (%d번째 줄). 날짜마다 한 줄이어야 합니다" % (d, line),
                             "line %d: %s appears twice, keep one line per date" % (line, d))
        if any(c.strip() for c in r[len(names) + 1:]):
            raise CheckError("%d번째 줄의 칸이 첫 줄보다 많습니다" % line, "line %d has more cells than the first line" % line)
        vals = []
        for n, cell in zip(names, r[1:] + [""] * len(names)):
            v, pc = parse_cell(cell)
            if v is not None and not math.isfinite(v):
                s = cell.strip()[:20]
                raise CheckError("%d번째 줄 %s 칸의 %r 를 숫자로 읽지 못했습니다" % (line, n, s), "line %d, column %s: %r is not a number I can use" % (line, n, s))
            percent, plain = percent or pc, plain or bool(v and not pc)
            vals.append(v)
        got[d] = vals
    if percent and plain:
        raise CheckError("% 를 붙인 칸과 붙이지 않은 칸이 섞여 있습니다. 한 가지로 맞춰 주세요", "some cells have a % sign and some do not: use one form")
    dates = sorted(got)
    return names, dates, [[got[d][i] for d in dates] for i in range(len(names))], percent


def to_returns(name, xs):
    """누적 자산 곡선을 하루 수익률로. 시작 전 빈칸은 쉰 날, 중간 빈칸은 앞값 그대로."""
    out, prev = [], None
    for x in xs:
        if x is not None and x <= 0:
            raise CheckError("%s 칸에 0 이하인 값이 있어 자산 곡선으로 읽을 수 없습니다" % name,
                             "column %s has a value at or below zero, so it is not an equity curve" % name)
        out.append(None if prev is None or x is None else x / prev - 1)
        prev = prev if x is None else x
    return out[1:]


def looks_cumulative(xs):
    """하루 수익률이 아니라 누적 수익이나 가격처럼 보이면 그 까닭 (한국어, 영어). 누적 수익은 이웃한 값이 닮는다: 닮은 정도 (1차
    자기상관) 가 문턱을 넘으면 멈춘다. 짧은 파일에서는 누적 수익도 덜 닮아 보여 문턱을 낮춘다. 모의 자료 (30 ~ 1,000줄) 에서 누적
    수익은 열에 아홉 넘게 걸리고 날마다 독립인 수익률은 0.1% 이하만 걸렸다. 여러 날 겹쳐 들고 있는 규칙은 하루 수익률도 이웃한 값이
    닮아 짧은 파일에서 잘못 걸릴 수 있다 (--as-is)."""
    v = [x for x in xs if x]
    if len(v) < 20:
        return None
    if min(v) > 0:
        return "음수가 한 번도 없습니다", "it is never negative"
    m = statistics.mean(v)
    s = sum((x - m) ** 2 for x in v)
    if s > 0 and sum((a - m) * (b - m) for a, b in zip(v, v[1:])) / s > min(0.9, max(0.5, 1 - 15.0 / len(v))):
        return "앞 값과 다음 값이 너무 닮았습니다", "each value is too close to the one before"
    return None


def load(path, unit=None, equity=False, bench=None, as_is=False):
    """CSV 를 읽어 {names, dates, cols (단위를 맞춘 값, 빈칸은 0), on (성적이 난 줄인가), blanks, unit, bench} 로."""
    names, dates, cols, percent = read_table(path)
    if bench is not None:
        if bench not in names:
            raise CheckError("--bench %s 칸이 없습니다. 있는 칸: %s" % (bench, ", ".join(names[:8])),
                             "there is no column %s for --bench, the columns are: %s" % (bench, ", ".join(names[:8])))
        if len(names) == 1:
            raise CheckError("기준 말고 규칙 칸이 없습니다", "there is no rule besides the benchmark")
        if any(x is None for x in cols[names.index(bench)]):
            raise CheckError("--bench %s 칸에 빈칸이 있습니다. 기준은 줄마다 값이 있어야 합니다" % bench,
                             "column %s has blank cells: the benchmark needs a value on every line" % bench)
    unit = {"%": "pct", None: "ratio"}.get(unit, unit)
    if equity:
        cols = [to_returns(n, xs) for n, xs in zip(names, cols)]
        dates, unit = dates[1:], "ratio"
    elif not as_is:
        for n, xs in zip(names, cols):
            why = looks_cumulative(xs)
            if why:
                raise CheckError("%s 칸이 하루 수익률로 보이지 않습니다: %s. 누적 자산 곡선이면 --equity, 하루 수익률이 맞으면 --as-is 를 "
                                 "붙여 주세요" % (n, why[0]),
                                 "column %s does not look like returns: %s. Add --equity for an equity curve, or --as-is if these are returns" % (n, why[1]))
    if len(dates) < MIN_ROWS:
        raise CheckError("수익률이 %d줄뿐입니다. %d줄은 있어야 합니다" % (len(dates), MIN_ROWS) + (" (자산 곡선이면 날짜 %d개)" % (MIN_ROWS + 1) if equity else ""),
                         "only %d lines of returns, at least %d are needed" % (len(dates), MIN_ROWS) + (" (%d dates for an equity curve)" % (MIN_ROWS + 1) if equity else ""))
    if percent and not equity:
        unit = "pct"
    if unit == "ratio" and not equity:
        size = [abs(x) for xs in cols for x in xs if x]
        if size and statistics.median(size) > 0.2:
            raise CheckError("값이 대개 20% 를 넘습니다. 1 이 1% 라는 뜻이면 --unit pct, 돈이나 R 이면 --unit 원 처럼 단위 이름을 붙여 주세요",
                             "most values are above 20%. Add --unit pct if 1 means 1%, or --unit USD if these are amounts of money")
    blanks = sum(1 for n, xs in zip(names, cols) if n != bench for x in xs if x is None)
    k = 100.0 if unit == "ratio" else 1.0
    on = [[x is not None and abs(x) >= 1e-12 for x in xs] for xs in cols]
    cols = [[x * k if o else 0.0 for x, o in zip(xs, os_)] for xs, os_ in zip(cols, on)]
    if bench is not None:
        i = names.index(bench)
        base = cols[i]
        names, cols, on = names[:i] + names[i + 1:], cols[:i] + cols[i + 1:], on[:i] + on[i + 1:]
        cols = [[round(a - b, 10) for a, b in zip(xs, base)] for xs in cols]
    return {"names": names, "dates": [d.isoformat() for d in dates], "cols": cols, "on": on, "blanks": blanks,
            "unit": "%" if unit in ("ratio", "pct") else unit, "bench": bench}


def per_year(dates):
    """날짜 간격으로 어림한 1년치 줄 수. 흔한 값 (250, 365, 52, 12) 에서 12% 안이면 그 값."""
    a, b = (datetime.date.fromisoformat(d) for d in (dates[0], dates[-1]))
    r = (len(dates) - 1) * 365.25 / (b - a).days
    near = min(YEAR_GUESS, key=lambda y: abs(r / y - 1))
    return near if abs(r / near - 1) <= 0.12 else max(1, int(round(r)))


def period_of(dates):
    """한 줄이 하루, 한 주, 한 달 가운데 무엇인가. 거래한 날만 적은 파일처럼 간격이 들쭉날쭉하면 그냥 한 줄이다."""
    if per_year(dates) >= 200:
        return "day"
    ds = [datetime.date.fromisoformat(d) for d in dates]
    gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
    for kind, lo, hi in (("week", 5, 9), ("month", 26, 35)):
        if sum(lo <= g <= hi for g in gaps) >= 0.9 * len(gaps):
            return kind
    return "row"


# ---------------------------------------------------------------- 계산

def set_aside(xs, on):
    """검정하지 않을 까닭: 성적이 난 줄이 모자라거나 (few) 흔들림이 없음 (flat). 검정할 수 있으면 None."""
    if sum(on) < MIN_ACTIVE:
        return "few"
    if statistics.stdev(xs) <= 1e-9 * max(map(abs, xs)) or any(lab.omega2_fast(xs, 1.0 / n) <= 0 for n in lab.BLOCK_LENGTHS):
        return "flat"
    return None


def block_ci(xs, seed=SEED, n=CI_BOOT, q=lab.BLOCK_Q):
    """평균의 95% 구간: 덩어리째 (정상 부트스트랩) 다시 뽑은 평균의 2.5% 와 97.5% 분위수."""
    if len(xs) < 2:
        return None
    rng = random.Random(seed)
    T = len(xs)
    means = sorted(sum(map(xs.__getitem__, lab.stationary_indices(T, q, rng))) / T for _ in range(n))
    return means[int(0.025 * n)], means[min(n - 1, int(0.975 * n))]


def bonferroni_cut(sr, T, tries):
    """시험을 tries 번 한 것을 감안한 조정 p 와 깎은 샤프 (줄 단위). 한쪽 검정, lab.haircut 의 본페로니와 같은 계산."""
    pa = min(1.0, tries * lab.t_sf(sr * math.sqrt(T), T - 1))
    return pa, (lab.t_isf(pa, T - 1) / math.sqrt(T) if pa < 0.5 else 0.0)


def detectable_year(cut, T, year):
    """통과 문턱 (t) 이 cut 일 때 열 번에 여덟 번쯤 알아볼 수 있는 연 샤프 (어림)."""
    return (max(cut, 0.0) + statistics.NormalDist().inv_cdf(POWER)) * math.sqrt(year / float(T))


def _task(job):
    kind, args, kw = job
    return getattr(lab, kind)(*args, **kw)


def run_tasks(jobs, workers):
    """검정들을 프로세스에 나눠 돌린다 (답은 같다). 나눌 수 없으면 차례로."""
    if workers > 1:
        try:
            pickle.dumps(_task)                    # 이 파일을 다른 이름으로 불러 쓴 코드에서는 자식이 찾지 못한다
            with concurrent.futures.ProcessPoolExecutor(workers) as pool:
                return list(pool.map(_task, jobs))
        except (ImportError, NotImplementedError, OSError, pickle.PicklingError, concurrent.futures.BrokenExecutor):
            pass
    return [_task(j) for j in jobs]


def seconds_guess(S, T, workers):
    """걸릴 시간 어림 (초). Romano-Wolf 를 덩어리 길이 셋으로 돌리는 몫이 거의 전부다."""
    return S * T * lab.RW_BOOT * 1.0e-6 * math.ceil(3.0 / workers)


def check(doc, year=None, tried=None, workers=1, run=None):
    """검정하고 결과를 dict 로. run 은 오래 걸리는 검정 목록을 받아 답 목록을 주는 함수 (없으면 run_tasks. 브라우저판이 나눠 돌릴 때 쓴다)."""
    dates, T, files = doc["dates"], len(doc["dates"]), len(doc["names"])
    if tried is not None and tried < files:
        raise CheckError("--tried 는 파일에 든 규칙 수 (%d) 이상입니다. 파일에 든 것까지 모두 센 수를 적어 주세요" % files,
                         "--tried must be at least the number of rules in the file (%d): count them all" % files)
    why = [set_aside(xs, on) for xs, on in zip(doc["cols"], doc["on"])]
    aside = [{"rule": n, "why": w, "active": sum(on)} for n, w, on in zip(doc["names"], why, doc["on"]) if w]
    names, cols, on = ([v for v, w in zip(doc[k], why) if not w] for k in ("names", "cols", "on"))
    if not names:
        raise CheckError("검정할 규칙이 없습니다. 성적이 난 줄이 %d줄이 안 되거나 값이 늘 같습니다" % MIN_ACTIVE,
                         "no rule can be tested: fewer than %d active lines, or the value never changes" % MIN_ACTIVE)
    M, tries = len(names), max(files, tried or 0)
    year = year or per_year(dates)
    act = [[{"date": d, "R_net": x} for d, x in zip(dates, xs) if x or doc["bench"]] for xs in cols]     # 기준을 빼면 쉰 줄도 성적이 난다
    full = [[{"date": d, "R_net": x, "on": o} for d, x, o in zip(dates, xs, os_)] for xs, os_ in zip(cols, on)]
    sharpes, ps = [lab.sharpe(xs) for xs in cols], [lab.one_sided_p(xs) for xs in cols]
    table = [{"rule": n, "trades": sum(o), "avg_R_net": sig(sum(xs) / T), "sharpe_year": round(s * math.sqrt(year), 3),
              "p": round(p, 4), "p_holm": round(h, 4)} for n, o, xs, s, p, h in zip(names, on, cols, sharpes, ps, lab.holm(ps))]
    res = {"kind": "returns", "rules": files, "tested": M, "tries": tries, "tried": tried, "set_aside": aside, "sessions": T,
           "dates": [dates[0], dates[-1]], "per_year": year, "period": period_of(dates), "unit": doc["unit"], "bench": doc["bench"],
           "blanks": doc["blanks"], "table": table}

    jobs = [("romano_wolf", (act, dates, names, SEED), {"q": 1.0 / n}) for n in lab.BLOCK_LENGTHS]
    if M > 1:
        jobs += [("spa", (act, dates, names, SEED), {}), ("mcs", (act, dates, names, SEED), {}), ("pbo_cscv", (full, dates, MIN_ACTIVE), {})]
    out = run(jobs) if run else run_tasks(jobs, workers)
    rw = res["rw"] = out[lab.BLOCK_LENGTHS.index(int(round(1 / lab.BLOCK_Q)))]
    rw["by_block"] = [lab.rw_brief(r, n) for r, n in zip(out[:3], lab.BLOCK_LENGTHS)]
    cut = rw["d1"]                                 # 성적이 짧은 기간에 몰린 규칙이 있으면 다시 뽑기 문턱을 못 낸다 (None)
    if cut is not None and tries > M:              # 파일에서 검정한 것보다 많이 시험했다: 통과한 규칙마다 본페로니도 본다
        cut = max(cut, lab.t_isf(lab.RW_LEVEL / tries, T - 1))
    res["detectable_year"] = round(detectable_year(cut, T, year), 2) if cut is not None else None
    res["passed_rules"] = [r["rule"] for r in rw["rows"] if r["reject"] and (
        tries <= M or bonferroni_cut(sharpes[names.index(r["rule"])], T, tries)[0] <= lab.RW_LEVEL)]
    res["passed"] = len(res["passed_rules"])

    if M > 1:
        res["spa"], res["mcs"], pbo = out[3:]
        train, test = T // 2, max(5, T // 10)
        folds, oos = lab.walk_forward(full, dates, names, train, test, MIN_ACTIVE)
        xs = [x["R_net"] for x in oos]
        ci = block_ci(xs)
        res["folds"], res["settings"] = folds, {"train": train, "test": test, "min_active": MIN_ACTIVE}
        res["oos"] = {"trades": len(xs), "avg_R_net": sig(sum(xs) / len(xs)) if xs else None,
                      "ci": [sig(v) for v in ci] if ci else None}
        res["pbo"] = pbo
        if res["pbo"]:
            res["pbo"]["metric"] = "한 줄 평균 (워크포워드와 같은 기준)"
        res["dsr"], res["haircut"] = lab.deflated_sharpe(act, dates, names), lab.haircut(act, dates, names)
        k = math.sqrt(year / float(lab.YEAR_SESSIONS))              # lab.py 는 1년을 250 거래일로 친다
        for r in ([res["dsr"]] if res["dsr"] else []) + (res["haircut"] or {"rows": []})["rows"]:
            for key in r:
                if "_year" in key:
                    r[key] = round(r[key] * k, 3)
    else:
        xs, sr, (skew, kurt) = cols[0], sharpes[0], lab.skew_kurt(cols[0])
        ci, psr, need = block_ci(xs), lab.prob_sharpe(sr, 0.0, T, skew, kurt), lab.min_track_record(sr, 0.0, skew, kurt)
        res["one"] = {"avg": sig(sum(xs) / T), "ci": [sig(v) for v in ci],
                      "psr": round(psr, 4) if psr is not None else None, "mintrl": math.ceil(need) if need is not None else None}
    if tries > M:
        i = max(range(M), key=lambda j: sharpes[j])
        if sharpes[i] > 0:
            pa, h = bonferroni_cut(sharpes[i], T, tries)
            res["tried_cut"] = {"rule": names[i], "sharpe_year": table[i]["sharpe_year"], "p": float("%.4g" % pa),
                                "hsr_year": round(h * math.sqrt(year), 3)}
    return res


# ---------------------------------------------------------------- 글

def pick(en):
    return (lambda ko, e: e) if en else (lambda ko, e: ko)


def sig(v):
    """유효숫자 6자리. 소수점 아래 자릿수로 자르면 단위가 작은 (예: 비트코인) 평균이 0 이 된다."""
    return float("%.6g" % v)


def num(v, unit):
    return ("%+.3f" if v == 0 or abs(v) >= 0.01 else "%+.3g") % v + ("%" if unit == "%" else " " + unit)


# --bench 를 주면 0 은 "기준과 같다" 는 뜻이라, 벌었다·잃었다를 기준보다 나았다·못했다로 바꿔 적는다
BENCH_KO = (("전 기간 평균이 0 보다 큰 규칙이 있나", "전 기간에 기준보다 나은 규칙이 있나"), ("나머지에서도 벌었나", "나머지에서도 기준보다 나았나"),
            ("절반 이상 잃음", "절반 이상 못함"), ("절반 넘게 벌었음", "절반 넘게 나았음"), ("잃은 비율", "못한 비율"), ("매매 안 함", "기준"))
BENCH_EN = (("Is any rule above zero overall?", "Is any rule above the benchmark?"), ("pick earn on the other?", "pick beat it on the other?"),
            ("half or more lost", "half or more behind"), ("lost in", "behind in"), ("beat not trading?", "beat the benchmark?"),
            ("Is not trading ruled out", "Is the benchmark ruled out"))


def glance_rows(res, en=False):
    """한눈에 보기 줄. 고르기·동시 검정 줄은 lab.py 와 같은 글 (glance.rows) 을 쓰고, 수익률이라 달라지는 줄만 여기서 쓴다."""
    t, unit, bench, T = pick(en), res["unit"], res["bench"], res["sessions"]
    each, many = (PERIOD[res["period"]][3:5] if en else PERIOD[res["period"]][:2])
    count = lambda n: "%s %s" % (format(n, ","), many) if en else format(n, ",") + many
    unknown = t("말할 수 없음", "cannot say")
    base = {r["key"]: r for r in glance.rows(res, en)}
    out = []

    def add(key, q, a, n, found):
        out.append({"key": key, "q": q, "a": a, "n": n, "found": found})

    def answer(lo, hi):
        if lo <= 0 <= hi:
            return unknown
        if bench:
            return t("나았음", "yes") if lo > 0 else t("못했음", "no, it fell behind")
        return t("벌었음", "yes") if lo > 0 else t("잃었음", "no, it lost")

    def mean_text(v, lo, hi):
        a, b, c = num(v, unit), num(lo, unit), num(hi, unit)
        return "%s %s (95%% CI %s to %s)" % (a, each, b, c) if en else "%s %s (95%% 구간 %s ~ %s)" % (each, a, b, c)

    one = res["tested"] == 1
    if one:
        o = res["one"]
        add("one", t("평균이 기준보다 나은가", "Is the mean above the benchmark?") if bench else t("평균이 0 보다 큰가", "Is the mean above zero?"),
            answer(*o["ci"]), mean_text(o["avg"], *o["ci"]), o["ci"][0] > 0)
        if o["psr"] is not None:
            ok = o["psr"] >= lab.DSR_LEVEL
            need = (t("%s 필요, 지금 %s", "needs %s, has %s") % (count(o["mintrl"]), count(T)) if o["mintrl"]
                    else t("평균이 0 이하라 늘려도 안 닿음", "mean at or below zero, more data will not help"))
            add("psr", t("참 샤프가 0 보다 큰가", "Is the true Sharpe above zero?"), t("그렇다", "yes") if ok else unknown,
                t("확률 %s (기준 95%%), %s", "chance %s (needs 95%%), %s") % (krx.pct_str(o["psr"], 1), need), ok)
    else:
        o = res["oos"]
        q = (t("고른 규칙이 그 뒤에도 기준보다 나았나", "Did the picked rules beat it later?") if bench
             else t("고른 규칙이 그 뒤에도 벌었나", "Did the picked rules make money later?"))
        if not o["ci"]:
            add("oos", q, t("계산 안 함", "not computed"), t("앞 기간에 고를 만한 규칙이 없었음", "no rule was active enough to pick"), None)
        else:
            add("oos", q, answer(*o["ci"]), mean_text(o["avg_R_net"], *o["ci"]) + ", " + count(o["trades"]), o["ci"][0] > 0)
    for key in (("rw",) if one else ("table", "pbo", "dsr", "rw", "spa", "mcs", "haircut")):
        r = base[key]
        if key == "rw" and one:
            r["q"] = t("덩어리째 다시 뽑아도 문턱을 넘나", "Does it clear the bootstrap cut-off?")
            r["a"] = t("넘음", "yes") if r["found"] else unknown
            r["n"] = r["n"].replace("가장 큰 t", "t").replace("largest t", "t")
        r["n"] = r["n"].replace("거래일이나 거래가 모자람", "성적 난 줄이 모자람").replace("too few sessions or trades", "too few active rows")
        if bench:
            for a, b in (BENCH_EN if en else BENCH_KO):
                r["q"], r["a"], r["n"] = (r[k].replace(a, b) for k in ("q", "a", "n"))
        if key != "haircut" or "tried_cut" not in res:
            out.append(r)
    if "tried_cut" in res:
        c, ok = res["tried_cut"], res["tried_cut"]["p"] <= lab.RW_LEVEL
        add("haircut", t("%d개를 시험한 것을 감안해도 남나" % res["tries"], "Anything left after %d tries?" % res["tries"]),
            t("남음", "yes") if ok else unknown,
            t("가장 높은 연 샤프 %+.2f -> %+.2f, p %.3f (본페로니)", "best Sharpe %+.2f to %+.2f a year, p %.3f (Bonferroni)") % (
                c["sharpe_year"], c["hsr_year"], c["p"]), ok)
    q = t("이 자료로 알아볼 수 있는 우위는", "How big an edge could this data show?")
    if res["detectable_year"] is None:
        add("size", q, t("계산 안 함", "not computed"), t("성적이 짧은 기간에 몰린 규칙이 있어 문턱을 못 냄", "no cut-off: some rule was active only in a short stretch"), None)
    else:
        add("size", q, t("연 샤프 %.1f 이상", "Sharpe %.1f or more") % res["detectable_year"],
            t("%s, 그 크기면 열 번에 여덟 번쯤 알아봄 (어림)", "%s, that size is seen about 8 times in 10 (rough)") % count(T), None)
    return out


def verdict(res, en=False):
    t, bench, tries, n = pick(en), res["bench"], res["tries"], res["passed"]
    best = max(r["avg_R_net"] for r in res["table"])
    killed = res["rw"]["rejected"] > 0 and not n              # 파일에 든 것끼리는 통과했지만 시험한 수를 감안하면 아니다
    luck = t("운과 구별되지 않습니다. 남는다고 말할 근거가 없습니다.", "This cannot be told apart from luck.")
    if res["detectable_year"] is None:
        miss = t(" 우위가 없다는 뜻은 아닙니다. 성적이 짧은 기간에 몰린 규칙이 있어 함께 검정하는 문턱을 낼 수 없었습니다.",
                 " That is not proof of no edge: some rule was active only in a short stretch, so the joint test has no cut-off.")
    else:
        given = (t("이 길이와 시험한 수로는", "with this length and this many tries") if tries > res["tested"] else t("이 길이로는", "at this length"))
        miss = t(" 우위가 없다는 뜻은 아닙니다. %s 연 샤프 %.1f 인 우위도 열 번에 두 번쯤 놓치고, 더 작으면 더 자주 놓칩니다." % (given, res["detectable_year"]),
                 " That is not proof of no edge: even a true Sharpe of %.1f is missed about 2 times in 10 %s, and a smaller one more often." % (
                     res["detectable_year"], given))
    announced = False
    if res["tested"] == 1:
        lo, hi = res["one"]["ci"]
        if hi < 0:
            s = t("이 기간에 기준보다 못했습니다.", "It fell behind the benchmark over this period.") if bench else t(
                "이 기간에 잃었습니다.", "It lost money over this period.")
        elif best <= 0:
            s = t("이 기간 평균이 기준 이하입니다. 기준보다 낫다고 말할 근거가 없습니다.", "Its mean is not above the benchmark, so there is no case that it is better.") if bench else t(
                "이 기간 평균이 0 이하입니다. 번다고 말할 근거가 없습니다.", "Its mean is not above zero, so there is no case that it earns.")
        elif killed:
            s = t("이 규칙 하나만 보면 문턱을 넘지만, %d개를 시험한 것을 감안하면 넘지 못합니다. 운과 구별되지 않습니다.",
                  "On its own it clears the cut-off, but not after %d tries. It cannot be told apart from luck.") % tries
        elif lo > 0 and n:
            announced = True
            s = t("이 기간의 성적은 운으로 보기 어렵습니다.", "Luck alone is an unlikely reason for this record.")
            if tries == 1:
                s += t(" 다만 이 규칙을 고르기까지 다른 것도 시험했다면 답이 달라집니다 (--tried).", " If you tried other rules before this one, the answer changes (--tried).")
        elif n:
            s = t("답이 갈립니다. 다시 뽑기 문턱은 넘었지만 평균의 95% 구간이 0 을 포함합니다. 남는다고 말하기에는 이릅니다.",
                  "The checks disagree: it clears the bootstrap cut-off, but the 95% interval of the mean includes zero. Too early to say anything is left.")
        elif lo > 0:
            s = t("답이 갈립니다. 평균의 95% 구간은 0 보다 위지만 다시 뽑기 문턱은 넘지 못했습니다. 남는다고 말하기에는 이릅니다.",
                  "The checks disagree: the 95% interval of the mean is above zero, but it does not clear the bootstrap cut-off. Too early to say anything is left.")
        else:
            s = luck + miss
    else:
        lo, hi = res["oos"]["ci"] or (0, 0)
        after = t("고른 뒤에도 기준보다 나았", "The picks stayed ahead of the benchmark") if bench else t("고른 뒤에도 벌었", "The picks kept earning")
        fell = t("고른 규칙이 그 뒤에 기준보다 못했습니다.", "The picked rules fell behind the benchmark afterwards.") if bench else t(
            "고른 규칙이 그 뒤에 잃었습니다.", "The picked rules lost money afterwards.")
        inside = t("파일에 든 것끼리 함께 검정하면 통과하는 규칙이 있지만, %d개를 시험한 것을 감안하면 없습니다.",
                   "Some rule passes the joint test within this file, but none does after %d tries.") % tries
        passes = t("함께 검정해도 통과하는 규칙이 %d개 있습니다.", "Rules that pass the joint test: %d.") % n
        announced = n > 0
        if best <= 0 and lo > 0 and not n:
            s = after + (t("지만, 검정한 규칙 %d개 모두 전 기간 평균은 기준 이하이고 함께 검정하면 통과하는 규칙이 없습니다. 우연일 수 있습니다.",
                           ", but over the whole period none of the %d rules has a mean above the benchmark, and none passes the joint test. It may be luck.") if bench
                         else t("지만, 검정한 규칙 %d개 모두 전 기간 평균은 0 이하이고 함께 검정하면 통과하는 규칙이 없습니다. 우연일 수 있습니다.",
                                ", but over the whole period none of the %d rules has a mean above zero, and none passes the joint test. It may be luck.")) % res["tested"]
        elif best <= 0 and not n:
            s = t("검정한 규칙 %d개 모두 이 기간 평균이 기준 이하입니다. 기준보다 나은 규칙이 없습니다.", "None of the %d rules has a mean above the benchmark.") % res["tested"] if bench else t(
                "검정한 규칙 %d개 모두 이 기간 평균이 0 이하입니다. 남는 규칙이 없습니다.", "None of the %d rules has a mean above zero.") % res["tested"]
        elif lo > 0:
            s = after + (t("고, ", ". ") + passes if n else t("습니다. ", ". ") + inside + t(" 우연일 수 있습니다.", " It may be luck.") if killed
                         else t("지만, 함께 검정하면 통과하는 규칙이 없습니다. 우연일 수 있습니다.", ", but no rule passes the joint test. It may be luck."))
        elif hi < 0:
            s = fell + (" " + passes if n else " " + inside if killed else "")
        elif n:
            s = passes + (t(" 하지만 앞에서 고른 규칙이 그 뒤에도 기준보다 나았다고는 말할 수 없습니다.", " But the picks cannot be said to have beaten the benchmark afterwards.") if bench
                          else t(" 하지만 앞에서 고른 규칙이 그 뒤에도 벌었다고는 말할 수 없습니다.", " But the picks cannot be said to have earned afterwards."))
        else:
            s = (inside + " " if killed else "") + luck + miss
    if announced:
        by = [sum(1 for r in res["passed_rules"] if r in b.get("passed", ())) for b in res["rw"]["by_block"]]
        if min(by) < n:
            s += t(" 이 통과는 덩어리 길이에 기대고 있습니다 (%s줄 덩어리에서 %s개).", " That depends on the block length: %s rows give %s.") % (
                ("·" if not en else ", ").join(map(str, lab.BLOCK_LENGTHS)), ("·" if not en else ", ").join(map(str, by)))
        s += t(" 지난 자료 한 벌의 답이니, 규칙을 잠그고 앞으로의 자료로 다시 확인하세요.", " It is one past data set: lock the rule and check it on new data.")
    return s


def verdict_basis(res, en=False):
    """판정을 무엇으로 만들었나. 시험한 수가 검정한 수보다 많으면 그 수로 낸 본페로니 보정도 판정에 들어간다 (check 의 passed_rules)."""
    t, base = pick(en), METHOD["one" if res["tested"] == 1 else "oos"][en]
    if res["tries"] > res["tested"]:
        return t("판정은 %s, Romano-Wolf 두 줄에 시험한 수 %d개의 본페로니 보정을 더해 만들고 나머지는 참고",
                 "the verdict uses the %s and Romano-Wolf lines plus a Bonferroni check for the %d tries, the rest is for reference") % (base, res["tries"])
    return t("판정은 %s, Romano-Wolf 두 줄로 만들고 나머지는 참고",
             "the verdict uses the %s and Romano-Wolf lines, the rest is for reference") % base


def report(res, source, en=False):
    t, unit, bench, aside = pick(en), res["unit"], res["bench"], res["set_aside"]
    word = PERIOD[res["period"]]
    L = [t("백테스트 검정: %s, 규칙 %d개, %s %d개 (%s ~ %s, 1년을 %g개로 침)", "Backtest check: %s, rules: %d, %s: %d (%s to %s, %g a year)") % (
        source, res["rules"], t("날짜", "dates"), res["sessions"], res["dates"][0], res["dates"][1], res["per_year"])]
    if res["blanks"]:
        L.append(t("빈칸 %s개는 쉰 날 (0) 로 쳤습니다.", "Blank cells counted as idle (0): %s.") % format(res["blanks"], ","))
    if bench:
        L.append(t("기준: %s. 모든 규칙에서 기준을 뺐으므로, 아래 0 은 본전이 아니라 기준과 같다는 뜻입니다.",
                   "Benchmark: %s. It is subtracted from every rule, so zero below means the same as the benchmark, not break-even.") % bench)
    if aside:
        names = ", ".join(r["rule"] for r in aside[:5]) + (", ..." if len(aside) > 5 else "")
        L.append(t("성적 난 줄이 %d줄이 안 되거나 값이 늘 같아 검정하지 않은 규칙 %d개: %s. 시험한 수에는 셉니다.",
                   "Not tested, with fewer than %d active rows or a value that never changes: %d (%s). They still count as tries.") % (
                       MIN_ACTIVE, len(aside), names))
    top = sorted(res["table"], key=lambda r: -r["sharpe_year"])[:5]
    if top[0]["sharpe_year"] > ODD_SHARPE:
        L.append(t("연 샤프가 %g 를 넘는 규칙이 있습니다. 줄이 적거나 규칙이 많으면 운으로도 나오지만, 누적 수익을 넣었거나 미래 정보가 섞여도 이렇게 나옵니다. "
                   "파일부터 확인하세요.",
                   "Some rule has a yearly Sharpe above %g. Luck can do that with few rows or many rules, but so can cumulative values or look-ahead: "
                   "check the file first.") % ODD_SHARPE)
    w = max([krx.text_width(r["rule"]) for r in top] + [8])
    L += ["", t("전 기간 성적 (고르기 전, 참고)", "Whole period (before any picking, for reference)") + (
        t(", 연 샤프가 높은 5개", ", top 5 by Sharpe") if res["tested"] > 5 else "") + ":"]
    heads = ((13, t(word[0] + " 평균", word[5] + " mean")), (8, t("연 샤프", "Sharpe")), (13, t("성적 난 " + word[2], "active " + word[4])),
             (8, t("보정 p", "Holm p")))
    L.append("   " + krx.pad(t("규칙", "rule"), w) + "".join("  " + " " * max(0, k - krx.text_width(x)) + x for k, x in heads))
    for r in top:
        L.append("   %s  %13s  %+8.2f  %13d  %8.3f" % (krx.pad(r["rule"], w), num(r["avg_R_net"], unit), r["sharpe_year"], r["trades"], r["p_holm"]))
    rs = glance_rows(res, en)
    mw = max(krx.text_width(METHOD[r["key"]][en]) for r in rs)
    L += ["", t("한눈에 보기 (왼쪽은 방법 이름. ", "At a glance (method on the left; ") + verdict_basis(res, en) + ")"]
    L += glance.table_lines(rs, lambda r: "   " + krx.pad(METHOD[r["key"]][en], mw) + "  ")
    L += ["", t("판정: ", "Verdict: ") + verdict(res, en), ""]
    L.append(t("비용을 뺀 수익률인지는 파일로 알 수 없습니다. 빼지 않았다면 이 답은 실제보다 좋게 나온 것입니다.",
               "The file cannot show whether costs are taken out. If they are not, these answers are too good."))
    if not res["tried"]:
        L.append(t("시험했다가 버린 규칙이 파일에 없으면 이 답은 실제보다 좋게 나온 것입니다. 버린 것도 넣거나 --tried 로 모두 센 수를 적으세요.",
                   "If rules you tried and dropped are not in the file, these answers are too good. Add them, or give the full count with --tried."))
    if res["tries"] > res["tested"]:
        L.append(t("시험한 수 %d개는 샤프 깎기, 알아볼 수 있는 크기, 판정에만 들어갑니다. 나머지 줄은 검정한 %d개만 셉니다.",
                   "The %d tries enter the haircut, the detectable size and the verdict only; the other lines count the %d tested.") % (res["tries"], res["tested"]))
    L.append(t("과거 성적은 미래를 약속하지 않습니다. 교육과 도구일 뿐 투자 권유가 아닙니다 (not financial advice).",
               "Past results promise nothing. Education and tooling only, not financial advice."))
    return L


def cannot_write(path, e):
    return CheckError("--write %s 에 쓸 수 없습니다: %s" % (path, e), "cannot write to --write %s: %s" % (path, e))


def ready_to_write(path, source):
    """한참 계산한 뒤에 못 쓰는 일이 없게 먼저 본다. 넣은 CSV 를 덮어쓰지 않는다."""
    try:
        if os.path.isdir(path):
            raise OSError("folder")
        if os.path.exists(path) and os.path.exists(source) and os.path.samefile(path, source):
            raise CheckError("--write 가 넣은 CSV 와 같은 파일입니다. 다른 이름을 적어 주세요", "--write is the input file itself: use another name")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    except OSError as e:
        raise cannot_write(path, e)


def main(argv=None):
    krx.utf8_stdio()
    ap = argparse.ArgumentParser(description="본인 백테스트 CSV 를 실험실의 검정에 넣는다 (키와 네트워크를 쓰지 않음).")
    ap.add_argument("file", help="첫 칸 날짜, 나머지 칸은 규칙마다 비용 뺀 하루 수익률")
    ap.add_argument("--unit", help="값의 단위: ratio (기본, 0.01 = 1%%), pct (1 = 1%%), 그 밖에는 단위 이름 (예: 원, R)")
    ap.add_argument("--equity", action="store_true", help="하루 수익률이 아니라 누적 자산 곡선")
    ap.add_argument("--bench", metavar="칸이름", help="이 칸을 모든 규칙에서 뺀다 (예: 지수)")
    ap.add_argument("--tried", type=int, metavar="N", help="파일에 든 것까지 모두 시험한 규칙 수")
    ap.add_argument("--per-year", type=float, metavar="N", help="1년치 줄 수 (기본: 날짜 간격으로 어림)")
    ap.add_argument("--as-is", action="store_true", help="누적 수익처럼 보여도 하루 수익률로 읽는다")
    ap.add_argument("--en", action="store_true", help="결과와 오류를 영어로 (results and errors in English)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", metavar="PATH", help="결과를 JSON 파일로도 남긴다")
    a = ap.parse_args(argv)
    t = pick(a.en)
    try:
        if a.per_year is not None and not 1 <= a.per_year <= 366:
            raise CheckError("--per-year 는 1 과 366 사이입니다", "--per-year must be between 1 and 366")
        if a.equity and a.unit:
            raise CheckError("--equity 는 하루 수익률을 직접 내므로 --unit 과 함께 쓰지 않습니다", "--equity computes the returns itself: drop --unit")
        if a.write:
            ready_to_write(a.write, a.file)
        doc = load(a.file, a.unit, a.equity, a.bench, a.as_is)
        S, T = len(doc["names"]), len(doc["dates"])
        workers = min(3, lab.spare_cores()) if S * T > 2000 else 1
        guess = seconds_guess(S, T, workers)
        if guess > 5 and not a.json:
            size = (t("%d초", "%d seconds") % guess if guess < 90 else t("%d분", "%d minutes") % math.ceil(guess / 60))
            print(t("규칙 %d개, 날짜 %d개를 검정합니다. %s쯤 걸립니다...", "Testing %d rules on %d dates, about %s...") % (S, T, size), file=sys.stderr)
        res = check(doc, a.per_year, a.tried, workers)
        res["verdict"] = verdict(res, a.en)
        if a.write:
            try:
                krx.write_json(a.write, res)
            except OSError as e:
                raise cannot_write(a.write, e)
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print("\n".join(report(res, os.path.basename(a.file), a.en)))
        return 0
    except CheckError as e:
        print("csvcheck.py: %s" % (e.en if a.en else e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
