#!/usr/bin/env python3
"""전략 검증 실험실 (trader-kr-lab): 여러 단타 규칙을 앞 기간에서 고르고 뒤 기간에서 확인한다.
표준 라이브러리만 쓴다. 주문을 내지 않는다.

    python lab.py run --symbols 005930,000660,035420              # 250 거래일, 학습 120일 -> 시험 20일
    python lab.py run --top 10 --sessions 250 --write             # KRX 거래대금 상위 10 보통주
    python lab.py run --symbols 005930 --train 60 --test 20 --slip-ticks 2 --json
    python lab.py run --symbols 005930,000660 --planted --write   # 우위를 심어 잡아내는지도 시험 (250 거래일이면 30초~2분 더 걸림)
    python lab.py forward lock --rule "ORB30 저가손절 2R 거래량1.5x" --symbols 005930,000660 --name orb30
    python lab.py forward update --name orb30                    # 잠근 날 뒤 거래일에만 적용 (매주)

규칙 (기본 48가지, 시가 범위 돌파의 변형):
  시가 범위      15분, 30분
  손절           범위 중간값, 범위 저가 (호가 단위로 내림)
  목표           1R, 1.5R, 2R (호가 단위로 반올림)
  거래량 조건    없음, 신호 봉 거래량이 범위 봉 평균의 1.5배 이상
  비용 필터      없음, 손절 때 비용(수수료+매도세)이 주당 위험의 30% 를 넘으면 건너뜀
진입은 09:15 ~ 14:50 에 끝난 첫 돌파 봉 종가를 매수 호가로 올린 가격, 청산은 손절 먼저 그다음 목표,
둘 다 아니면 15:15 봉 종가. 손절과 시간 청산은 --slip-ticks 칸(기본 1) 아래에서, 봉 시가가 이미
손절가 아래면 그 시가에서 체결된다고 친다 (갭). 목표는 지정가라 목표가에 체결된다고 친다.
비용은 설정의 수수료와 매도 거래세. R = (청산가 - 진입가) / (진입가 - 손절가).

검증:
  1. 전 기간 (고르기 전, 참고): 규칙마다 거래 수, 비용 전·후 평균 R, 승률, 평균 R 이 0보다 큰지의
     한쪽 검정 p 값과 홀름 보정 p 값. 많이 시험할수록 우연히 좋아 보이는 규칙이 섞이는 것을 보정한다.
  2. 워크포워드: 앞 --train 거래일에서 비용 뺀 평균 R 이 가장 큰 규칙(거래 --min-trades 건 이상)을
     고르고, 바로 뒤 --test 거래일에 그 규칙만 적용한다. --test 만큼 밀며 되풀이한다. 시험 기간
     거래만 모은 평균 R 과 95% 부트스트랩 구간이 이 실험실의 답이다.
  3. 비용: 비용 전·후 평균 R, 비용이 비용 전 이익에서 가져간 몫, 비용 필터를 켠 규칙과 끈 규칙 비교.
  4. 과최적화 확률 (PBO): Bailey, Borwein, López de Prado, Zhu, "The Probability of Backtest Overfitting",
     Journal of Computational Finance 20(4), 2017 의 CSCV. 거래일을 같은 크기 S 조각(짝수, 최대 16, 조각당
     4일 이상)으로 나눈다. 크기를 맞추려고 가장 오래된 거래일 몇 개는 뺀다. 조각 절반을 고르는 모든 조합마다
     워크포워드와 같은 기준(그 반쪽 거래가 --min-trades 건 이상인 규칙 중 거래당 비용 뺀 평균 R 이 가장 큰 것)
     으로 규칙을 고르고, 나머지 반쪽에서 거래가 있는 규칙 N 개 중 순위 w = 순위 / (N + 1) 를 본다 (같은 값은
     평균 순위). PBO 는 logit(w) <= 0, 곧 고른 규칙이 나머지 반쪽에서 중간 이하였던 조합의 비율이다. 손실
     비율은 고른 규칙의 나머지 반쪽 평균 R 이 0 보다 작았던 조합의 비율이다. 고를 규칙이 없거나 고른 규칙이
     나머지 반쪽에서 거래가 없는 조합은 세지 않고 그 수를 적는다. 워크포워드와 따로 보는 참고 지표이고 판정
     문장은 바꾸지 않는다.
  5. 여러 번 고른 것을 감안한 샤프 (DSR): Bailey, López de Prado, "The Deflated Sharpe Ratio", Journal of
     Portfolio Management 40(5), 2014 의 식 (1), (2), (9). 규칙마다 거래일별 비용 뺀 R 을 더한 줄 (거래 없는 날
     0) 의 샤프 (평균 / 표본 표준편차, 거래일당) 를 낸다. 샤프가 가장 높은 규칙을 고르고, 규칙 M 개 (샤프를 낼 수
     있는 것) 의 샤프 분산 V 로 실력이 없어도 기대되는 최고 샤프 SR0 = sqrt(V) ((1-g) Z^-1(1-1/M) + g Z^-1(1-1/(Me)))
     (g 는 오일러-마스케로니 상수) 를 낸다. DSR = Z((SR - SR0) sqrt(T-1) / sqrt(1 - 왜도 SR + (첨도-1)/4 SR^2)) 는
     그 규칙의 참 샤프가 0 보다 클 확률이다 (T 거래일, 왜도·첨도는 고른 규칙의 거래일별 줄의 치우침과 꼬리, 정규분포면 0·3).
     SR0 는 규칙이 서로 독립이라고 친 값이다. 규칙끼리 닮으면 (평균 상관이 양수면) 독립 시도는 M 보다 적어,
     거래일별 줄의 평균 상관 r 로 N = r + (1-r) M (식 9, 1 ~ M 으로 자름) 도 낸다. M 을 쓰면 기대 최댓값을 크게
     잡으므로 (부록 A.3) M 을 쓴 DSR 이 같거나 더 보수적이다. 거래일이 M(M-1)/2 보다 적으면 상관 행렬이 수치적으로
     불안정해 평균 상관 추정이 무의미할 수 있다고 적는다 (부록 A.3).
     고른 규칙의 최소 기록 길이 (MinTRL): Bailey, López de Prado, "The Sharpe Ratio Efficient Frontier", Journal of
     Risk 15(2), 2012 의 식 (13). MinTRL = 1 + (1 - 왜도 SR + (첨도-1)/4 SR^2) (Z^-1(0.95) / (SR - SR*))^2 거래일.
     SR* = 0 이면 참 샤프가 0 보다 크다고 95% 로 말하는 데 드는 거래일, SR* = SR0 이면 DSR 이 95% 가 되는 거래일
     (DSR 은 문턱을 SR0 로 올린 PSR 이다. SR0 는 지금 값으로 둔다). SR <= SR* 이면 거래일을 늘려도 닿지 않는다.
     기록이나 MinTRL 이 30일 이하이면, 식에 넣는 적률은 관측 30개를 넘는 기록에서 내야 한다는 논문 4절의 주의를 적는다.
     워크포워드는 거래당 평균 R 로 고르고 여기서는 샤프로 고르므로 고른 규칙이 다를 수 있다. 참고 지표이고
     판정 문장은 바꾸지 않는다.
  6. 여러 규칙 동시 검정 (Romano-Wolf): Romano, Wolf, "Stepwise Multiple Testing as Formalized Data Snooping",
     Econometrica 73(4), 2005 의 표준화 단계 검정 (Algorithm 4.1, 4.2). 규칙마다 거래일별 비용 뺀 R 합 (거래 없는 날 0)
     의 평균이 0 보다 큰지를 t = 평균 / 표준오차 로 본다. 표준오차는 7번과 같은 커널 분산 (자기상관 포함) 으로 낸다.
     거래일을 덩어리째 1,000번 다시 뽑아 (부록 B.4 의 정상 부트스트랩, 덩어리 평균 길이 1/q = 4일, 시드 고정) 규칙마다
     (다시 뽑은 평균 - 원래 평균) / 다시 뽑은 자료로 다시 낸 표준오차를 낸다 (4.1절, 각주 22). t 가 큰 규칙부터 아직
     남은 규칙들 중 최댓값의 95% 분위수를 문턱으로 단계마다 거른다 (코드는 같은 일을 조정 p 로 한다: 조정 p 가 5% 이하면 통과). 실력 없는 규칙이
     하나라도 통과할 확률이 5% 를 넘지 않게 묶는 방법이다. 논문의 이 성질 (정리 4.1) 은 거래일이 많을 때의 것이고
     덩어리도 거래일과 함께 길어져야 한다 (1257쪽). 덩어리 길이를 고정하므로 근사다. 그림의 첫 단계 문턱은 t 가 가장 큰 규칙의 통과 기준과 같게 잡는다. 같은 날
     규칙끼리 닮은 정도가 최댓값에 그대로 들어가 홀름 보정보다 덜 보수적일 수 있다. 조정 p 는 Romano, Wolf, Statistics &
     Probability Letters 113, 2016 의 Algorithm 4.1. 거래가 난 거래일이 10일보다 적은 규칙은 뺀다. 참고 지표이고
     판정 문장은 바꾸지 않는다.
  7. 매매 안 함보다 나은 규칙이 있나 (SPA): Hansen, "A Test for Superior Predictive Ability", JBES 23(4), 2005.
     6번과 같은 규칙, 같은 t, 같은 덩어리 다시 뽑기로 SPA_c 의 p 를 낸다 (spa 참고). 참고 지표.
  8. 가장 좋은 것과 구별되지 않는 묶음 (MCS): Hansen, Lunde, Nason, "The Model Confidence Set", Econometrica 79(2),
     2011. 6번의 규칙과 매매 안 함을 후보로 90% 묶음을 낸다 (mcs 참고). 참고 지표.
     6~8번 끝에는 덩어리 평균 길이를 2일과 8일로 바꿔 (표준오차도 그 길이로) 다시 낸 요약을 한 줄씩 붙인다
     (block_check 참고). 길이를 자료로 고르지는 않고 나란히 보여 주기만 한다. 참고 지표.
  9. 여러 번 시험한 만큼 깎은 샤프 (Haircut): Harvey, Liu, "Backtesting", Journal of Portfolio Management 42(1),
     2015. 5번의 샤프를 본페로니, 홀름, BHY 로 깎는다 (한쪽 검정, haircut 참고). 참고 지표.
  10. 심은 우위 잡아내기 (--planted 를 줄 때만): 통과한 규칙이 없을 때, 이 거래일 수로 어느 크기의 우위까지 알아볼 수
     있는지 가늠한다. 규칙마다 거래당 평균을 0 으로 맞춘 뒤 거래일을 하루씩 다시 뽑아 T 일짜리 자료를 만들고, 시가 범위·손절·목표가
     같은 규칙 한 묶음에만 거래당 +e R 을 더해 6번 검정과 2번 워크포워드를 다시 돌린다. 이것을 여러 번 되풀이해 동시
     검정이 심은 규칙을 통과시킨 비율과 워크포워드 성적이 0 보다 크다고 나온 비율, 아무것도 심지 않았을 때 (e = 0) 잘못
     통과한 비율을 센다 (planted_edge 참고). 참고 지표.
  11. 미래 검증 (forward): 규칙 하나와 종목·비용을 잠그고, 잠근 날 뒤의 거래일에만 같은 체결 계산을
     적용한다. 판정은 처음 --judge-trades 건(기본 200)으로 한 번만: 그 비용 뺀 평균 R 의 95% 구간
     아래쪽이 0보다 크면 넘음. 잠근 파일이나 체결 계산(run_rule)이 바뀌면 update 를 멈춘다.

자료: 토스증권 1분봉 (2022-11-23 이후, trader-kr/cache 캐시)을 5분봉으로 묶은 온전한 거래일.
처음 받을 때는 종목당 몇 분 걸린다. 과거 성적은 미래를 약속하지 않는다.
"""

import argparse
import concurrent.futures
import datetime
import functools
import hashlib
import inspect
import itertools
import json
import math
import operator
import os
import pickle
import random
import re
import statistics
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
from krcommon import bars as kbars, data, glance, krx, krxdata, toss  # noqa: E402

STEP = 300
SESSION_BARS = 76
ENTRY_FIRST_END = 15          # 09:15 (분, 개장 기준) 이후에 끝난 봉
ENTRY_LAST_SLOT = 69          # 14:50 에 끝나는 봉
FLAT_SLOT = 74                # 15:15 에 끝나는 봉
NOTE = "과거 성적은 미래를 약속하지 않습니다. 이 실험실의 답은 고른 뒤의 시험 기간 성적입니다."


class LabError(Exception):
    pass


def p(x):
    return krx.price_str(x)


# ---------------------------------------------------------------- 규칙

def default_grid(stop_pct=None):
    """기본 48개. stop_pct 를 주면 진입가 아래 X% 손절 규칙 32개 (목표 1R, 1.5R, 2R, 목표 없음) 를 더한다."""
    out = []
    for orm in (15, 30):
        for stop in ("or_mid", "or_low"):
            for r in (1.0, 1.5, 2.0):
                for vx in (None, 1.5):
                    for cf in (False, True):
                        out.append({"or_minutes": orm, "stop": stop, "target_r": r, "vol_x": vx, "cost_filter": cf})
    if stop_pct:
        for orm in (15, 30):
            for r in (1.0, 1.5, 2.0, None):
                for vx in (None, 1.5):
                    for cf in (False, True):
                        out.append({"or_minutes": orm, "stop": "pct", "pct": float(stop_pct), "target_r": r, "vol_x": vx,
                                    "cost_filter": cf})
    return out


def name(v):
    stop = "%g%%손절" % v["pct"] if v["stop"] == "pct" else {"or_mid": "중간손절", "or_low": "저가손절"}[v["stop"]]
    target = "%gR" % v["target_r"] if v["target_r"] else "목표없음"
    return "ORB%d %s %s%s%s" % (v["or_minutes"], stop, target, " 거래량%gx" % v["vol_x"] if v["vol_x"] else "",
                                " 비용필터" if v["cost_filter"] else "")


def run_rule(Dd, v, cost):
    """하루(5분봉 76개)에 규칙 하나. 거래가 없으면 None."""
    n = v["or_minutes"] // 5
    rng = Dd[:n]
    oh, ol = max(b["h"] for b in rng), min(b["l"] for b in rng)
    avg_v = sum(b["v"] for b in rng) / float(n)
    first = max(n, ENTRY_FIRST_END // 5 - 1)
    k = None
    for i in range(first, ENTRY_LAST_SLOT + 1):
        b = Dd[i]
        if b["c"] > oh and (not v["vol_x"] or (avg_v and b["v"] >= v["vol_x"] * avg_v)):
            k = i
            break
    if k is None:
        return None
    e = krx.ceil_tick(Dd[k]["c"])
    if v["stop"] == "pct":
        s = krx.floor_tick(e * (1 - v["pct"] / 100.0))
    else:
        s = krx.floor_tick((oh + ol) / 2.0 if v["stop"] == "or_mid" else ol)
    risk = e - s
    if risk < max(2 * krx.tick_size(s), e * 0.0005):
        return None
    cr, tr, slip = cost["commission_rate"], cost["sell_tax_rate"], cost["slip_ticks"]
    cost_stop = e * cr + s * (cr + tr)
    if v["cost_filter"] and cost_stop > cost["max_cost_to_risk"] * risk:
        return None
    t = krx.round_tick(e + v["target_r"] * risk) if v["target_r"] else None      # 목표 없음: 손절 아니면 청산 시각
    exitp, outcome = None, None
    for b in Dd[k + 1:FLAT_SLOT + 1]:
        if b["o"] <= s:
            exitp, outcome = krx.floor_tick(b["o"]) - slip * krx.tick_size(b["o"]), "gap"
            break
        if b["l"] <= s:
            exitp, outcome = s - slip * krx.tick_size(s), "stop"
            break
        if t is not None and b["h"] >= t:
            exitp, outcome = t, "target"
            break
    if exitp is None:
        c = Dd[FLAT_SLOT]["c"]
        exitp, outcome = krx.floor_tick(c) - slip * krx.tick_size(c), "flat"
    gross = exitp - e
    net = gross - (e * cr + exitp * (cr + tr))
    return {"entry": e, "stop": s, "target": t, "exit": exitp, "outcome": outcome, "R": gross / risk,
            "R_net": net / risk, "slot": k}


# ---------------------------------------------------------------- 자료

def full_sessions(chart):
    """{날짜: 5분봉 76개} (온전한 거래일만)."""
    out = {}
    for day, bs in kbars.split_days(chart["bars"]).items():
        slots = [b for b in kbars.session_slots(bs, krx.Session(day), STEP) if b["complete"]]
        if len(slots) == SESSION_BARS and slots[0]["v"] > 0 and all(b["slot"] == i for i, b in enumerate(slots)):
            out[day.isoformat()] = slots
    return out


def load(symbols, end, sessions, offline=None, progress=None):
    start = datetime.datetime.combine(end - datetime.timedelta(days=int(sessions * 1.55) + 12), datetime.time(0, 0))
    stop = datetime.datetime.combine(end, datetime.time(15, 31))
    out = {}
    for i, sym in enumerate(symbols, 1):
        if progress and not offline:
            progress("  %d / %d: %s 1분봉 (캐시에 있는 구간은 건너뜀)..." % (i, len(symbols), sym))
        try:
            ch = data.load_chart(sym, start, stop, offline=offline, progress=progress)
        except data.DataError as e:
            if progress:
                progress("  %s 건너뜀: %s" % (sym, e))
            continue
        days = full_sessions(ch)
        keep = sorted(days)[-sessions:]
        out[sym] = {d: days[d] for d in keep}
    return out


# ---------------------------------------------------------------- 통계

def mean(xs):
    return statistics.mean(xs) if xs else None


def one_sided_p(xs):
    """평균 > 0 의 한쪽 검정 p (정규 근사). 거래가 3건 미만이면 1."""
    if len(xs) < 3:
        return 1.0
    sd = statistics.stdev(xs)
    if sd == 0:
        return 0.0 if statistics.mean(xs) > 0 else 1.0
    z = statistics.mean(xs) / (sd / math.sqrt(len(xs)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(ps):
    """홀름 보정 p 값 (입력 순서 그대로)."""
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj, run = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


def bootstrap(xs, seed=19, n=2000):
    if len(xs) < 2:
        return None
    rng = random.Random(seed)
    m = len(xs)
    means = sorted(sum(xs[rng.randrange(m)] for _ in range(m)) / float(m) for _ in range(n))
    return round(means[int(0.025 * n)], 3), round(means[min(n - 1, int(0.975 * n))], 3)


PBO_MAX_BLOCKS = 16
PBO_MIN_BLOCK_SESSIONS = 4


def pbo_cscv(trades, dates, min_trades=1, max_blocks=PBO_MAX_BLOCKS):
    """과최적화 확률 (PBO, CSCV). trades: 규칙마다 거래 목록 (date, R_net), dates: 오래된 것부터 거래일.
    고르는 기준은 워크포워드와 같다: 반쪽 거래가 min_trades 건 이상인 규칙 중 거래당 비용 뺀 평균 R 이 가장 큰 것.
    "on" 이 False 인 줄 (csvcheck.py 의 쉰 날) 은 평균에는 들어가고 건수로는 세지 않는다.
    거래일이 너무 적어 조각을 4개 이상 못 만들거나 규칙이 2개 미만이면 None."""
    T, N = len(dates), len(trades)
    S = min(max_blocks, (T // PBO_MIN_BLOCK_SESSIONS) // 2 * 2)
    if S < 4 or N < 2:
        return None
    rows = T // S
    used = dates[T - rows * S:]                 # 조각 크기를 같게: 가장 오래된 T mod S 거래일은 뺀다
    where = {d: i // rows for i, d in enumerate(used)}
    total = [[0.0] * N for _ in range(S)]
    count = [[0] * N for _ in range(S)]
    live = [[0] * N for _ in range(S)]
    for n, rs in enumerate(trades):
        for x in rs:
            b = where.get(x["date"])
            if b is not None:
                total[b][n] += x["R_net"]
                count[b][n] += 1
                live[b][n] += x.get("on", True)
    half = S // 2
    big = max(abs(v) for row in total for v in row)
    places = 12 - int(math.floor(math.log10(big))) if big else 0

    def avg(blocks, n):
        """평균과 건수. 합의 끝자리 오차를 떼어, 같은 평균은 동점으로 0 은 0 으로 센다. 떼지 않으면 파이썬 버전마다 답이 다르다
        (3.12 부터 sum() 이 소수를 더 정확히 더한다)."""
        k = sum(count[b][n] for b in blocks)
        return (round(math.fsum(total[b][n] for b in blocks), places) / k if k else None), sum(live[b][n] for b in blocks)

    combos = lossy = overfit = no_pick = no_trades = 0
    hist = [0] * 10
    logits = []
    for c in itertools.combinations(range(S), half):
        rest = [b for b in range(S) if b not in c]
        best, best_m = None, None
        for n in range(N):
            m, k = avg(c, n)
            if k >= min_trades and (best_m is None or m > best_m):   # 같으면 앞 규칙 (워크포워드와 같다)
                best, best_m = n, m
        if best is None:
            no_pick += 1
            continue
        out = [avg(rest, n)[0] for n in range(N)]
        x = out[best]
        if x is None:
            no_trades += 1
            continue
        ranked = [v for v in out if v is not None]
        rank = 1 + sum(1 for v in ranked if v < x) + 0.5 * (sum(1 for v in ranked if v == x) - 1)
        w = rank / (len(ranked) + 1.0)
        lam = math.log(w / (1.0 - w))
        logits.append(lam)
        combos += 1
        overfit += lam <= 0
        lossy += x < 0
        k = min(9, int(w * 10))
        hist[min(k, 4) if lam <= 0 else k] += 1   # 중간(0.5) 이하는 아래 칸에
    out = {"method": "CSCV", "blocks": S, "block_sessions": rows, "sessions_used": rows * S,
           "dropped_oldest": T - rows * S, "first_used": used[0], "rules": N, "min_trades": min_trades,
           "combinations": combos + no_pick + no_trades, "counted": combos, "skipped_no_pick": no_pick,
           "skipped_no_test_trades": no_trades, "metric": "거래당 비용 뺀 평균 R (워크포워드와 같은 기준)"}
    if not combos:
        return dict(out, pbo=None, loss_share=None, median_logit=None, rank_hist=hist)
    return dict(out, pbo=round(overfit / float(combos), 4), loss_share=round(lossy / float(combos), 4),
                median_logit=round(statistics.median(logits), 3), rank_hist=hist)


def pbo_lines(pb):
    if not pb:
        return ["4. 과최적화 확률 (PBO): 거래일이 %d일보다 적어 계산하지 않았습니다." % (4 * PBO_MIN_BLOCK_SESSIONS)]
    head = ("4. 과최적화 확률 (PBO, CSCV): 거래일 %d일을 %d일씩 %d조각으로 나눠%s 반쪽 %d조각을 고르는 %s가지마다, "
            "워크포워드와 같은 기준으로 고른 규칙이 나머지 반쪽에서 몇 등인지 봤습니다." % (
                pb["sessions_used"], pb["block_sessions"], pb["blocks"],
                (" (가장 오래된 %d일은 뺌)" % pb["dropped_oldest"]) if pb["dropped_oldest"] else "",
                pb["blocks"] // 2, format(pb["combinations"], ",")))
    skipped = pb["skipped_no_pick"] + pb["skipped_no_test_trades"]
    if pb["pbo"] is None:
        return [head, "   고를 규칙이 없거나 고른 규칙이 나머지 반쪽에서 거래가 없어 셀 수 있는 조합이 없었습니다."]
    L = [head, "   고른 규칙이 나머지 반쪽에서 중간 이하였던 비율 (PBO) %s, 나머지 반쪽 평균 R 이 0 보다 작았던 비율 %s%s." % (
        krx.pct_str(pb["pbo"], 0), krx.pct_str(pb["loss_share"], 0),
        (" (조합 %s가지 중 %s가지는 고를 규칙이 없거나 확인 반쪽 거래가 없어 뺌)" % (
            format(pb["combinations"], ","), format(skipped, ","))) if skipped else "")]
    if pb["pbo"] >= 0.5:
        L.append("   앞에서 잘된 규칙을 고르는 일이 중간보다 나은 규칙을 골라 주지 못했습니다. 고르기가 운에 가깝습니다.")
    elif pb["pbo"] > 0.05:
        L.append("   고른 규칙이 대체로 중간 위였지만, 논문이 흔한 기준으로 든 5% 보다 높아 과최적화를 배제할 수 없습니다.")
    else:
        L.append("   고른 규칙이 거의 늘 나머지 반쪽에서도 중간 위였습니다.")
    if pb["loss_share"] >= 0.5:
        # PBO 는 다른 규칙과 견준 순위다: 모두 잃는 규칙들 사이에서 덜 잃는 것을 꾸준히 골라도 낮게 나온다
        L.append("   PBO 는 다른 규칙과 견준 순위입니다. 고른 규칙이 나머지 반쪽에서 잃은 조합이 절반 이상이면, 덜 잃는 "
                 "규칙을 고른 것이지 남는 규칙을 고른 것이 아닙니다.")
    return L


EULER_GAMMA = 0.5772156649015329          # 오일러-마스케로니 상수
DSR_LEVEL = 0.95                          # 논문 예시가 쓴 기준
DSR_MIN_SESSIONS = 10
YEAR_SESSIONS = 250


def session_series(rows, dates):
    """규칙 하나의 거래일별 비용 뺀 R 합 (거래 없는 날 0), dates 순서."""
    by = dict.fromkeys(dates, 0.0)
    for x in rows:
        if x["date"] in by:
            by[x["date"]] += x["R_net"]
    return [by[d] for d in dates]


def sharpe(xs):
    """평균 / 표본 표준편차. 2개 미만이거나 흔들림이 없으면 None."""
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    return statistics.mean(xs) / sd if sd > 0 else None


def skew_kurt(xs):
    """왜도와 첨도 (적률, 정규분포면 0 과 3)."""
    n = float(len(xs))
    m = sum(xs) / n
    m2 = sum((x - m) ** 2 for x in xs) / n
    m3 = sum((x - m) ** 3 for x in xs) / n
    m4 = sum((x - m) ** 4 for x in xs) / n
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def expected_max_sharpe(var, n):
    """실력이 없어도 독립 시도 n 개 중 가장 높은 샤프의 기대값 (식 1, 평균 0). n < 2 면 고른 몫이 없어 0."""
    if n < 2 or var <= 0:
        return 0.0
    z = statistics.NormalDist().inv_cdf
    return math.sqrt(var) * ((1 - EULER_GAMMA) * z(1 - 1.0 / n) + EULER_GAMMA * z(1 - 1.0 / (n * math.e)))


def prob_sharpe(sr, ref, T, skew, kurt):
    """참 샤프가 ref 보다 클 확률 (PSR). 분모가 0 이하이면 None."""
    d = 1 - skew * sr + (kurt - 1) / 4.0 * sr * sr
    if T < 2 or d <= 0:
        return None
    return statistics.NormalDist().cdf((sr - ref) * math.sqrt(T - 1) / math.sqrt(d))


def min_track_record(sr, ref, skew, kurt, level=DSR_LEVEL):
    """참 샤프가 ref 보다 크다고 level 확률로 말하는 데 드는 관측 수 (MinTRL, Bailey·López de Prado 2012 식 13).
    샤프와 같은 단위 (여기서는 거래일). sr 이 ref 이하이면 None: 관측을 늘려도 닿지 않는다. 분산 항
    1 - 왜도 SR + (첨도-1)/4 SR^2 가 0 이하인 퇴화한 경우도 None (표본 적률로는 생기지 않는다)."""
    d = 1 - skew * sr + (kurt - 1) / 4.0 * sr * sr
    if sr <= ref or d <= 0:
        return None
    return 1 + d * (statistics.NormalDist().inv_cdf(level) / (sr - ref)) ** 2


def avg_corr(series):
    """같은 가중 평균 상관 (식 8): 서로 다른 두 줄의 상관을 모두 평균."""
    cols = []
    for xs in series:
        m = sum(xs) / float(len(xs))
        d = [x - m for x in xs]
        s = math.sqrt(sum(v * v for v in d))
        cols.append([v / s for v in d])
    tot, k = 0.0, 0
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            tot += sum(a * b for a, b in zip(cols[i], cols[j]))
            k += 1
    return tot / k if k else None


def deflated_sharpe(trades, dates, names):
    """여러 번 고른 것을 감안한 샤프 (DSR). trades: 규칙마다 거래 목록 (date, R_net), dates: 거래일, names: 규칙 이름.
    샤프를 낼 수 있는 규칙이 2개 미만이거나 거래일이 DSR_MIN_SESSIONS 보다 적으면 None."""
    T = len(dates)
    if T < DSR_MIN_SESSIONS:
        return None
    series = [session_series(rs, dates) for rs in trades]
    srs = [(i, sharpe(xs)) for i, xs in enumerate(series)]
    srs = [(i, s) for i, s in srs if s is not None]
    M = len(srs)
    if M < 2:
        return None
    var = statistics.variance([s for _, s in srs])
    best, best_sr = srs[0]
    for i, s in srs[1:]:
        if s > best_sr:                     # 같으면 앞 규칙
            best, best_sr = i, s
    skew, kurt = skew_kurt(series[best])
    sr0 = expected_max_sharpe(var, M)
    rho = avg_corr([series[i] for i, _ in srs])
    n_hat = min(float(M), max(1.0, rho + (1 - rho) * M))
    sr0_hat = expected_max_sharpe(var, n_hat)
    dsr, dsr_hat = prob_sharpe(best_sr, sr0, T, skew, kurt), prob_sharpe(best_sr, sr0_hat, T, skew, kurt)
    # 최소 기록 길이: 0 기준 (PSR 95%) 과 SR0 기준 (DSR 95%, SR0 를 지금 값으로 둔 어림)
    mt0, mt_sr0 = min_track_record(best_sr, 0.0, skew, kurt), min_track_record(best_sr, sr0, skew, kurt)
    return {"method": "Deflated Sharpe Ratio (Bailey, López de Prado 2014)", "sessions": T, "rules": len(trades),
            "rules_with_sharpe": M, "best_rule": names[best], "best_trades": len(trades[best]),
            "best_sharpe": round(best_sr, 4), "best_sharpe_year": round(best_sr * math.sqrt(YEAR_SESSIONS), 3),
            "skew": round(skew, 3), "kurt": round(kurt, 3), "sharpe_var": round(var, 6), "sr0": round(sr0, 4),
            "dsr": round(dsr, 4) if dsr is not None else None, "level": DSR_LEVEL,
            "avg_corr": round(rho, 3), "implied_trials": round(n_hat, 1), "sr0_implied": round(sr0_hat, 4),
            "dsr_implied": round(dsr_hat, 4) if dsr_hat is not None else None,
            "corr_unstable": T < M * (M - 1) / 2.0,
            "mintrl_zero": math.ceil(mt0) if mt0 is not None else None,
            "mintrl_sr0": math.ceil(mt_sr0) if mt_sr0 is not None else None,
            "sharpes": [{"rule": names[i], "sharpe": round(s, 4), "trades": len(trades[i])} for i, s in srs]}


def dsr_lines(ds):
    if not ds:
        return ["5. 여러 번 고른 것을 감안한 샤프 (DSR): 거래일이 %d일보다 적거나 샤프를 낼 수 있는 규칙이 2개 미만이라 "
                "계산하지 않았습니다." % DSR_MIN_SESSIONS]
    M = ds["rules_with_sharpe"]
    head = ("5. 여러 번 고른 것을 감안한 샤프 (DSR, Bailey·López de Prado 2014): 규칙마다 거래일별 비용 뺀 R 을 더해 "
            "거래일 %d일의 샤프 (평균 / 표준편차, 거래일당) 를 냈습니다%s." % (
                ds["sessions"], (" (거래가 없어 샤프를 못 낸 규칙 %d개는 뺌)" % (ds["rules"] - M)) if ds["rules"] > M else ""))
    L = [head, "   샤프가 가장 높은 규칙은 %s 입니다: 거래일당 %+.3f (1년 %d거래일로 치면 %+.2f), 거래 %d건." % (
        ds["best_rule"], ds["best_sharpe"], YEAR_SESSIONS, ds["best_sharpe_year"], ds["best_trades"])]
    if ds["dsr"] is None:
        L.append("   이 규칙의 거래일별 성적이 너무 치우쳐 (왜도 %.2f, 첨도 %.2f) 확률을 계산하지 못했습니다." % (ds["skew"], ds["kurt"]))
        return L
    L.append("   규칙 %d개가 서로 독립이라면 실력이 없어도 가장 높은 샤프는 %+.3f 쯤 나옵니다 (규칙들 샤프의 분산과 시도 수로 "
             "낸 기대 최댓값. 규칙끼리 닮으면 실제 기대값은 이보다 낮아 보수적인 값입니다). 이것과 거래일 수, 성적의 치우침과 "
             "꼬리 (왜도 %.2f, 첨도 %.2f) 를 감안하면 이 규칙의 참 샤프가 0 보다 클 확률 (DSR) 은 %s 입니다." % (
                 M, ds["sr0"], ds["skew"], ds["kurt"], krx.pct_str(ds["dsr"], 1)))
    if ds["best_sharpe"] <= 0:
        L.append("   가장 높은 샤프도 0 이하라, 여러 번 고른 것을 감안하기 전에 이미 남는 규칙이 없습니다.")
    elif ds["dsr"] >= ds["level"]:
        L.append("   논문 예시의 기준 95% 를 넘습니다. 그래도 고른 뒤의 성적 (워크포워드, 미래 검증) 으로 다시 확인하세요.")
    else:
        L.append("   논문 예시의 기준 95% 에 못 미칩니다. 여러 번 고른 몫, 거래일 수, 성적의 치우침과 꼬리를 함께 감안하면 "
                 "가장 좋아 보이는 규칙도 참 샤프가 0 보다 크다고 말할 수 없습니다.")
    if "mintrl_zero" in ds:
        L.append(mintrl_line(ds))
    if ds["dsr_implied"] is not None:
        tail = (" 이 수로 낸 DSR 은 %s 입니다." % krx.pct_str(ds["dsr_implied"], 1))
        if ds["corr_unstable"]:
            tail += (" 다만 거래일 (%d일) 이 규칙 쌍의 수 (%s) 보다 적습니다. 논문은 이럴 때 상관 행렬이 수치적으로 "
                     "불안정해 평균 상관을 추정하는 것이 무의미하다고 적었으니, 규칙 %d개를 그대로 쓴 위의 값을 기준으로 봅니다." % (
                         ds["sessions"], format(M * (M - 1) // 2, ","), M))
        else:
            tail += " 규칙 %d개를 그대로 쓴 위의 값이 같거나 더 보수적입니다." % M
        L.append("   규칙끼리 닮아 거래일별 성적의 평균 상관이 %.2f 입니다. 논문 식 (9) 로 독립 시도 수를 어림하면 약 %.1f개이고,"
                 "%s" % (ds["avg_corr"], ds["implied_trials"], tail))
    L.append("   워크포워드는 거래당 평균 R 로, 여기서는 샤프로 고르므로 고른 규칙이 다를 수 있습니다. 판정 문장은 바꾸지 "
             "않습니다.")
    return L


MINTRL_CLT = 30          # 논문 4절: 중심극한정리는 보통 관측 30개를 넘을 때 기댄다


def years(n):
    return "%.1f" % (n / float(YEAR_SESSIONS))


def mintrl_line(ds):
    """최소 기록 길이 한 줄 (DSR 의 고른 규칙, 0 기준과 SR0 기준)."""
    head = "   최소 기록 길이 (MinTRL, Bailey·López de Prado 2012):"
    z, s0, T = ds.get("mintrl_zero"), ds.get("mintrl_sr0"), ds["sessions"]
    if z is None:
        return head + " 샤프가 0 이하라 거래일을 늘려도 이 샤프로는 참 샤프가 0 보다 크다고 95% 로 말할 수 없습니다."
    out = head + (" 이 샤프와 치우침·꼬리가 그대로라면 참 샤프가 0 보다 크다고 95%% 로 말하는 데 거래일 %s일 (1년 %d거래일로 "
                  "약 %s년) 이 필요합니다 (지금 %d일)." % (format(z, ","), YEAR_SESSIONS, years(z), T))
    if s0 is None:
        out += " 샤프가 SR0 이하라 SR0 를 넘는다고 (DSR 95%) 말하는 데는 거래일을 늘려도 닿지 않습니다."
    else:
        out += (" SR0 를 넘는다고 (DSR 95%%) 말하는 데는 %s일 (약 %s년) 입니다. SR0 를 지금 값으로 둔 어림입니다."
                % (format(s0, ","), years(s0)))
    if T <= MINTRL_CLT or z <= MINTRL_CLT:
        out += (" 논문은 이 식이 관측 30개를 넘어야 기댈 수 있는 근사라, 식에 넣는 샤프·왜도·첨도는 그보다 긴 기록에서 "
                "내야 한다고 적었습니다.")
    return out


RW_LEVEL = 0.05          # 여러 규칙 중 하나라도 우연히 통과할 확률의 상한 (FWE)
RW_BOOT = 1000           # 다시 뽑는 횟수. 논문: 1,000 이상
RW_MIN_DAYS = 10         # 거래가 난 거래일이 이보다 적은 규칙은 검정에서 뺀다
BLOCK_Q = 0.25           # 정상 부트스트랩에서 새 덩어리를 여는 확률 (평균 길이 1/q = 4 거래일). Hansen 2005 표 6 이 쓴 값


def spa_omega2(xs, q):
    """Hansen (2005) 3절 (372쪽) 의 분산: ω² = γ0 + 2 Σ_{i=1}^{n-1} κ(n,i) γi,
    κ(n,i) = (n-i)/n (1-q)^i + i/n (1-q)^(n-i), γi = n^-1 Σ_{j=1}^{n-i} (d_j - d̄)(d_{j+i} - d̄).
    정상 부트스트랩 (Politis, Romano 1994) 의 커널로 쓴 √n·평균의 분산이다. q = 1 이면 γ0 (나눗셈 n) 만 남는다."""
    n = len(xs)
    m = sum(xs) / float(n)
    c = [x - m for x in xs]
    tot = sum(v * v for v in c) / n
    for i in range(1, n):
        k = (n - i) / float(n) * (1 - q) ** i + i / float(n) * (1 - q) ** (n - i)
        if k:
            tot += 2 * k * sum(map(float.__mul__, c[:n - i], c[i:])) / n
    return tot


@functools.lru_cache(maxsize=32)
def _lag_weights(n, r):
    """ρ^i 와 i ρ^i (i = 1 .. n-1)."""
    a = [r ** i for i in range(1, n)]
    return a, [i * x for i, x in enumerate(a, 1)]


def omega2_fast(xs, q):
    """spa_omega2 와 같은 값을 거래일 수에 비례하는 시간에 낸다. 평균을 뺀 성적 z 를 처음과 끝을 이어 훑어
    F_j = Σ_{i>=0} ρ^i z_{j-i} 와 H_j = Σ_{i>=0} (i+1) ρ^i z_{j-i} 를 만들면 (ρ = 1 - q, R = ρ^n), 커널 합
    γ0 + 2 Σ_{i=1}^{n-1} (1 - i/n) ρ^i c_i (c_i 는 순환 자기공분산 γ_i + γ_{n-i}) 는
    (1/n) Σ_j z_j (2 (1 + (1-R)/n) F_j - 2 (1-R)/n H_j - z_j) 이다. F, H 는 점화식으로 돈다."""
    n = len(xs)
    m = sum(xs) / float(n)
    z = [x - m for x in xs]
    r = 1.0 - q
    R = r ** n
    w1, w2 = _lag_weights(n, r)
    back = z[:0:-1]                         # j = 0 의 F, H: z_{n-1}, z_{n-2}, ..., z_1 을 거슬러 더한다
    f = (z[0] + sum(map(operator.mul, w1, back))) / (1 - R)
    h = f + (sum(map(operator.mul, w2, back)) + n * R * f) / (1 - R)
    c, e = 2 * (1 + (1 - R) / n), 2 * (1 - R) / n
    tot = z[0] * (c * f - e * h - z[0])
    for v in z[1:]:
        f = r * f + v
        h = r * h + f
        tot += v * (c * f - e * h - v)
    return tot / n


def redrawn_t(diff, w2, n):
    """다시 뽑은 자료의 t: (뽑은 평균 - 원래 평균) / 그 자료로 다시 낸 표준오차. 뽑힌 날의 성적이 모두 같아 커널 분산이
    0 이면 차이의 부호대로 무한대로 둔다 (문턱을 낮추지 않는 쪽)."""
    if w2 > 0:
        return diff * math.sqrt(n / w2)
    return math.copysign(float("inf"), diff) if diff else 0.0


def stationary_indices(n, q, rng):
    """Hansen (2005) 3절 (371-372쪽) 의 정상 부트스트랩: 첫 거래일은 무작위로, 그 뒤로는 확률 q 로 새 거래일을
    무작위로 고르고 아니면 바로 다음 거래일 (마지막 다음은 첫 거래일). 덩어리 길이는 평균 1/q 인 기하분포."""
    idx = [rng.randrange(n)]
    for _ in range(n - 1):
        idx.append(rng.randrange(n) if rng.random() < q else (idx[-1] + 1) % n)
    return idx


def block_columns(trades, dates, min_days, q):
    """덩어리째 다시 뽑는 검정 (6, 7번) 에 넣을 규칙: rule_columns 로 고른 규칙 가운데 커널 분산 (spa_omega2) 이 0 보다
    큰 것. (규칙 번호들, 거래일별 성적, 커널 분산, 거래일이 모자라 뺀 수, 성적이 늘 같거나 커널 분산이 0 이하라 뺀 수)."""
    keep, cols, few, flat = rule_columns(trades, dates, min_days)
    w2 = [spa_omega2(xs, q) for xs in cols]
    ok = [j for j, v in enumerate(w2) if v > 0]             # 커널 분산이 0 이하면 표준화할 수 없다
    return [keep[j] for j in ok], [cols[j] for j in ok], [w2[j] for j in ok], few, flat + len(w2) - len(ok)


def rule_columns(trades, dates, min_days):
    """동시 검정 (Romano-Wolf, SPA) 에 넣을 규칙: 거래가 난 거래일이 min_days 이상이고 거래일별 성적이 변하는 것.
    (규칙 번호들, 규칙마다 거래일별 비용 뺀 R 합, 거래일이 모자라 뺀 수, 성적이 늘 같아 뺀 수)."""
    on = set(dates)
    keep, cols, few, flat = [], [], 0, 0
    for i, rs in enumerate(trades):
        days = len({x["date"] for x in rs if x["date"] in on})
        if not days:
            continue
        if days < min_days:
            few += 1
            continue
        xs = session_series(rs, dates)
        if statistics.stdev(xs) <= 0:
            flat += 1
            continue
        keep.append(i)
        cols.append(xs)
    return keep, cols, few, flat


def romano_wolf(trades, dates, names, seed=19, boot=RW_BOOT, level=RW_LEVEL, min_days=RW_MIN_DAYS, q=BLOCK_Q):
    """여러 규칙 동시 검정: Romano, Wolf, "Stepwise Multiple Testing as Formalized Data Snooping", Econometrica
    73(4), 2005 의 표준화 단계 검정 (Algorithm 4.1, 4.2) 과 Romano, Wolf, Statistics & Probability Letters 113, 2016
    의 조정 p (Algorithm 4.1). 규칙마다 거래일별 비용 뺀 R 합 (거래 없는 날 0) 의 평균이 0 보다 큰지 본다.
    거래일은 시계열이라 논문 시나리오 3.2 와 부록 B.4 의 정상 부트스트랩 (Politis, Romano 1994) 으로 덩어리째 다시 뽑는다
    (평균 길이 1/q, 7번 SPA 와 같은 stationary_indices). 같은 날 규칙끼리 닮은 정도는 그대로 남는다.
    표준오차는 7번 SPA 와 같은 커널 분산 (Hansen 2005 372쪽) 이라 t 는 SPA 의 t 와 같다. 다시 뽑은 쪽의 표준오차는 뽑을
    때마다 그 자료에 같은 계산을 다시 해서 낸다 (논문 4.1절. 각주 22, 1252쪽 은 원자료의 값을 그대로 써도 1차 일치성은
    있지만 다시 뽑은 자료로 내는 편이 낫다고 적었다). v0.22.0 과 v0.23.0 은 원자료의 값을 그대로 썼고, 우위를 지운 62 거래일
    자료에서 9~10% 가 잘못 통과했다 (10번의 '없음' 칸). 논문이 덩어리 크기가 고정된 방법에 권한 "natural" 분산은
    여기처럼 길이가 무작위인 덩어리에는 맞지 않아 쓰지 않았다.
    커널 분산이 참 분산으로 수렴하는 것은 q → 0 일 때이고 여기서는 q 를 고정한다.
    거래가 난 거래일이 min_days 보다 적은 규칙과 커널 분산이 0 이하인 규칙은 뺀다. 남는 규칙이 없거나 거래일이
    DSR_MIN_SESSIONS 보다 적으면 None."""
    T = len(dates)
    if T < DSR_MIN_SESSIONS:
        return None
    keep, cols, w2, few, flat = block_columns(trades, dates, min_days, q)
    S = len(keep)
    if not S:
        return None
    w = [sum(xs) / float(T) for xs in cols]
    t = [w[s] * math.sqrt(T / w2[s]) for s in range(S)]      # √T / ω̂ = 1 / 표준오차
    order = sorted(range(S), key=lambda s: -t[s])            # 같으면 앞 규칙
    rng = random.Random(seed)
    over = [0] * S                 # j 번째 이하 규칙들의 최댓값이 j 번째 규칙의 t 이상이었던 횟수
    firsts = []                    # 모든 규칙의 최댓값 (1단계 문턱 d1 용)
    ninf = float("-inf")
    for _ in range(boot):
        idx = stationary_indices(T, q, rng)
        star = []
        for s in range(S):
            ys = list(map(cols[s].__getitem__, idx))
            star.append(redrawn_t(sum(ys) / float(T) - w[s], omega2_fast(ys, q), T))
        run = ninf
        for j in range(S - 1, -1, -1):
            run = max(run, star[order[j]])
            if run >= t[order[j]]:
                over[j] += 1
        firsts.append(run)
    firsts.sort()
    k = int(math.floor(level * (boot + 1) - 1 + 1e-9))       # 첫 규칙이 통과하려면 최댓값이 t 이상인 회가 k 번 이하
    d1 = firsts[max(0, boot - k - 1)] if k >= 0 else float("inf")   # t 가 이 값보다 크면 그 회 수가 k 이하
    rows, prev = [], 0.0
    for j, s in enumerate(order):
        prev = max(prev, (over[j] + 1) / float(boot + 1))   # 2016 논문: 앞 규칙의 조정 p 보다 작지 않게
        i = keep[s]
        rows.append({"rule": names[i], "t": round(t[s], 3), "mean": round(w[s], 4), "trades": len(trades[i]),
                     "p_adj": round(prev, 4), "reject": prev <= level})
    return {"method": "Romano-Wolf StepM (studentized on each redraw, 2005) + adjusted p (2016), stationary bootstrap", "sessions": T,
            "rules": len(trades), "tested": S, "skipped_few_days": few, "skipped_flat": flat,
            "skipped_no_trades": len(trades) - S - few - flat,
            "min_days": min_days, "boot": boot, "seed": seed, "level": level, "q": q,
            "d1": round(d1, 3) if abs(d1) != float("inf") else None, "rejected": sum(1 for r in rows if r["reject"]),
            "rows": rows}


def rw_lines(rw):
    if not rw:
        return ["6. 여러 규칙 동시 검정 (Romano-Wolf): 거래일이 %d일보다 적거나, 거래가 난 거래일이 %d일 이상이고 거래일별 "
                "성적이 변하는 규칙이 없어 계산하지 않았습니다." % (DSR_MIN_SESSIONS, RW_MIN_DAYS)]
    out = []
    if rw["skipped_few_days"]:
        out.append("거래가 난 거래일이 %d일보다 적은 %d개" % (rw["min_days"], rw["skipped_few_days"]))
    if rw.get("skipped_flat"):
        out.append("거래일별 성적이 늘 같은 %d개" % rw["skipped_flat"])
    if rw["skipped_no_trades"]:
        out.append("거래가 없는 %d개" % rw["skipped_no_trades"])
    head = ("6. 여러 규칙 동시 검정 (Romano-Wolf 2005, 단계별): 규칙 %d개의 거래일별 비용 뺀 R 합 (거래일 %d일) 평균이 "
            "각각 0 보다 큰지 한꺼번에 검정했습니다%s. 거래일을 덩어리째 %s번 다시 뽑아 (정상 부트스트랩, 덩어리 평균 길이 "
            "%g일) 같은 날 규칙끼리 닮은 정도는 그대로 두고 며칠씩 이어지는 흔들림은 어느 정도 감안하면서, 실력 없는 규칙이 "
            "하나라도 우연히 통과할 확률이 %d%% 를 넘지 않게 묶습니다 (거래일이 많고 덩어리도 함께 길어질 때 성립하는 성질)." % (
                rw["tested"], rw["sessions"], (" (%s는 뺌)" % ", ".join(out)) if out else "", format(rw["boot"], ","),
                round(1 / rw["q"], 2), round(100 * rw["level"])))
    top = rw["rows"][0]
    L = [head]
    if rw["rejected"]:
        hits = [r for r in rw["rows"] if r["reject"]]
        L.append("   평균이 0 보다 크다고 말할 수 있는 규칙 %d개: %s." % (len(hits), ", ".join(
            "%s (t %+.2f, 조정 p %.3f)" % (r["rule"], r["t"], r["p_adj"]) for r in hits[:3]) + (" 등" if len(hits) > 3 else "")))
        L.append("   그래도 한 번의 실험이고 지난 자료입니다. 미래 검증으로 다시 확인하세요.")
    else:
        L.append("   평균이 0 보다 크다고 말할 수 있는 규칙이 없습니다. t 값이 가장 큰 규칙은 %s (t %+.2f, 조정 p %.3f) "
                 "입니다." % (top["rule"], top["t"], top["p_adj"]))
    if rw["d1"] is not None:
        L.append("   첫 단계 문턱은 t %+.2f 입니다 (규칙 하나만 볼 때 한쪽 5%% 문턱은 정규 근사로 +1.64)." % rw["d1"])
    L.append("   전 기간 표의 홀름 보정은 거래 한 건씩 보고 규칙끼리 닮은 정도를 쓰지 않습니다. 이 검정은 거래일 단위로 보고 닮은 "
             "정도를 감안합니다. t 의 표준오차는 SPA 검정과 같이 거래일끼리 이어지는 정도 (자기상관) 까지 넣었고, 다시 뽑을 "
             "때마다 그 자료로 다시 냅니다. 거래일별 성적의 성질이 시간이 지나도 같고 멀리 떨어진 거래일끼리는 거의 독립이라고 칩니다. 논문의 결과는 거래일이 늘면서 "
             "덩어리도 길어질 때의 것인데, 여기서는 덩어리 평균 길이를 %g일로 고정했습니다. 판정 문장은 바꾸지 않습니다."
             % round(1 / rw["q"], 2))
    line = rw_block_line(rw)
    if line:
        L.append(line)
    return L


SPA_Q = BLOCK_Q
SPA_BOOT = RW_BOOT
SPA_LEVEL = RW_LEVEL
SPA_KEYS = ("lower", "consistent", "upper")


def spa(trades, dates, names, seed=19, boot=SPA_BOOT, q=SPA_Q, level=SPA_LEVEL, min_days=RW_MIN_DAYS):
    """가장 좋은 규칙이 매매 안 함보다 나은가: Hansen, "A Test for Superior Predictive Ability", Journal of Business &
    Economic Statistics 23(4), 2005. 기준 (매매 안 함) 대비 성적 d_{k,t} 는 규칙 k 의 거래일 t 비용 뺀 R 합 (거래 없는 날 0),
    영가설은 모든 규칙의 기대값이 0 이하 (식 1). 통계량 T = max(max_k √n d̄_k/ω̂_k, 0) (2.1절), 정상 부트스트랩으로
    다시 뽑은 평균을 g_l, g_c, g_u 로 중심을 옮겨 T* 를 내고 (같은 ω̂ 를 쓴다), p = #{T* > T}/B (3절).
    g_c 는 t 가 -√(2 log log n) 아래인 규칙을 제 평균대로 둔다 (SPA_c). 통계량이 0 이면 (모든 평균이 0 이하) 2.2절대로
    기각하지 않는다. 이때 p 는 실험실이 1 로 적는다: 논문 식을 그대로 쓰면 0 에 몰린 T* 때문에 p 가 작게 나올 수 있고,
    Corollary 2 는 t > 0 에서만 성립한다. 판정·글은 반올림 전 통계량이 0 보다 큰지 (above_zero) 로 가른다.
    q 는 고정이다 (논문 보조정리 1 은 q → 0 을 요구, 실증 표 6 은 0.25 고정). 규칙은 romano_wolf 와 같게 고른다.
    5% 문턱 crit 은 통계량이 이 값 이상이고 0 보다 크면 p 가 level 이하가 되는 값이다. 6번과 같은 seed 면 다시 뽑는
    거래일도 같다."""
    T = len(dates)
    if T < DSR_MIN_SESSIONS:
        return None
    keep, cols, w2, few, flat = block_columns(trades, dates, min_days, q)
    S = len(keep)
    if not S:
        return None
    d = [sum(xs) / float(T) for xs in cols]
    sc = [math.sqrt(T / v) for v in w2]                     # √n / ω̂
    t = [d[s] * sc[s] for s in range(S)]
    stat = max(max(t), 0.0)
    cut = math.sqrt(2 * math.log(math.log(T)))              # t 가 -cut 아래면 '뚜렷이 0 아래'
    g = {"lower": [max(0.0, x) for x in d],
         "consistent": [x if x * sc[s] >= -cut else 0.0 for s, x in enumerate(d)],
         "upper": list(d)}
    rng = random.Random(seed)
    stars = {k: [] for k in SPA_KEYS}
    for _ in range(boot):
        idx = stationary_indices(T, q, rng)
        m = [sum(map(xs.__getitem__, idx)) / float(T) for xs in cols]
        for k in SPA_KEYS:
            gk = g[k]
            stars[k].append(max(0.0, max((m[s] - gk[s]) * sc[s] for s in range(S))))
    allow = int(math.floor(level * boot + 1e-9))            # p ≤ level 이려면 T* > T 인 회가 이 수 이하
    p, crit = {}, {}
    for k in SPA_KEYS:
        p[k] = sum(1 for v in stars[k] if v > stat) / float(boot) if stat > 0 else 1.0
        srt = sorted(stars[k])
        crit[k] = srt[boot - 1 - allow] if allow < boot else 0.0
    order = sorted(range(S), key=lambda s: -t[s])
    rows = [{"rule": names[keep[s]], "t": round(t[s], 3), "mean": round(d[s], 4), "trades": len(trades[keep[s]]),
             "poor": t[s] < -cut} for s in order]
    return {"method": "Hansen SPA (2005), stationary bootstrap", "sessions": T, "rules": len(trades), "tested": S,
            "skipped_few_days": few, "skipped_flat": flat, "skipped_no_trades": len(trades) - S - few - flat,
            "min_days": min_days, "boot": boot, "seed": seed, "level": level, "q": q,
            "stat": round(stat, 3), "above_zero": stat > 0, "cut": round(cut, 3),
            "poor": sum(1 for r in rows if r["poor"]),
            "p": {k: round(p[k], 4) for k in SPA_KEYS}, "crit": {k: round(crit[k], 3) for k in SPA_KEYS},
            "reject": stat > 0 and p["consistent"] <= level, "rows": rows}


def spa_lines(sp):
    if not sp:
        return ["7. 가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen SPA): 거래일이 %d일보다 적거나, 거래가 난 거래일이 %d일 "
                "이상이고 거래일별 성적이 변하는 규칙이 없어 계산하지 않았습니다." % (DSR_MIN_SESSIONS, RW_MIN_DAYS)]
    out = []
    if sp["skipped_few_days"]:
        out.append("거래가 난 거래일이 %d일보다 적은 %d개" % (sp["min_days"], sp["skipped_few_days"]))
    if sp.get("skipped_flat"):
        out.append("거래일별 성적이 늘 같은 %d개" % sp["skipped_flat"])
    if sp["skipped_no_trades"]:
        out.append("거래가 없는 %d개" % sp["skipped_no_trades"])
    top = sp["rows"][0]
    L = ["7. 가장 좋은 규칙이 매매 안 함보다 나은가 (Hansen 2005 SPA): 규칙 %d개 (거래일 %d일%s) 가운데 참 평균 (기대값) 이 "
         "0 보다 크다고 말할 수 있는 규칙이 하나라도 있는지 봤습니다. 거래일별 비용 뺀 R 합으로 보고, 거래일을 덩어리째 %s번 "
         "다시 뽑았습니다 (정상 부트스트랩, 덩어리 평균 길이 %g일)." % (
             sp["tested"], sp["sessions"], (", %s는 뺌" % ", ".join(out)) if out else "", format(sp["boot"], ","),
             round(1 / sp["q"], 2))]
    if not sp["above_zero"]:
        L.append("   매매 안 함보다 낫다고 말할 수 있는 규칙이 없습니다. 거래일당 평균이 0 보다 큰 규칙이 하나도 없어 통계량이 "
                 "0 입니다. 논문 (2.2절) 은 이때 기각하지 않는다고 적었고, 실험실은 p 를 1 로 적습니다. t 가 가장 큰 규칙은 "
                 "%s (t %+.2f) 입니다." % (top["rule"], top["t"]))
    elif sp["reject"]:
        L.append("   매매 안 함보다 나은 규칙이 있다고 %d%% 수준에서 말할 수 있습니다 (p %.3f). t 가 가장 큰 규칙은 %s (t %+.2f) "
                 "입니다. 한 번의 실험이고 지난 자료이니 미래 검증으로 다시 확인하세요." % (
                     round(100 * sp["level"]), sp["p"]["consistent"], top["rule"], top["t"]))
    else:
        L.append("   매매 안 함보다 낫다고 말할 수 있는 규칙이 없습니다. t 가 가장 큰 규칙은 %s (t %+.2f) 이고, p 는 %.3f "
                 "입니다." % (top["rule"], top["t"], sp["p"]["consistent"]))
    poor = ("   평균이 뚜렷이 0 아래인 규칙 (t 가 -%.2f 아래) %d개는 문턱을 잡을 때 평균을 0 으로 끌어올리지 않고 제 평균대로 "
            "둡니다. 그래서 나쁜 규칙이 많아도 문턱이 덜 올라갑니다. 이 경계 (√(2 log log n)) 는 유의 수준이 아니라 거래일 "
            "수로 정해지는 값입니다." % (sp["cut"], sp["poor"]))
    if sp["above_zero"]:
        # 문턱은 어느 규칙이 '뚜렷이 0 아래' 인지에 따라 바뀐다: 통계량이 0 보다 클 때 (가장 좋은 규칙이 그 묶음 밖일 때) 만 적는다
        poor += (" 이번 자료의 5%% 문턱은 t %+.2f 이고, 모든 규칙의 평균을 0 으로 두면 %+.2f 입니다."
                 % (sp["crit"]["consistent"], sp["crit"]["upper"]))
    L.append(poor)
    L.append("   Romano-Wolf 검정은 규칙마다 0 보다 큰지 보고, 이 검정은 매매 안 함보다 나은 규칙이 하나라도 있는지만 봅니다. 어느 규칙인지는 "
             "말하지 않습니다. 여기 t 는 Romano-Wolf 검정과 같습니다 (자기상관까지 넣은 표준오차로 나눈 값). "
             "거래일별 성적의 성질이 시간이 지나도 같고 멀리 떨어진 거래일끼리는 거의 독립이라고 칩니다. p 는 근사입니다. "
             "논문의 결과는 거래일이 늘면서 덩어리도 길어질 때의 것인데, 여기서는 덩어리 평균 길이를 논문 실증처럼 %g일로 "
             "고정했습니다. 판정 문장은 바꾸지 않습니다." % round(1 / sp["q"], 2))
    line = spa_block_line(sp)
    if line:
        L.append(line)
    return L

MCS_LEVEL = 0.10         # 묶음이 가장 좋은 것을 담을 확률 90%. Hansen·Lunde·Nason 2011 모의실험이 본 수준
NO_TRADE = "매매 안 함"


def mcs(trades, dates, names, seed=19, boot=RW_BOOT, q=BLOCK_Q, level=MCS_LEVEL, min_days=RW_MIN_DAYS):
    """가장 좋은 것과 구별되지 않는 묶음: Hansen, Lunde, Nason, "The Model Confidence Set", Econometrica 79(2), 2011.
    후보는 6, 7번과 같은 규칙 (rule_columns) 과 매매 안 함 (늘 0). 손실은 거래일별 비용 뺀 R 합에 마이너스를 붙인 값.
    통계량 T_max = max_i t_i· (t_i· = 지금 묶음의 평균 손실보다 i 의 손실이 큰 정도 / 표준오차, 3.1.2절), 지울 것은 그
    argmax (명제 1). 논문 별도 부록 1절대로 다시 뽑는 번호를 한 번 정해 모든 단계에 같이 쓰고 (부록이 허용한 정상 부트스트랩),
    분산은 다시 뽑은 평균으로 어림하고 (3(a)), p = #{T*_max > T_max}/B 로 센다. 부록 3(c) 의 식은 부등호가 거꾸로
    인쇄돼 있는데 그대로면 통계량이 클수록 p 가 커지므로, Hansen 2005 SPA 와 같은 방향으로 센다. 하나가 남을 때까지
    지워 나가며 MCS p (정의 4: 지금까지 나온 p 의 최댓값, 마지막 하나는 1) 를 내고, MCS p 가 level 이상인 것이 1-level
    묶음이다 (정리 3). 남는 규칙이 없거나 거래일이 DSR_MIN_SESSIONS 보다 적으면 None."""
    T = len(dates)
    if T < DSR_MIN_SESSIONS:
        return None
    keep, cols, few, flat = rule_columns(trades, dates, min_days)
    if not keep:
        return None
    labels = [NO_TRADE] + [names[i] for i in keep]
    loss = [[0.0] * T] + [[-x for x in xs] for xs in cols]
    lbar = [sum(r) / float(T) for r in loss]
    rng = random.Random(seed)
    zeta = [[] for _ in loss]                    # 후보마다 다시 뽑은 평균 손실 - 원래 평균 손실 (B 개)
    for _ in range(boot):
        idx = stationary_indices(T, q, rng)
        for i, r in enumerate(loss):
            zeta[i].append(sum(map(r.__getitem__, idx)) / float(T) - lbar[i])
    alive = list(range(len(loss)))
    out, run = {}, 0.0
    step = 0
    while len(alive) > 1:
        m = float(len(alive))
        avg = sum(lbar[i] for i in alive) / m
        zc = [sum(v) / m for v in zip(*(zeta[i] for i in alive))]
        dev = {i: [a - c for a, c in zip(zeta[i], zc)] for i in alive}
        sd = {i: math.sqrt(sum(v * v for v in dev[i]) / boot) for i in alive}
        t = {i: (lbar[i] - avg) / sd[i] if sd[i] > 0 else 0.0 for i in alive}
        tmax = max(t[i] for i in alive)
        worst = next(i for i in alive if t[i] == tmax)            # 같으면 앞 (매매 안 함이 맨 앞)
        cols_t = [[d / sd[i] for d in dev[i]] if sd[i] > 0 else [0.0] * boot for i in alive]
        p = sum(1 for v in zip(*cols_t) if max(v) > tmax) / float(boot)
        run = max(run, p)
        step += 1
        out[worst] = (step, tmax, p, run)
        alive.remove(worst)
    out[alive[0]] = (step + 1, None, 1.0, 1.0)
    rows = []
    for i in sorted(out, key=lambda i: -out[i][0]):              # 마지막까지 남은 것부터
        st, tm, pp, mp = out[i]
        rows.append({"rule": labels[i], "mean": round(-lbar[i], 4), "out_step": st,
                     "t": round(tm, 3) if tm is not None else None, "p_step": round(pp, 4), "mcs_p": round(mp, 4),
                     "in_set": mp >= level, "no_trade": i == 0,
                     "trades": len(trades[keep[i - 1]]) if i else 0})
    inset = [r for r in rows if r["in_set"]]
    nt = next(r for r in rows if r["no_trade"])
    return {"method": "Model Confidence Set (Hansen, Lunde, Nason 2011), T_max, stationary bootstrap", "sessions": T,
            "rules": len(trades), "tested": len(keep), "skipped_few_days": few, "skipped_flat": flat,
            "skipped_no_trades": len(trades) - len(keep) - few - flat, "min_days": min_days, "boot": boot,
            "seed": seed, "level": level, "q": q, "size": len(inset),
            "rules_in": sum(1 for r in inset if not r["no_trade"]), "no_trade_in": nt["in_set"],
            "no_trade_p": nt["mcs_p"], "rows": rows}


def mcs_lines(mc):
    if not mc:
        return ["8. 가장 좋은 것과 구별되지 않는 묶음 (MCS): 거래일이 %d일보다 적거나, 거래가 난 거래일이 %d일 이상이고 "
                "거래일별 성적이 변하는 규칙이 없어 계산하지 않았습니다." % (DSR_MIN_SESSIONS, RW_MIN_DAYS)]
    out = []
    if mc["skipped_few_days"]:
        out.append("거래가 난 거래일이 %d일보다 적은 %d개" % (mc["min_days"], mc["skipped_few_days"]))
    if mc.get("skipped_flat"):
        out.append("거래일별 성적이 늘 같은 %d개" % mc["skipped_flat"])
    if mc["skipped_no_trades"]:
        out.append("거래가 없는 %d개" % mc["skipped_no_trades"])
    pct = round(100 * (1 - mc["level"]))
    L = ["8. 가장 좋은 것과 구별되지 않는 묶음 (MCS, Hansen·Lunde·Nason 2011): 규칙 %d개와 매매 안 함 (거래일 %d일%s) "
         "가운데 거래일별 비용 뺀 R 합의 참 평균이 가장 높은 것을 담는 %d%% 묶음을 냈습니다. 가장 못한 것을 하나씩 지워 "
         "나가고, 거래일을 덩어리째 %s번 다시 뽑았습니다 (정상 부트스트랩, 덩어리 평균 길이 %g일)." % (
             mc["tested"], mc["sessions"], (", %s는 뺌" % ", ".join(out)) if out else "", pct, format(mc["boot"], ","),
             round(1 / mc["q"], 2))]
    inset = [r for r in mc["rows"] if r["in_set"]]
    shown = ", ".join("%s (MCS p %.3f)" % (r["rule"], r["mcs_p"]) for r in inset[:5]) + (" 등" if len(inset) > 5 else "")
    gone = mc["tested"] + 1 - mc["size"]
    L.append("   묶음에 남은 것 %d개: %s." % (mc["size"], shown))
    if mc["no_trade_in"]:
        L.append("   매매 안 함이 묶음 안에 있습니다. 매매 안 함이 가장 좋은 것보다 못하다고 말할 수 없다는 뜻입니다. 묶음 밖으로 "
                 "빠진 %d개는 가장 좋은 것보다 못하다고 말할 수 있습니다." % gone)
    else:
        L.append("   매매 안 함은 묶음 밖입니다 (MCS p %.3f). 가장 좋은 것은 규칙 쪽에 있고, 매매 안 함은 그보다 못하다고 "
                 "말할 수 있습니다. %s 한 번의 실험이고 지난 자료이니 미래 검증으로 다시 확인하세요." % (
                     mc["no_trade_p"], ("묶음에는 규칙 하나 (%s) 만 남았습니다." % inset[0]["rule"]) if mc["rules_in"] == 1
                     else "묶음 안의 규칙 %d개 가운데 어느 것이 가장 좋은지는 가리지 못했습니다." % mc["rules_in"]))
    L.append("   묶음 안에 있다고 좋은 규칙이라는 뜻은 아닙니다. 자료가 적어 구별할 힘이 없으면 묶음이 커집니다 (논문 2.1절). "
             "MCS p 는 그것이 가장 좋을 확률이 아닙니다 (논문 2.3절). 거래일별 성적의 성질이 시간이 지나도 같고 멀리 떨어진 "
             "거래일끼리는 거의 독립이라고 칩니다 (논문 가정 2). 거래일이 많을 때 성립하는 성질인데, 덩어리 평균 길이를 %g일로 "
             "고정했으니 근사입니다. 판정 문장은 바꾸지 않습니다." % round(1 / mc["q"], 2))
    line = mcs_block_line(mc)
    if line:
        L.append(line)
    return L


BLOCK_LENGTHS = (2, 4, 8)   # 덩어리 평균 길이 (거래일). 4 가 본 계산 (BLOCK_Q), 2 와 8 은 반과 두 배로 바꿔 본 것
COUNT_WORD = {2: "두", 3: "세", 4: "네", 5: "다섯"}


def rw_brief(rw, n):
    if not rw:
        return {"block": n}
    top = rw["rows"][0]
    return {"block": n, "q": rw["q"], "tested": rw["tested"], "d1": rw["d1"], "top": top["rule"], "top_t": top["t"],
            "top_p_adj": top["p_adj"], "rejected": rw["rejected"], "passed": [r["rule"] for r in rw["rows"] if r["reject"]]}


def spa_brief(sp, n):
    if not sp:
        return {"block": n}
    return {"block": n, "q": sp["q"], "tested": sp["tested"], "stat": sp["stat"], "above_zero": sp["above_zero"],
            "p": sp["p"]["consistent"], "crit": sp["crit"]["consistent"], "reject": sp["reject"],
            "top": sp["rows"][0]["rule"], "top_t": sp["rows"][0]["t"]}


def mcs_brief(mc, n):
    if not mc:
        return {"block": n}
    return {"block": n, "q": mc["q"], "tested": mc["tested"], "size": mc["size"], "rules_in": mc["rules_in"],
            "no_trade_in": mc["no_trade_in"], "no_trade_p": mc["no_trade_p"]}


def block_check(trades, dates, names, rw, sp, mc, lengths=BLOCK_LENGTHS):
    """6~8번을 덩어리 평균 길이만 바꿔 (q = 1/길이) 다시 낸 요약을 각 결과의 by_block 에 붙인다 (길이 순서대로).
    본 계산과 같은 길이는 다시 내지 않고 본 결과를 옮긴다. 다른 길이는 표준오차 (6, 7번은 커널 분산, 8번은 다시 뽑은 평균의 흩어짐) 도 그 q 로 다시 내고,
    시드·다시 뽑는 횟수·수준·최소 거래일은 본 계산과 같다. 덩어리 길이는 논문들도 정답을 주지 않는다:
    Romano, Wolf 2005 7절 (1257-1259쪽) 은 거래일이 늘면 길이도 늘되 거래일보다 느리게 늘어야 한다는 조건이 실제로
    고르는 데 별 도움이 안 된다며 자료로 길이를 고르는 방법 (알고리즘 7.1) 을 냈고, Hansen, Lunde, Nason 2011 각주 14 (484쪽) 는 길이 12 로 낸
    MCS p 를 6, 9 로도 내 비슷한지 봤다. 실험실은 길이를 고르지 않고 나란히 보여 주기만 한다. 판정 문장은 바꾸지 않는다."""
    for res, fn, brief in ((rw, romano_wolf, rw_brief), (sp, spa, spa_brief), (mc, mcs, mcs_brief)):
        if not res:
            continue
        rows = []
        for n in lengths:
            q = 1.0 / n
            if abs(q - res["q"]) < 1e-12:
                rows.append(brief(res, n))
            else:
                rows.append(brief(fn(trades, dates, names, seed=res["seed"], boot=res["boot"], level=res["level"],
                                     min_days=res["min_days"], q=q), n))
        res["by_block"] = rows
    return rw, sp, mc


def block_nums(bb, key, fmt):
    return " / ".join("-" if r.get(key) is None else fmt % r[key] for r in bb)


def block_head(bb, main_q):
    lens = "·".join("%d" % r["block"] for r in bb)
    return "   덩어리 평균 길이를 %s일로 바꿔 보면 (%g일이 위 계산, 표준오차도 그 길이로 다시 냄)" % (lens, round(1 / main_q, 2))


def all_computed(bb, key):
    return all(r.get(key) is not None for r in bb)


def rw_block_line(rw):
    bb = rw.get("by_block")
    if not bb:
        return None
    n = COUNT_WORD.get(len(bb), "%d개" % len(bb))
    line = block_head(bb, rw["q"]) + ": 첫 단계 문턱 t %s, 가장 큰 t %s, 통과한 규칙 %s개." % (
        block_nums(bb, "d1", "%+.2f"), block_nums(bb, "top_t", "%+.2f"), block_nums(bb, "rejected", "%d"))
    if all_computed(bb, "rejected"):
        if len({r["top"] for r in bb}) > 1:
            line += " t 가 가장 큰 규칙은 길이에 따라 다릅니다."
        sets = {tuple(sorted(r["passed"])) for r in bb}
        if len(sets) > 1:
            line += " 통과한 규칙이 길이에 따라 다르니, 이 결과는 덩어리 길이에 기대고 있습니다."
        elif not bb[0]["passed"]:
            line += " %s 길이 모두 통과한 규칙이 없습니다." % n
        else:
            line += " %s 길이에서 통과한 규칙이 같습니다." % n
    return line + (" Romano·Wolf 2005 7절은 길이를 자료로 고르는 방법 (알고리즘 7.1) 을 냈지만, 실험실은 길이를 고르지 않고 "
                   "나란히 보여 주기만 합니다.")


def spa_block_line(sp):
    bb = sp.get("by_block")
    if not bb:
        return None
    n = COUNT_WORD.get(len(bb), "%d개" % len(bb))
    head = block_head(bb, sp["q"])
    if all_computed(bb, "above_zero") and not any(r["above_zero"] for r in bb):
        return head + (": 표준오차가 바뀌어도 평균의 부호는 그대로라, %s 길이 모두 통계량이 0 이고 p 는 1 입니다 (t 는 "
                       "Romano-Wolf 검정과 같습니다)." % n)
    line = head + ": p %s, %d%% 문턱 t %s, 가장 큰 t %s." % (
        block_nums(bb, "p", "%.3f"), round(100 * sp["level"]), block_nums(bb, "crit", "%+.2f"), block_nums(bb, "top_t", "%+.2f"))
    if all_computed(bb, "reject"):
        if len({r["reject"] for r in bb}) > 1:
            line += " 나은 규칙이 있다고 말할 수 있는지가 길이에 따라 다르니, 이 결과는 덩어리 길이에 기대고 있습니다."
        else:
            line += " 나은 규칙이 있다고 말할 수 %s지는 %s 길이에서 같습니다." % ("있는" if bb[0]["reject"] else "없는", n)
    return line


def mcs_block_line(mc):
    bb = mc.get("by_block")
    if not bb:
        return None
    n = COUNT_WORD.get(len(bb), "%d개" % len(bb))
    line = block_head(bb, mc["q"]) + ": 묶음에 남은 것 %s개, 매매 안 함의 MCS p %s." % (
        block_nums(bb, "size", "%d"), block_nums(bb, "no_trade_p", "%.3f"))
    if all_computed(bb, "no_trade_in"):
        ins = {r["no_trade_in"] for r in bb}
        if len(ins) > 1:
            line += " 매매 안 함이 묶음 안인지가 길이에 따라 다르니, 이 결과는 덩어리 길이에 기대고 있습니다."
        else:
            line += " 매매 안 함은 %s 길이 모두 묶음 %s입니다." % (n, "안" if bb[0]["no_trade_in"] else "밖")
    return line + " 논문 실증도 길이 12 로 낸 MCS p 를 6, 9 로 다시 내 비슷한지 봤습니다 (각주 14)."


def _beta_cf(a, b, x):
    """불완전 베타 함수의 연분수 (Lentz)."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((a - 1.0 + m2) * (a + m2)), -(a + m) * (a + b + m) * x / ((a + m2) * (a + 1.0 + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-15:
            break
    return h


def reg_inc_beta(a, b, x):
    """정규화된 불완전 베타 I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_cf(a, b, x) / a
    return 1.0 - front * _beta_cf(b, a, 1.0 - x) / b


def t_sf(t, df):
    """t 분포 (자유도 df) 의 오른쪽 꼬리 P(r > t)."""
    tail = 0.5 * reg_inc_beta(df / 2.0, 0.5, df / (df + t * t))
    return tail if t >= 0 else 1.0 - tail


def t_isf(p, df):
    """t_sf(t, df) = p 인 t (0 < p < 1, 이분법)."""
    lo, hi = -1.0, 1.0
    while t_sf(lo, df) < p:
        lo *= 2
    while t_sf(hi, df) > p:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_sf(mid, df) > p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


HAIRCUT_KEYS = ("bonferroni", "holm", "bhy")


def adjusted_ps(ps):
    """Harvey·Liu (2015) 15-16쪽의 조정 p (입력 순서 그대로): 본페로니 min(M p, 1), 홀름 min(max_{j≤i} (M-j+1) p_(j), 1),
    BHY p_(M) 은 그대로, i < M 은 min(p_(i+1) 조정값, M c(M) / i · p_(i)), c(M) = Σ 1/j (논문에 인쇄된 대로. Benjamini·
    Yekutieli 원래 식은 가장 큰 p 도 c(M) 배 하므로, 이 식은 p 가 모두 작을 때 그보다 덜 보수적이다)."""
    M = len(ps)
    order = sorted(range(M), key=lambda i: ps[i])
    c = sum(1.0 / j for j in range(1, M + 1))
    bhy, nxt = [0.0] * M, None
    for r in range(M - 1, -1, -1):                              # r = 0 이 가장 작은 p
        i = order[r]
        nxt = ps[i] if nxt is None else min(nxt, M * c / (r + 1) * ps[i])
        bhy[i] = nxt
    return {"bonferroni": [min(M * x, 1.0) for x in ps], "holm": holm(ps), "bhy": bhy}


def haircut(trades, dates, names):
    """여러 번 시험한 만큼 샤프를 깎기: Harvey, Liu, "Backtesting", Journal of Portfolio Management 42(1), 2015.
    샤프는 5번 DSR 과 같다 (거래일별 비용 뺀 R 합의 평균 / 표준편차, 거래일 단위, 샤프를 낼 수 있는 규칙 전부). 규칙마다
    t = SR √T 의 한 번 시험 p 를 t 분포 (자유도 T-1, 식 3) 로 내고, 시험한 규칙 전체의 p 로 본페로니, 홀름, BHY 조정 p 를
    낸 뒤 (15-16쪽), 조정 p 와 같은 p 를 주는 샤프를 깎은 샤프로 삼는다 (식 5). 깎은 비율 = (SR - 깎은 SR) / SR, 세 방법
    평균도 낸다 (논문이 세 방법과 그 평균을 보인다). 논문과 다른 점: (1) 논문은 롱숏 전략을 뒤집을 수 있어 양쪽 검정이지만
    비용 낸 단타 규칙은 뒤집어 거래할 수 없어 한쪽 (평균 > 0) 으로 본다. 그래서 조정 p 가 0.5 이상이면 깎은 샤프를 0 으로
    둔다. (2) 논문은 시험한 전략을 다 볼 수 없어 HLZ 모형으로 다른 전략의 p 를 뽑지만, 실험실은 시험한 규칙을 다 아니
    그 p 를 그대로 쓴다. 샤프가 0 보다 큰 규칙만 깎는다. 샤프를 낼 수 있는 규칙이 2개 미만이거나 거래일이
    DSR_MIN_SESSIONS 보다 적으면 None."""
    T = len(dates)
    if T < DSR_MIN_SESSIONS:
        return None
    series = [session_series(rs, dates) for rs in trades]
    srs = [(i, sharpe(xs)) for i, xs in enumerate(series)]
    srs = [(i, s) for i, s in srs if s is not None]
    M = len(srs)
    if M < 2:
        return None
    root, year = math.sqrt(T), math.sqrt(YEAR_SESSIONS)
    ps = [t_sf(s * root, T - 1) for _, s in srs]
    adj = adjusted_ps(ps)
    rows = []
    for j, (i, s) in enumerate(srs):
        row = {"rule": names[i], "trades": len(trades[i]), "sharpe": round(s, 4), "sharpe_year": round(s * year, 3),
               "t": round(s * root, 3), "p": ps[j]}
        cuts = []
        for k in HAIRCUT_KEYS:
            pa = adj[k][j]
            row["p_" + k] = pa
            if s > 0:
                h = t_isf(pa, T - 1) / root if pa < 0.5 else 0.0
                row["hsr_year_" + k] = round(h * year, 3)
                row["cut_" + k] = round((s - h) / s, 4)
                cuts.append((s - h) / s)
        if cuts:
            row["cut_avg"] = round(sum(cuts) / len(cuts), 4)
        rows.append(row)
    rows.sort(key=lambda r: -r["sharpe"])                       # 같으면 앞 규칙 (정렬은 안정)
    for r in rows:
        for k in ("p",) + tuple("p_" + k for k in HAIRCUT_KEYS):
            r[k] = float("%.4g" % r[k])
    pos = [r for r in rows if r["sharpe"] > 0]
    return {"method": "Haircut Sharpe ratio (Harvey, Liu 2015), one-sided", "sessions": T, "rules": len(trades),
            "tested": M, "positive": len(pos), "left_bhy": sum(1 for r in pos if r["hsr_year_bhy"] > 0),
            "best": rows[0], "rows": rows}


def haircut_lines(hc):
    if not hc:
        return ["9. 여러 번 시험한 만큼 깎은 샤프 (Harvey·Liu): 거래일이 %d일보다 적거나 샤프를 낼 수 있는 규칙이 2개 미만이라 "
                "계산하지 않았습니다." % DSR_MIN_SESSIONS]
    b = hc["best"]
    L = ["9. 여러 번 시험한 만큼 깎은 샤프 (Haircut, Harvey·Liu 2015): 규칙 %d개 (거래일 %d일%s) 의 샤프 (5번과 같음) 를 "
         "한 번만 시험했을 때의 p 로 바꾸고, %d개를 시험한 만큼 p 를 키운 뒤 다시 샤프로 되돌렸습니다 (본페로니, 홀름, BHY)."
         % (hc["tested"], hc["sessions"], (", 거래가 없어 샤프를 못 낸 규칙 %d개는 뺌" % (hc["rules"] - hc["tested"]))
            if hc["rules"] > hc["tested"] else "", hc["tested"])]
    if b["sharpe"] <= 0:
        L.append("   샤프가 0 보다 큰 규칙이 없어 깎을 것이 없습니다. 샤프가 가장 높은 규칙은 %s (거래일 %+.3f, 연 환산 %+.2f) "
                 "입니다." % (b["rule"], b["sharpe"], b["sharpe_year"]))
    else:
        L.append("   샤프가 가장 높은 %s: 연 환산 %+.2f, 한 번만 시험했을 때 p %.4f. 깎은 샤프는 본페로니·홀름 %+.2f "
                 "(%.0f%% 깎임), BHY %+.2f (%.0f%% 깎임), 세 방법 평균 %.0f%% 깎임입니다. 가장 높은 샤프에서는 홀름과 "
                 "본페로니가 같습니다." % (b["rule"], b["sharpe_year"], b["p"], b["hsr_year_holm"], 100 * b["cut_holm"],
                                          b["hsr_year_bhy"], 100 * b["cut_bhy"], 100 * b["cut_avg"]))
        L.append("   샤프가 0 보다 큰 규칙 %d개 가운데 BHY 로 깎아도 0 보다 큰 것은 %d개입니다. 흔히 쓰는 '반으로 깎기' 와 달리 "
                 "깎는 몫은 샤프와 시험한 수에 따라 달라집니다 (논문)." % (hc["positive"], hc["left_bhy"]))
    L.append("   DSR 은 가장 높은 샤프가 우연히 나올 만한 값보다 큰지 보고, 이 방법은 시험한 수만큼 샤프를 얼마나 깎아야 "
             "하는지 봅니다. 논문은 롱숏 전략을 뒤집을 수 있어 양쪽으로 보지만, 비용 낸 단타 규칙은 뒤집어 거래할 수 없어 한쪽 "
             "(평균 > 0) 으로 봅니다. 시험한 규칙을 다 알기에 그 p 를 그대로 씁니다 (논문은 모형으로 어림). 거래일별 성적이 "
             "독립이고 정규분포라고 치는 t 검정이라 꼬리가 두껍거나 며칠씩 이어지면 덜 맞습니다. 판정 문장은 바꾸지 않습니다.")
    return L


# ---------------------------------------------------------------- 실험

# ---------------------------------------------------------------- 심은 우위 잡아내기 (--planted)

PLANT_EDGES = (0.0, 0.1, 0.2, 0.3, 0.5)     # 심는 우위: 거래당 비용 뺀 R 에 더하는 값. 0 은 아무것도 심지 않은 것
PLANT_REPS = 240                            # 길이마다 만드는 자료 수 (규칙 묶음 12개나 20개를 돌아가며 심는다)
PLANT_BOOT = 99                             # 자료마다 거래일을 다시 뽑는 횟수 (6번은 1,000번). 조정 p 가 5 / 100 이면 딱 5%
PLANT_SHARE = 0.8                           # 풀이 글의 "열 번에 여덟 번 이상"
PLANT_SHOW = 0.2                            # 풀이 글에서 예로 드는 우위


def plant_lengths(n):
    """시험할 자료 길이: 지금 길이와, 그보다 1.5배 이상 긴 250·500·750일 중 가장 짧은 것."""
    return [n] + [x for x in (250, 500, 750) if x >= 1.5 * n][:1]


def wilson(k, n, z=1.96):
    """비율 k / n 의 95% 구간 (윌슨)."""
    f = k / float(n)
    c, h = f + z * z / (2 * n), z * math.sqrt(f * (1 - f) / n + z * z / (4.0 * n * n))
    d = 1 + z * z / n
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def plant_group(v):
    """우위를 함께 심는 규칙 묶음: 시가 범위, 손절, 목표가 같은 것 (거래량 조건과 비용 필터만 다르다)."""
    return v["or_minutes"], v["stop"], v.get("pct"), v["target_r"]


def block_spans(n, size, q, rng):
    """stationary_indices 와 같은 정상 부트스트랩을 덩어리로 뽑는다: (시작들, 끝들). 덩어리 길이 (끝 - 시작) 는 평균 1/q 인
    기하분포이고 합이 size 다. 끝은 n 을 넘을 수 있다 (마지막 다음은 처음). q = 1 이면 하루씩 독립으로 뽑는 것과 같다."""
    rnd = rng.random
    if q >= 1:
        a = [int(rnd() * n) for _ in range(size)]
        return a, [x + 1 for x in a]
    starts, ends, left, log, lg = [], [], size, math.log, 1 / math.log(1 - q)
    while left > 0:
        ln = 1 + int(log(1.0 - rnd()) * lg)
        if ln > left:
            ln = left
        a = int(rnd() * n)
        starts.append(a)
        ends.append(a + ln)
        left -= ln
    return starts, ends


PACK = 1 << 24                              # R 을 정수로 바꾸는 눈금 (약 6e-8 R)
PACK_OFF = 1 << 40                          # 음수가 없도록 더하는 값 (R 65,536)


def pack(cols):
    """열 (규칙) 마다 거래일별 값인 cols 를 거래일마다 큰 정수 하나로 묶는다. 열 하나가 64비트 한 칸이라, 큰 정수를 한 번 더하면
    모든 열이 함께 더해진다. 정수 덧셈이라 파이썬 판이나 더하는 순서에 따라 값이 달라지지 않는다."""
    out = []
    for vals in zip(*cols):
        b = struct.pack("<%dQ" % len(vals), *[int(round(v * PACK)) + PACK_OFF for v in vals])
        out.append(int.from_bytes(b, "little"))
    return out


def unpack_means(total, cols, size):
    """size 일을 더한 큰 정수를 열마다의 평균으로 푼다."""
    off, d = size * PACK_OFF, float(PACK) * size
    return [(v - off) / d for v in struct.unpack("<%dQ" % cols, total.to_bytes(8 * cols, "little"))]


def kernel_range(n, q):
    """커널 분산을 보통 분산 (나눗셈 n) 으로 나눈 값이 가질 수 있는 가장 작은 값과 큰 값. 커널을 원형으로 놓은 행렬의 고윳값
    (평균 방향은 뺌) 에서 나온다. 답이 이미 정해진 계산을 건너뛰는 데만 쓴다."""
    r = 1.0 - q
    k = [1.0] + [(n - i) / float(n) * r ** i + i / float(n) * r ** (n - i) for i in range(1, n)]
    turn = [math.cos(2 * math.pi * i / n) for i in range(n)]
    eig = [sum(v * turn[f * i % n] for i, v in enumerate(k)) for f in range(1, n // 2 + 1)]
    return min(eig), max(eig)


class Redraws(object):
    """심은 우위 시험의 자료 하나를 거래일 덩어리로 boot 번 다시 뽑은 것. 6번과 같은 단계별 검정을 하되, 다시 뽑은 t 는 필요할
    때만 낸다. 보통 분산은 모든 규칙을 한꺼번에 더해 싸게 나오고 커널 분산은 그 lo ~ hi 배 사이라서, t 가 문턱을 넘는지가 그것만으로
    정해지면 커널 분산을 내지 않는다. 답은 다 내고 견준 것과 같다 (tests/test_lab.py 가 확인한다)."""

    def __init__(self, T, q, spans, limits):
        self.T, self.q, self.spans, (self.lo, self.hi) = T, q, spans, limits
        self.kept = {}

    def add(self, key, ys):
        """규칙 하나: key 와 거래일별 성적. 커널 분산이 0 이하면 None, 아니면 t."""
        w2 = omega2_fast(ys, self.q)
        if w2 <= 0:
            return None
        m = sum(ys) / self.T
        self.kept[key] = (ys + ys, m, {})
        return m * math.sqrt(self.T / w2)

    def star(self, key, b):
        """b 번째로 다시 뽑은 자료에서 그 규칙의 t."""
        twice, m, done = self.kept[key]
        if b not in done:
            ys = []
            for i, j in zip(*self.spans[b]):
                ys += twice[i:j]
            done[b] = redrawn_t(sum(ys) / self.T - m, omega2_fast(ys, self.q), self.T)
        return done[b]

    def screen(self, key, mean, square):
        """(다시 뽑은 평균 - 원래 평균)² T / 보통 분산. 차이가 0 이하면 0 (t 도 0 이하). 분산이 거의 0 이면 무한대 (직접 내 본다)."""
        d, v = mean - self.kept[key][1], square - mean * mean
        return (float("inf") if v < 1e-3 else d * d * self.T / v) if d > 0 else 0.0

    def reaches(self, b, t, left, *ranked):
        """b 번째에서 left 의 규칙 가운데 하나라도 t 이상인가. ranked: (screen 값, 규칙) 을 큰 것부터 늘어놓은 목록들."""
        if t < 1e-3:
            return any(self.star(k, b) >= t for r in ranked for _, k in r if k in left)
        no, yes = self.lo * t * t * (1 - 1e-3), self.hi * t * t * (1 + 1e-3)      # 묶어 더할 때의 반올림 몫을 남긴다
        for r in ranked:
            for v, k in r:
                if v < no:
                    break
                if k in left and (yes < v < float("inf") or self.star(k, b) >= t):
                    return True
        return False

    def passed(self, ts, ranked, cut):
        """6번과 같은 단계별 검정. ts: 규칙 -> t, ranked[b]: reaches 에 넘길 목록들, cut: t 이상이어도 되는 횟수."""
        left, out = set(ts), set()
        for k in sorted(ts, key=lambda x: -ts[x]):
            n = 0
            for b, r in enumerate(ranked):
                n += self.reaches(b, ts[k], left, *r)
                if n > cut:
                    return out
            out.add(k)
            left.discard(k)
        return out


def planted_sample(job, T, rep):
    """심은 우위 시험의 자료 하나 (길이 T, rep 번째). job 은 planted_edge 가 만든 것. 난수는 (시드, T, rep) 으로 정해져 어느 프로세스가
    몇 번째로 돌리든 답이 같다. [검정한 규칙 수, 문턱이 규칙 하나용일 때 통과했나, 우위마다 동시 검정이 잡았나, 우위마다 심지 않은
    규칙이 통과했나, 우위마다 워크포워드가 잡았나]."""
    X, C, Q, on, use, fams, days = (job[k] for k in ("X", "C", "Q", "on", "use", "fams", "days"))
    n, K, q, edges, boot, cut = job["n"], len(use), job["q"], job["edges"], job["boot"], job["cut"]
    train, test, min_trades = job["train"], job["test"], job["min_trades"]
    rng = random.Random("%d %d %d" % (job["seed"], T, rep))
    rw, other, wf = [], [], []
    D = [i % n for a, b in zip(*block_spans(n, T, job["data_q"], rng)) for i in range(a, b)]
    fam_now = fams[rep % len(fams)]
    Y = {k: list(map(X[k].__getitem__, D)) for k in use}
    # 동시 검정
    S = [0] + list(itertools.accumulate(map(days.__getitem__, D + D)))      # 끝 다음은 처음 (정상 부트스트랩)
    spans = [block_spans(T, T, q, rng) for _ in range(boot)]
    R = Redraws(T, q, spans, job["limits"][T])
    means = [unpack_means(sum(map(S.__getitem__, b)) - sum(map(S.__getitem__, a)), 5 * K, T) for a, b in spans]
    cols, valid = {k: c for c, k in enumerate(use)}, [k for k in use if sum(map(on[k].__getitem__, D)) >= job["min_days"]]
    ts = {}
    for k in valid:
        t = R.add(k, Y[k])
        if t is not None:
            ts[k] = t
    rank = lambda ks: [sorted(((R.screen(k, m[cols[k]], m[2 * K + cols[k]]), k) for k in ks), reverse=True) for m in means]
    rest, own = rank([k for k in ts if k not in fam_now]), rank([k for k in ts if k in fam_now])
    for j, e in enumerate(edges):
        tj, mine_now = ts, own
        if e:
            tj = {k: t for k, t in ts.items() if k not in fam_now}
            keys = []
            for k in fam_now:
                if k in valid:
                    t = R.add((k, e), [y + e * c for y, c in zip(Y[k], map(C[k].__getitem__, D))])
                    if t is not None:
                        tj[(k, e)] = t
                        keys.append((k, e, cols[k]))
            mine_now = [sorted(((R.screen((k, e), m[c] + e * m[K + c],
                                          m[2 * K + c] + 2 * e * m[3 * K + c] + e * e * m[4 * K + c]), (k, e))
                                for k, e, c in keys), reverse=True) for m in means]
        got = R.passed(tj, list(zip(rest, mine_now)), cut)
        mine = {k for k in got if isinstance(k, tuple)}
        rw.append(bool(mine if e else got))
        other.append(bool(got - mine if e else got))
    # 워크포워드: 거래일 앞에서부터 쌓은 합으로 창마다 거래 수, R 합, R 제곱합을 낸다
    acc = {k: [[0.0] + list(itertools.accumulate(s)) for s in (Y[k], map(C[k].__getitem__, D), map(Q[k].__getitem__, D))]
           for k in use}
    sums = [[0.0, 0.0, 0.0] for _ in edges]
    for i in range(train, T, test):
        hi = min(i + test, T)
        cand = []
        for k in use:
            y, c, _ = acc[k]
            cnt = c[i] - c[i - train]
            if cnt >= min_trades:
                cand.append(((y[i] - y[i - train]) / cnt, -k))
        rest = max([x for x in cand if -x[1] not in fam_now], default=None)
        mine = max([x for x in cand if -x[1] in fam_now], default=None)
        for j, e in enumerate(edges):
            pick = max([x for x in (rest, (mine[0] + e, mine[1]) if mine else None) if x], default=None)
            if pick is None:
                continue
            y, c, s2 = acc[-pick[1]]
            cnt, tot, sq = c[hi] - c[i], y[hi] - y[i], s2[hi] - s2[i]
            if e and -pick[1] in fam_now:
                tot, sq = tot + e * cnt, sq + 2 * e * tot + e * e * cnt
            sums[j][0] += cnt
            sums[j][1] += tot
            sums[j][2] += sq
    for cnt, tot, sq in sums:
        m = tot / cnt if cnt else 0.0
        sd = math.sqrt(max(0.0, sq - cnt * m * m) / (cnt - 1)) if cnt >= 2 else 0.0
        wf.append(cnt >= 2 and m - 1.96 * sd / math.sqrt(cnt) > 0)
    return [len(ts), any(t > job["z1"] for t in ts.values())] + rw + other + wf


_JOB = {}


def _job_start(job):
    _JOB.update(job)


def _job_part(T, reps):
    return [planted_sample(_JOB, T, r) for r in reps]


def planted_samples(job, lengths, reps, workers=1):
    """길이마다 자료 reps 개의 결과를 자리마다 더한 것. workers 가 2 이상이면 프로세스를 나눠 돌리고 (답은 같다), 나눌 수 없는
    곳이면 하나로 돌린다."""
    add = lambda rows: [sum(v) for v in zip(*rows)]
    if workers > 1:
        try:
            pickle.dumps(_job_part)            # 이 파일을 다른 이름으로 불러 쓴 코드에서는 자식이 찾지 못한다
            with concurrent.futures.ProcessPoolExecutor(workers, initializer=_job_start, initargs=(job,)) as pool:
                parts = [[pool.submit(_job_part, T, range(i, min(i + 10, reps))) for i in range(0, reps, 10)]
                         for T in lengths]
                return [add([r for f in fs for r in f.result()]) for fs in parts]
        except (ImportError, NotImplementedError, OSError, pickle.PicklingError, concurrent.futures.BrokenExecutor):
            pass
    return [add([planted_sample(job, T, r) for r in range(reps)]) for T in lengths]


def spare_cores():
    """심은 우위 시험에 쓸 프로세스 수: 코어 하나는 남기고 4개까지."""
    return max(1, min(4, (os.cpu_count() or 1) - 1))


def planted_edge(trades, dates, grid, train, test, min_trades, reps=PLANT_REPS, boot=PLANT_BOOT, edges=PLANT_EDGES,
                 lengths=None, q=BLOCK_Q, data_q=1.0, level=RW_LEVEL, min_days=RW_MIN_DAYS, seed=19, progress=None, workers=1):
    """우위를 심으면 잡아내나. 규칙마다 거래당 비용 뺀 평균 R 을 0 으로 맞춰 우위가 없는 자료를 만들고 (거래 빈도와 성적의
    모양은 남고, 같은 날 규칙끼리 닮은 정도도 거의 남는다), 거래일을 하루씩 독립으로 다시 뽑아 길이 T 의 자료를 reps 번 만든다 (data_q 를 1 보다
    작게 주면 평균 1/data_q 일 덩어리로 뽑는다).
    자료마다 시가 범위·손절·목표가 같은 규칙 한 묶음 (거래량 조건과 비용 필터만 다른 것들) 의 모든 거래에 +e R 을 더한다.
    묶음은 차례로 돌아간다. 같은 자료에 e 만 바꿔 다시 시험하므로 e 끼리의 비교에는 뽑기 운이 덜 섞인다.
      동시 검정: 6번의 단계별 검정 (다시 뽑기 boot 번). e > 0 이면 심은 규칙이 하나라도 통과했는지, e = 0 이면 아무 규칙이나
                 통과했는지 (잘못된 통과) 를 센다. single 은 e = 0 에서 문턱을 규칙 하나용 (정규 근사) 으로 두었을 때다.
      워크포워드: 2번과 같은 창과 기준으로 고른 규칙의 시험 기간 평균 R 의 95% 구간 아래쪽이 0 보다 큰지 (고른 규칙이 심은
                 묶음인지는 따지지 않는다). 구간은 여기서만 정규 근사 (평균 - 1.96 표준오차) 로 낸다.
    우위가 늘 같다고 친 것이라 실제 우위 (약해지거나 때에 따라 다른 것) 는 이보다 덜 잡힐 수 있다."""
    n = len(dates)
    if n < DSR_MIN_SESSIONS:
        return None
    at = {d: i for i, d in enumerate(dates)}
    X, C, Q, fam = {}, {}, {}, {}            # 규칙 -> 거래일마다 R 합, 거래 수, R 제곱합 / 묶음 -> 규칙들
    for k, rs in enumerate(trades):
        rs = [x for x in rs if x["date"] in at]
        if not rs:
            continue
        m = sum(x["R_net"] for x in rs) / float(len(rs))
        X[k], C[k], Q[k] = [0.0] * n, [0.0] * n, [0.0] * n
        for x in rs:
            i, r = at[x["date"]], x["R_net"] - m
            X[k][i] += r
            C[k][i] += 1.0
            Q[k][i] += r * r
        fam.setdefault(plant_group(grid[k]), []).append(k)
    if not X:
        return None
    use, fams = sorted(X), list(fam.values())
    on = {k: [1 if c else 0 for c in C[k]] for k in use}
    days = pack([f(k) for f in (X.get, C.get, lambda k: [x * x for x in X[k]], lambda k: [x * c for x, c in zip(X[k], C[k])],
                                lambda k: [c * c for c in C[k]]) for k in use])      # 성적, 거래 수, 제곱과 곱: 한꺼번에 더할 것
    cut = int(math.floor(level * (boot + 1) - 1 + 1e-9))
    if cut < 0:
        raise LabError("다시 뽑기 %d번으로는 %g%% 수준을 낼 수 없습니다" % (boot, 100 * level))
    lengths = list(lengths or plant_lengths(n))
    if progress:
        progress("  심은 우위 시험: %s 거래일 자료 %d개씩..." % ("·".join(map(str, lengths)), reps))
    job = {"X": X, "C": C, "Q": Q, "on": on, "use": use, "fams": fams, "days": days, "n": n, "q": q, "data_q": data_q, "seed": seed,
           "edges": list(edges), "boot": boot, "cut": cut, "min_days": min_days, "z1": statistics.NormalDist().inv_cdf(1 - level),
           "train": train, "test": test, "min_trades": min_trades, "limits": {T: kernel_range(T, q) for T in lengths}}
    out, E = [], len(edges)
    for T, tot in zip(lengths, planted_samples(job, lengths, reps, min(workers, reps // 12))):
        folds = len(range(train, T, test))
        out.append({"sessions": T, "tested": round(tot[0] / float(reps), 1), "folds": folds, "single": tot[1],
                    "rows": [{"edge": e, "rw": tot[2 + j], "rw_other": tot[2 + E + j], "wf": tot[2 + 2 * E + j] if folds else None}
                             for j, e in enumerate(edges)]})
    return {"method": "planted edge on recentred trades, resampled sessions", "reps": reps, "boot": boot,
            "seed": seed, "q": q, "data_q": data_q, "level": level, "edges": list(edges), "groups": len(fams),
            "rules": len(trades), "with_trades": len(use), "base_sessions": n, "train": train, "test": test,
            "min_trades": min_trades, "lengths": out}


def planted_lines(pl):
    head = "10. 심은 우위 잡아내기 (참고)"
    if not pl:
        return [head + ": 거래일이 모자라거나 거래가 없어 시험하지 못했습니다."]
    n, es = float(pl["reps"]), pl["edges"]
    pct = lambda k: "-" if k is None else "%.0f%%" % (100 * k / n)
    L = [head + ": 평균을 0 으로 맞춘 자료에 우위를 심어 길이마다 %d번씩 다시 시험" % pl["reps"],
         "   %s %s" % (krx.pad("거래당 심은 우위", 28), " ".join("%7s" % ("없음" if not e else "%+.1fR" % e) for e in es))]
    for x in pl["lengths"]:
        for key, label in (("rw", "동시 검정"), ("wf", "워크포워드")):
            L.append("   %s %s" % (krx.pad("%d 거래일, %s" % (x["sessions"], label), 28),
                                   " ".join("%7s" % pct(r[key]) for r in x["rows"])))
    return L + ["   " + t for t in planted_text(pl)]


def planted_text(pl):
    """표 다음의 풀이 (문장 목록)."""
    n, lens, es = float(pl["reps"]), pl["lengths"], pl["edges"]
    each = lambda f: ", ".join("%d 거래일 %s" % (x["sessions"], f(x)) for x in lens)
    pct = lambda k: "%.0f%%" % (100 * k / n)
    out = ["시가 범위·손절·목표가 같은 규칙 한 묶음의 모든 거래에 같은 우위를 더했습니다. 묶음 %d개를 차례로 바꿔 가며 심었습니다. 동시 "
           "검정 (Romano-Wolf) 은 심은 규칙이 하나라도 통과한 비율이고, 워크포워드는 시험 기간 성적이 0 보다 크다고 나온 비율입니다 "
           "(고른 규칙이 심은 묶음인지는 따지지 않습니다)." % pl["groups"]]
    if not es[0]:
        out.append("'없음' 칸만 뜻이 다릅니다. 심은 것이 없는데 통과했다고 나온 (잘못된) 비율입니다.")
    show = next((i for i, e in enumerate(es) if abs(e - PLANT_SHOW) < 1e-9), None)
    if show is not None:
        out.append("거래당 %+.1fR 우위를 동시 검정이 잡아낸 비율은 %s 입니다." % (PLANT_SHOW, each(lambda x: pct(x["rows"][show]["rw"]))))

    def smallest(x):
        e = next((r["edge"] for r in x["rows"] if r["edge"] and r["rw"] >= PLANT_SHARE * n), None)
        return "%+.1fR" % e if e else "없음"
    out.append("시험한 크기 (%sR) 가운데 동시 검정이 열 번에 여덟 번 이상 잡아낸 가장 작은 것은 %s 입니다. 통과한 규칙이 없어도 이보다 "
               "작은 우위는 자료가 짧아 못 본 것일 수 있습니다." % (", ".join("%g" % e for e in es if e), each(smallest)))
    if not es[0]:
        ci = {x["sessions"]: wilson(x["rows"][0]["rw"], n) for x in lens}
        out.append("동시 검정에서 아무것도 심지 않았는데 하나라도 통과한 비율은 %s 입니다. 목표는 %g%% 이하입니다." % (
            each(lambda x: "%s (95%% 구간 %.0f ~ %.0f%%)" % ((pct(x["rows"][0]["rw"]),) + tuple(
                100 * v for v in ci[x["sessions"]]))), 100 * pl["level"]))
        high = ["%d 거래일" % T for T, (lo, hi) in ci.items() if lo > pl["level"]]
        if high:
            out.append("%s에서는 목표보다 자주 잘못 통과하니, 통과한 규칙이 나와도 그만큼 덜 믿어야 합니다." % ", ".join(high))
        unsure = ["%d 거래일" % T for T, (lo, hi) in ci.items() if lo <= pl["level"] < hi]
        if unsure:
            out.append("%s은 구간이 목표를 걸쳐, 목표를 지키는지 이 횟수로는 말할 수 없습니다." % ", ".join(unsure))
        out.append("문턱을 규칙 하나용으로 두면 이 비율은 %s 로 커집니다." % each(lambda x: pct(x["single"])))
    out.append("비율마다 되풀이 횟수 (%d번) 에서 오는 오차가 많게는 ±%.0f%%포인트 (95%%) 입니다. 자료는 모두 지금 %d 거래일에서 다시 뽑아 "
               "만든 것이라, 이 거래일들이 우연히 치우친 몫은 이 오차에 들어 있지 않습니다." % (
                   pl["reps"], 100 * 1.96 * 0.5 / math.sqrt(n), pl["base_sessions"]))
    out.append("우위가 모든 거래에서 같고 거래일끼리 독립이라고 친 값이라, 약해지거나 때에 따라 다른 실제 우위는 이보다 덜 잡힐 수 있습니다. "
               "판정 문장은 바꾸지 않습니다.")
    return out


def walk_forward(trades, dates, names, train, test, min_trades):
    """앞 train 거래일에서 평균 R_net 이 가장 큰 규칙 (min_trades 건 이상, 같으면 앞 규칙) 을 고르고 뒤 test 거래일에만 적용하기를
    test 만큼 밀며 되풀이한다. (폴드마다 고른 규칙과 성적, 시험 기간 거래만 모은 것).
    "on" 이 False 인 줄 (csvcheck.py 의 쉰 날) 은 평균에는 들어가고 건수로는 세지 않는다."""
    folds, oos = [], []
    i = train
    while i + 1 <= len(dates):
        tr_dates, te_dates = set(dates[i - train:i]), set(dates[i:i + test])
        if not te_dates:
            break
        best, best_m = None, None
        for vi in range(len(trades)):
            tr = [x for x in trades[vi] if x["date"] in tr_dates]
            if tr and sum(1 for x in tr if x.get("on", True)) >= min_trades:
                m = mean([x["R_net"] for x in tr])
                if best_m is None or m > best_m:
                    best, best_m = vi, m
        if best is None:
            folds.append({"train": [min(tr_dates), max(tr_dates)], "test": [min(te_dates), max(te_dates)], "rule": None,
                          "train_avg_R_net": None, "test_trades": 0, "test_avg_R_net": None})
        else:
            te = [x for x in trades[best] if x["date"] in te_dates]
            oos.extend(te)
            folds.append({"train": [min(tr_dates), max(tr_dates)], "test": [min(te_dates), max(te_dates)],
                          "rule": names[best], "train_avg_R_net": round(best_m, 3), "test_trades": len(te),
                          "test_avg_R_net": round(mean([x["R_net"] for x in te]), 3) if te else None})
        i += test
    return folds, oos


def experiment(sessions_by_symbol, grid, cost, train=120, test=20, min_trades=30, seed=19, planted=0, progress=None, workers=1):
    dates = sorted({d for days in sessions_by_symbol.values() for d in days})
    if len(dates) < train + test:
        raise LabError("온전한 거래일이 %d일뿐입니다. --train %d + --test %d 보다 많아야 합니다" % (len(dates), train, test))
    trades = []
    for vi, v in enumerate(grid):
        rows = []
        for sym, days in sessions_by_symbol.items():
            for d, Dd in days.items():
                t = run_rule(Dd, v, cost)
                if t:
                    rows.append(dict(t, date=d, symbol=sym))
        trades.append(rows)
    # 1. 전 기간
    table = []
    for vi, v in enumerate(grid):
        r = trades[vi]
        nets = [x["R_net"] for x in r]
        table.append({"rule": name(v), "variant": v, "trades": len(r), "avg_R": round(mean([x["R"] for x in r]), 3)
                      if r else None, "avg_R_net": round(mean(nets), 3) if r else None,
                      "win_rate": round(sum(1 for x in nets if x > 0) / float(len(nets)), 3) if r else None,
                      "p": round(one_sided_p(nets), 4)})
    adj = holm([row["p"] for row in table])
    for row, a in zip(table, adj):
        row["p_holm"] = round(a, 4)
    # 2. 워크포워드
    folds, oos = walk_forward(trades, dates, [name(v) for v in grid], train, test, min_trades)
    oos_nets = [x["R_net"] for x in oos]
    chosen = [f["train_avg_R_net"] for f in folds if f["train_avg_R_net"] is not None]
    # 3. 비용
    all_t = [x for r in trades for x in r]
    gross_profit = sum(x["R"] for x in all_t if x["R"] > 0)
    filt_on = [x["R_net"] for vi, v in enumerate(grid) if v["cost_filter"] for x in trades[vi]]
    filt_off = [x["R_net"] for vi, v in enumerate(grid) if not v["cost_filter"] for x in trades[vi]]
    names = [name(v) for v in grid]
    rw, sp, mc = block_check(trades, dates, names, romano_wolf(trades, dates, names, seed), spa(trades, dates, names, seed),
                             mcs(trades, dates, names, seed))
    costs = {"avg_R": round(mean([x["R"] for x in all_t]), 3) if all_t else None,
             "avg_R_net": round(mean([x["R_net"] for x in all_t]), 3) if all_t else None,
             "cost_share_of_gross": round(sum(x["R"] - x["R_net"] for x in all_t) / gross_profit, 3)
             if gross_profit > 0 else None,
             "filter_on_avg_R_net": round(mean(filt_on), 3) if filt_on else None, "filter_on_trades": len(filt_on),
             "filter_off_avg_R_net": round(mean(filt_off), 3) if filt_off else None, "filter_off_trades": len(filt_off)}
    res = {"dates": [dates[0], dates[-1]], "sessions": len(dates), "symbols": sorted(sessions_by_symbol),
           "rules": len(grid), "table": table, "folds": folds,
           "oos": {"trades": len(oos), "avg_R_net": round(mean(oos_nets), 3) if oos else None,
                   "ci": bootstrap(oos_nets, seed), "win_rate": round(sum(1 for x in oos_nets if x > 0) / float(len(oos)), 3)
                   if oos else None,
                   "chosen_train_avg_R_net": round(mean(chosen), 3) if chosen else None},
           "costs": costs, "pbo": pbo_cscv(trades, dates, min_trades),
           "dsr": deflated_sharpe(trades, dates, [name(v) for v in grid]),
           "rw": rw, "spa": sp, "mcs": mc,
           "haircut": haircut(trades, dates, [name(v) for v in grid]),
           "settings": {"train": train, "test": test, "min_trades": min_trades, "cost": cost}}
    if planted:
        res["planted"] = planted_edge(trades, dates, grid, train, test, min_trades, reps=planted, seed=seed, progress=progress,
                                      workers=workers)
    return res


def verdict(res):
    o = res["oos"]
    pos = sum(1 for r in res["table"] if (r["avg_R_net"] or 0) > 0)
    sig = sum(1 for r in res["table"] if r["p_holm"] < 0.05)
    if not o["trades"]:
        return "시험 기간 거래가 없습니다. 거래일이나 종목을 늘리세요."
    lo, hi = o["ci"] if o["ci"] else (None, None)
    head = "고른 규칙의 시험 기간 성적: 거래 %d건, 비용 뺀 평균 R %+.3f" % (o["trades"], o["avg_R_net"])
    if o["ci"]:
        head += " (95%% 구간 %+.3f ~ %+.3f)" % (lo, hi)
    if hi is not None and hi < 0:
        tail = "비용 뺀 기대값이 음수입니다. 이 규칙들로는 남는 게 없습니다."
    elif lo is not None and lo > 0 and sig:
        tail = "시험 기간에도 0보다 컸고 보정 뒤에도 남는 규칙이 있습니다. 그래도 한 번의 실험이니 기간과 종목을 바꿔 다시 확인하세요."
    elif lo is not None and lo > 0:
        tail = "시험 기간에는 0보다 컸지만 전 기간 보정 검정을 통과한 규칙은 없습니다. 우연일 수 있습니다."
    else:
        tail = "0과 구별되지 않습니다. 남는다고 말할 근거가 없습니다."
    traded = sum(1 for r in res["table"] if r["trades"])
    idle = res["rules"] - traded
    if idle:
        # 거래가 한 번도 없던 규칙은 양수·음수를 말할 수 없으니 분모에서 빼고 따로 적는다
        extra = (" 전 기간 거래가 난 규칙 %d개 중 비용 뺀 평균 R 이 양수인 것 %d개, 홀름 보정 뒤 유의한 것 %d개"
                 " (나머지 %d개는 거래 없음)." % (traded, pos, sig, idle))
    else:
        extra = " 전 기간 %d개 규칙 중 비용 뺀 평균 R 이 양수인 것 %d개, 홀름 보정 뒤 유의한 것 %d개." % (res["rules"], pos, sig)
    return head + ". " + tail + extra


def report(res):
    st = res["settings"]
    c = st["cost"]
    L = ["전략 검증 실험실: 시가 범위 돌파 %d가지 규칙, 종목 %d개 (%s), 온전한 거래일 %d일 (%s ~ %s)." % (
        res["rules"], len(res["symbols"]), ", ".join(res["symbols"][:8]) + (" 등" if len(res["symbols"]) > 8 else ""),
        res["sessions"], res["dates"][0], res["dates"][1]), cost_line(c), ""]
    top = sorted(res["table"], key=lambda r: -(r["avg_R_net"] if r["avg_R_net"] is not None else -9))[:8]
    L.append("1. 전 기간 (고르기 전, 참고). 비용 뺀 평균 R 상위 8개:")
    L.append("   %s %6s %9s %9s %6s %8s" % (krx.pad("규칙", 36), "거래", "비용 전 R", "비용 뒤 R", "승률", "보정 p"))
    for r in top:
        L.append("   %s %6d %+9.3f %+9.3f %5.0f%% %8.3f" % (
            krx.pad(r["rule"], 36), r["trades"], r["avg_R"] or 0, r["avg_R_net"] or 0, 100 * (r["win_rate"] or 0), r["p_holm"]))
    L.append("")
    L.append("2. 워크포워드 (앞 %d 거래일에서 고르고 뒤 %d 거래일에서 확인, %d번):" % (st["train"], st["test"], len(res["folds"])))
    for f in res["folds"]:
        if f["rule"]:
            L.append("   %s~%s 고름: %s 학습 %+.3f -> 시험 %s (%d건)" % (
                f["test"][0], f["test"][1], krx.pad(f["rule"], 36), f["train_avg_R_net"],
                ("%+.3f" % f["test_avg_R_net"]) if f["test_avg_R_net"] is not None else "-", f["test_trades"]))
        else:
            L.append("   %s~%s 고를 규칙 없음 (학습 기간 거래 %d건 미만)" % (f["test"][0], f["test"][1], st["min_trades"]))
    o = res["oos"]
    if o["chosen_train_avg_R_net"] is not None and o["avg_R_net"] is not None:
        # 차이의 원인을 단정하지 않는다: 고른 몫과 우연이 섞여 있고, 한 번의 실험으로는 나눌 수 없다
        L.append("   고를 때 평균 R %+.3f, 시험 기간 %+.3f. 고를 때 성적에는 여럿 중 가장 잘된 것을 고른 몫이 들어 있어 "
                 "판단은 시험 기간 성적으로 합니다." % (o["chosen_train_avg_R_net"], o["avg_R_net"]))
    L.append("")
    co = res["costs"]
    L.append("3. 비용: 전 거래 평균 R 비용 전 %+.3f, 비용 뒤 %+.3f%s." % (
        co["avg_R"] or 0, co["avg_R_net"] or 0,
        (", 비용이 비용 전 이익의 %.0f%% 를 가져감" % (100 * co["cost_share_of_gross"])) if co["cost_share_of_gross"] else ""))
    if co["filter_on_trades"] and co["filter_off_trades"]:
        L.append("   비용 필터를 켠 규칙 %+.3f (%d건) / 끈 규칙 %+.3f (%d건)." % (
            co["filter_on_avg_R_net"], co["filter_on_trades"], co["filter_off_avg_R_net"], co["filter_off_trades"]))
    if "pbo" in res:
        L += [""] + pbo_lines(res["pbo"])
    if "dsr" in res:
        L += [""] + dsr_lines(res["dsr"])
    if "rw" in res:
        L += [""] + rw_lines(res["rw"])
    if "spa" in res:
        L += [""] + spa_lines(res["spa"])
    if "mcs" in res:
        L += [""] + mcs_lines(res["mcs"])
    if "haircut" in res:
        L += [""] + haircut_lines(res["haircut"])
    if "planted" in res:
        L += [""] + planted_lines(res["planted"])
    # 표는 끝에 둔다: 터미널에서는 마지막 줄들이 남아 보인다
    L += ["", glance.TITLE[0]] + glance.lines(res) + ["", verdict(res), NOTE]
    return L


# ---------------------------------------------------------------- 미래 검증 (forward)

FORWARD_DIR = os.path.join("trader-kr", "forward")
JUDGE_TRADES = 200
LOCK_KEYS = ("rule", "variant", "symbols", "cost", "after", "judge_trades", "engine")
LOCK_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
OUTCOME = {"stop": "손절", "gap": "갭 손절", "target": "목표", "flat": "시간 청산"}
FORWARD_NOTE = "잠근 뒤의 성적도 한 구간의 과거입니다. 미래를 약속하지 않습니다."


def cost_of(cfg, slip_ticks):
    return {"commission_rate": float(cfg.get("commission_rate") or 0), "sell_tax_rate": float(cfg.get("sell_tax_rate") or 0),
            "slip_ticks": slip_ticks, "max_cost_to_risk": float(cfg.get("max_cost_to_risk") or 0.3)}


def engine_print():
    """체결 계산(run_rule) 원본의 지문. 잠근 뒤 계산이 바뀌면 같은 규칙이라도 결과가 달라진다."""
    src = "\n".join(line.rstrip() for line in inspect.getsource(run_rule).splitlines()).strip()
    return hashlib.sha256(src.encode("utf-8")).hexdigest()[:16]


def lock_hash(doc):
    body = json.dumps({k: doc[k] for k in LOCK_KEYS}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def find_rule(rule):
    """이름이 정확히 같은 규칙. 'ORB30 5%손절 ...' 처럼 X% 손절이면 그 X 로 규칙을 만든다."""
    m = re.search(r" ([0-9]+(?:\.[0-9]+)?)%손절", rule or "")
    for v in default_grid(float(m.group(1)) if m else None):
        if name(v) == rule:
            return v
    raise LabError('규칙 %r 이 없습니다. lab.py run 표의 이름 그대로 주세요 (예: "ORB30 저가손절 2R 거래량1.5x")' % rule)


def next_weekday(day):
    d = day + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


def forward_paths(dirname, nm):
    return os.path.join(dirname, nm + ".lock.json"), os.path.join(dirname, nm + ".json")


def forward_lock(rule, symbols, cost, now, nm, dirname=FORWARD_DIR, judge=JUDGE_TRADES):
    """규칙 하나와 종목·비용을 잠근다. 같은 이름이 있으면 덮어쓰지 않는다."""
    if not LOCK_NAME.match(nm or ""):
        raise LabError("--name 은 영문·숫자·.-_ 64자까지입니다 (받은 값 %r)" % nm)
    if not symbols:
        raise LabError("--symbols 를 주세요")
    if judge < 30:
        raise LabError("--judge-trades 는 30 이상입니다")
    v = find_rule(rule)
    path = forward_paths(dirname, nm)[0]
    doc = {"name": nm, "rule": name(v), "variant": v, "symbols": sorted(set(symbols)), "cost": cost,
           "locked_at": now.strftime("%Y-%m-%d %H:%M"), "after": now.date().isoformat(),
           "first_session": next_weekday(now.date()).isoformat(), "judge_trades": int(judge), "engine": engine_print()}
    doc["hash"] = lock_hash(doc)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except FileExistsError:
        raise LabError("%s 가 이미 있습니다. 잠근 규칙은 바꾸지 않습니다. 다른 규칙은 새 --name 으로 잠그세요" % path)
    return doc, path


def read_lock(path):
    """잠근 파일을 읽고 지문, 규칙 정의, 체결 계산이 잠근 때와 같은지 본다. 다르면 멈춘다."""
    doc = krx.read_json(path, "잠근 규칙 파일")
    if not isinstance(doc, dict) or any(k not in doc for k in LOCK_KEYS + ("name", "hash", "locked_at", "first_session")):
        raise LabError("%s 는 잠근 규칙 파일 형식이 아닙니다" % path)
    if lock_hash(doc) != doc["hash"]:
        raise LabError("%s 가 잠근 뒤 바뀌었습니다 (지문이 다릅니다). 규칙·종목·비용을 바꾸려면 새 --name 으로 다시 잠그세요" % path)
    try:
        same = find_rule(doc["rule"]) == doc["variant"]
    except LabError:
        same = False
    if not same:
        raise LabError("잠근 규칙 %r 의 정의가 지금 실험실의 규칙과 다릅니다. 새 --name 으로 다시 잠그세요" % doc["rule"])
    if doc["engine"] != engine_print():
        raise LabError("체결 계산(run_rule)이 잠근 뒤 바뀌었습니다. 같은 규칙이라도 결과가 달라지므로 새 --name 으로 다시 잠그세요")
    return doc


def pick_lock(dirname, nm):
    if nm:
        return nm
    names = sorted(f[:-len(".lock.json")] for f in os.listdir(dirname) if f.endswith(".lock.json")) \
        if os.path.isdir(dirname) else []
    if len(names) == 1:
        return names[0]
    if not names:
        raise LabError("잠근 규칙이 없습니다. 먼저 lab.py forward lock 을 돌리세요")
    raise LabError("잠근 규칙이 여럿입니다 (%s). --name 으로 고르세요" % ", ".join(names))


def forward_load(symbols, after, end, offline=None, progress=None):
    """잠근 날 뒤 ~ end 의 온전한 거래일. 못 읽은 종목은 건너뛰지 않고 errors 로 돌려준다.
    synthetic: 읽은 차트가 모두 합성 자료라고 적힌 파일에서 왔나 (하나라도 아니면 False)."""
    start = datetime.datetime.combine(after + datetime.timedelta(days=1), datetime.time(0, 0))
    stop = datetime.datetime.combine(end, datetime.time(15, 31))
    lo, hi = after.isoformat(), end.isoformat()
    by, errors, synthetic = {}, {}, True
    for i, sym in enumerate(symbols, 1):
        if progress and not offline:
            progress("  %d / %d: %s 1분봉 (캐시에 있는 구간은 건너뜀)..." % (i, len(symbols), sym))
        try:
            ch = data.load_chart(sym, start, stop, offline=offline, progress=progress)
        except data.DataError as e:
            errors[sym] = str(e)
            continue
        synthetic = synthetic and ch.get("synthetic") is True
        by[sym] = {d: Dd for d, Dd in full_sessions(ch).items() if lo < d <= hi}
    return by, errors, synthetic and bool(by)


def forward_trades(by, v, cost, after):
    """잠근 날 뒤 거래일에만 run_rule 을 그대로 적용. 시간 순 (날짜, 신호 봉, 종목)."""
    rows = []
    for sym in sorted(by):
        for d in sorted(by[sym]):
            if d <= after:
                continue                    # 잠근 날과 그 앞은 쓰지 않는다
            t = run_rule(by[sym][d], v, cost)
            if t:
                rows.append(dict(t, date=d, symbol=sym))
    rows.sort(key=lambda x: (x["date"], x["slot"], x["symbol"]))
    return rows


def forward_stats(trades, judge):
    def part(rows):
        nets = [x["R_net"] for x in rows]
        return {"trades": len(rows), "avg_R": round(mean([x["R"] for x in rows]), 3) if rows else None,
                "avg_R_net": round(mean(nets), 3) if rows else None, "ci": bootstrap(nets),
                "win_rate": round(sum(1 for x in nets if x > 0) / float(len(nets)), 3) if rows else None}
    out = part(trades)
    out["judged"] = dict(part(trades[:judge]), through=trades[judge - 1]["date"]) if len(trades) >= judge else None
    return out


def forward_verdict(st, judge):
    """('PASS' | 'FAIL' | 'WAIT', 설명). 판정은 처음 judge 건으로 한 번만 한다 (좋을 때 멈추는 착시를 막으려고)."""
    j = st["judged"]
    if j is None:
        return "WAIT", ("아직 (표본 부족): 거래 %d건 / 판정에 필요한 %d건. 이 건수 전에는 남는다고도 안 남는다고도 "
                        "말할 수 없습니다." % (st["trades"], judge))
    lo, hi = j["ci"]
    head = "처음 %d건 (%s 까지) 비용 뺀 평균 R %+.3f, 95%% 구간 %+.3f ~ %+.3f" % (j["trades"], j["through"], j["avg_R_net"], lo, hi)
    if lo > 0:
        return "PASS", "넘음: %s. 구간 아래쪽이 0보다 큽니다. 그래도 한 구간의 결과입니다." % head
    return "FAIL", "넘지 못함: %s. 잠글 때 정한 조건을 넘지 못했습니다. 이 규칙이 남는다고 말할 근거가 없습니다." % head


def forward_update(lock, now, dirname=FORWARD_DIR, offline=None, progress=None):
    after = krx.parse_day(lock["after"])
    if after is None:
        raise LabError("잠근 파일의 날짜 %r 를 읽지 못했습니다" % lock["after"])
    end = now.date() if now.time() >= datetime.time(15, 31) else now.date() - datetime.timedelta(days=1)
    syms = lock["symbols"]
    by, counts, synthetic = {}, {s: 0 for s in syms}, False
    if end > after:
        by, errors, synthetic = forward_load(syms, after, end, offline, progress)
        if errors:
            raise LabError("자료를 읽지 못한 종목이 있어 멈춥니다 (빠진 채로 성적을 내지 않습니다): %s" % "; ".join(
                "%s: %s" % (s, errors[s]) for s in sorted(errors)))
        counts = {s: len(by.get(s) or {}) for s in syms}
        empty = [s for s in syms if not counts[s]]
        if empty and max(counts.values()) > 0:
            raise LabError("잠근 뒤 거래일이 0일인 종목이 있어 멈춥니다: %s (다른 종목은 최대 %d일). 자료를 확인하세요" % (
                ", ".join(empty), max(counts.values())))
    trades = forward_trades(by, lock["variant"], lock["cost"], lock["after"])
    st = forward_stats(trades, lock["judge_trades"])
    code, text = forward_verdict(st, lock["judge_trades"])
    dates = sorted({d for days in by.values() for d in days})
    res = {"name": lock["name"], "rule": lock["rule"], "symbols": syms, "after": lock["after"],
           "locked_at": lock["locked_at"], "first_session": lock["first_session"], "hash": lock["hash"],
           "updated_at": now.strftime("%Y-%m-%d %H:%M"), "end": end.isoformat(), "sessions": counts,
           "dates": [dates[0], dates[-1]] if dates else None, "cost": lock["cost"], "judge_trades": lock["judge_trades"],
           "trades": [dict(x, R=round(x["R"], 6), R_net=round(x["R_net"], 6)) for x in trades],
           "stats": st, "verdict": code, "verdict_text": text,
           "synthetic": synthetic}          # 합성 자료 표시가 있는 파일로만 잰 결과인가 (공개용 쪽은 True 만 받는다)
    krx.write_json(forward_paths(dirname, lock["name"])[1], res)
    return res


def cost_line(c):
    return "비용: 수수료 %s, 매도세 %s, 손절·시간 청산 %d칸 밀림, 갭은 시가 체결." % (
        krx.pct_str(c["commission_rate"], 3), krx.pct_str(c["sell_tax_rate"], 2), c["slip_ticks"])


def lock_report(doc, path):
    return ["잠갔습니다: %s" % path.replace(os.sep, "/"),
            "  규칙: %s" % doc["rule"],
            "  종목 %d개: %s" % (len(doc["symbols"]), ", ".join(doc["symbols"])),
            "  " + cost_line(doc["cost"]),
            "  %s 에 잠금. 대상은 %s 뒤의 거래일만 (첫 대상 %s, 평일 기준이라 휴장이면 그다음 거래일)." % (
                doc["locked_at"], doc["after"], doc["first_session"]),
            "  판정 (지금 정함): 처음 %d건의 비용 뺀 평균 R 95%% 구간 아래쪽이 0보다 크면 넘음, 아니면 넘지 못함. "
            "판정은 한 번만 합니다." % doc["judge_trades"],
            "  이 파일은 고치지 않습니다. 고치면 update 가 멈춥니다. 다른 규칙은 새 --name 으로 잠그세요.",
            "장 마감 뒤 (매주 한 번이면 충분): python trader-kr-lab/lab.py forward update --name %s" % doc["name"]]


def forward_report(res):
    L = ["미래 검증: %s (잠금 %s, %s 에 잠금, %s 뒤 거래일만)" % (res["rule"], res["name"], res["locked_at"], res["after"]),
         cost_line(res["cost"])]
    if not res["dates"]:
        L.append("아직 잠근 날 뒤에 장이 끝난 온전한 거래일이 없습니다. 첫 대상은 %s (평일 기준), 그날 장 마감 뒤에 update 하세요."
                 % res["first_session"])
    else:
        L.append("거래일 %s ~ %s. 종목별: %s" % (res["dates"][0], res["dates"][1], ", ".join(
            "%s %d일" % (s, n) for s, n in sorted(res["sessions"].items()))))
    st = res["stats"]
    if st["trades"]:
        L.append("거래 %d건, 비용 뺀 평균 R %+.3f%s, 승률 %.0f%%, 비용 전 평균 R %+.3f." % (
            st["trades"], st["avg_R_net"], (" (95%% 구간 %+.3f ~ %+.3f)" % tuple(st["ci"])) if st["ci"] else "",
            100 * st["win_rate"], st["avg_R"]))
        L.append("최근 거래:")
        for x in res["trades"][-5:]:
            end = datetime.datetime(2000, 1, 1, 9, 0) + datetime.timedelta(minutes=5 * (x["slot"] + 1))
            L.append("   %s %s %s 진입 %s -> %s %s, 비용 뺀 R %+.2f" % (
                x["date"], x["symbol"], krx.hm(end.time()), p(x["entry"]), p(x["exit"]),
                OUTCOME.get(x["outcome"], x["outcome"]), x["R_net"]))
    else:
        L.append("거래 0건.")
    L += ["", "판정: " + res["verdict_text"], FORWARD_NOTE]
    return L


def forward_main(a, parser):
    try:
        now = krx.parse_now(a.now)
        if a.fcmd == "lock":
            cfg = krx.read_config(a.config)
            syms = [krx.norm_symbol(s) for s in (a.symbols or "").split(",") if s.strip()]
            doc, path = forward_lock(a.rule, syms, cost_of(cfg, a.slip_ticks), now, a.name, a.dir, a.judge_trades)
            print(json.dumps(doc, ensure_ascii=False, indent=2) if a.json else "\n".join(lock_report(doc, path)))
        elif a.fcmd == "update":
            nm = pick_lock(a.dir, a.name)
            lock = read_lock(forward_paths(a.dir, nm)[0])
            progress = None if a.json else (lambda m: print(m, file=sys.stderr))
            res = forward_update(lock, now, a.dir, a.offline, progress)
            if a.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print("\n".join(forward_report(res)))
                print("%s 에 썼습니다." % forward_paths(a.dir, nm)[1].replace(os.sep, "/"))
        else:
            parser.print_help()
            return 1
        if not a.json:
            print("교육과 도구일 뿐 투자 권유가 아닙니다 (not financial advice).")
        return 0
    except (LabError, krx.KrxError, data.DataError, toss.TossError) as e:
        print("lab.py: %s" % e, file=sys.stderr)
        return 1


def top_symbols(n, now):
    """KRX 거래대금 상위 n 보통주 (토스 종목 정보로 걸러냄)."""
    key = krxdata.api_key()
    if not key:
        raise LabError("--top 은 KRX Open API 키가 필요합니다 (python krcommon/keys.py krx). 아니면 --symbols 로 고르세요")
    day = now.date() - datetime.timedelta(days=1)
    table = {}
    for _ in range(10):
        if day.weekday() < 5 and krxdata.published(day, now):
            table = krxdata.day_table(day, key)
            if table:
                break
        day -= datetime.timedelta(days=1)
    ranked = sorted(table.values(), key=lambda r: -(r.get("value") or 0))[:n * 3]
    info = {s["symbol"]: s for s in data.client().stocks([r["symbol"] for r in ranked])}
    keep = [r["symbol"] for r in ranked if (info.get(r["symbol"]) or {}).get("securityType") == "STOCK"
            and (info.get(r["symbol"]) or {}).get("isCommonShare") is not False]
    return keep[:n], day


def main(argv=None):
    krx.utf8_stdio()
    ap = argparse.ArgumentParser(description="전략 검증 실험실 (trader-kr-lab).")
    sub = ap.add_subparsers(dest="cmd")
    q = sub.add_parser("run", help="규칙들을 앞에서 고르고 뒤에서 확인")
    q.add_argument("--symbols", help="005930,000660 처럼 쉼표로")
    q.add_argument("--top", type=int, help="KRX 거래대금 상위 N 보통주 (KRX 키 필요)")
    q.add_argument("--sessions", type=int, default=250, help="온전한 거래일 수 (기본 250)")
    q.add_argument("--train", type=int, default=120)
    q.add_argument("--test", type=int, default=20)
    q.add_argument("--min-trades", type=int, default=30, help="학습 기간에 고를 수 있는 최소 거래 수")
    q.add_argument("--slip-ticks", type=int, default=1, help="손절·시간 청산 때 밀리는 호가 칸 (기본 1)")
    q.add_argument("--stop-pct", type=float, help="진입가 아래 X%% 손절 규칙도 시험 (설정 stop_rule 이 pct:X 면 자동)")
    q.add_argument("--planted", nargs="?", type=int, const=PLANT_REPS, default=0, metavar="N",
                   help="우위를 심은 자료로도 시험해 잡아내는 비율을 낸다 (길이마다 N번, 기본 %d)" % PLANT_REPS)
    q.add_argument("--config", default="trader-kr/config.json")
    q.add_argument("--offline", metavar="DIR", help="저장된 1분봉 파일 폴더")
    q.add_argument("--now")
    q.add_argument("--json", action="store_true")
    q.add_argument("--write", nargs="?", const="trader-kr/lab.json", metavar="PATH")
    f = sub.add_parser("forward", help="규칙 하나를 잠그고 잠근 날 뒤 거래일에만 적용 (미래 검증)")
    fs = f.add_subparsers(dest="fcmd")
    fl = fs.add_parser("lock", help="규칙·종목·비용을 잠근다 (덮어쓰지 않음)")
    fl.add_argument("--rule", required=True, help='lab.py run 표의 이름 그대로 (예: "ORB30 저가손절 2R 거래량1.5x")')
    fl.add_argument("--symbols", required=True, help="005930,000660 처럼 쉼표로")
    fl.add_argument("--name", default="forward", help="잠금 이름 (파일 이름, 기본 forward)")
    fl.add_argument("--slip-ticks", type=int, default=1, help="손절·시간 청산 때 밀리는 호가 칸 (기본 1)")
    fl.add_argument("--judge-trades", type=int, default=JUDGE_TRADES, help="판정에 쓸 처음 거래 수 (기본 200)")
    fl.add_argument("--config", default="trader-kr/config.json")
    fu = fs.add_parser("update", help="잠근 날 뒤 거래일의 성적을 다시 잰다")
    fu.add_argument("--name", help="잠금 이름 (하나뿐이면 생략)")
    fu.add_argument("--offline", metavar="DIR", help="저장된 1분봉 파일 폴더")
    for x in (fl, fu):
        x.add_argument("--dir", default=FORWARD_DIR, help="잠금·결과 폴더 (기본 trader-kr/forward)")
        x.add_argument("--now")
        x.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1
    if a.cmd == "forward":
        return forward_main(a, f)
    try:
        now = krx.parse_now(a.now)
        cfg = krx.read_config(a.config)
        if a.symbols:
            syms = [krx.norm_symbol(s) for s in a.symbols.split(",") if s.strip()]
        elif a.top:
            syms, _ = top_symbols(a.top, now)
        else:
            raise LabError("--symbols 나 --top 을 주세요")
        if a.train < 20 or a.test < 5:
            raise LabError("--train 은 20 이상, --test 는 5 이상입니다")
        stop_pct = a.stop_pct
        rule = str(cfg.get("stop_rule") or "").strip().lower()
        if stop_pct is None and rule.startswith("pct:"):
            try:
                stop_pct = float(rule[4:])
            except ValueError:
                raise LabError("설정 stop_rule %r 를 읽지 못했습니다 (예: pct:5)" % cfg.get("stop_rule"))
        if stop_pct is not None and not 0 < stop_pct < 30:
            raise LabError("--stop-pct 는 0 과 30 사이입니다")
        grid = default_grid(stop_pct)
        groups = len({plant_group(v) for v in grid})
        if a.planted and a.planted < groups:
            raise LabError("--planted 는 %d 이상입니다 (규칙 묶음 %d개에 한 번씩은 심어야 합니다)" % (groups, groups))
        progress = None if a.json else (lambda m: print(m, file=sys.stderr))
        if progress:
            progress("1분봉을 모읍니다: %d종목, 거래일 %d일..." % (len(syms), a.sessions))
        end = now.date() if now.time() >= datetime.time(15, 31) else now.date() - datetime.timedelta(days=1)
        by = load(syms, end, a.sessions, a.offline, progress)
        if not by:
            raise LabError("자료를 받은 종목이 없습니다")
        cost = cost_of(cfg, a.slip_ticks)
        if stop_pct and progress:
            progress("진입가 아래 %g%% 손절 규칙 32개를 더해 80개 규칙을 시험합니다." % stop_pct)
        res = experiment(by, grid, cost, a.train, a.test, a.min_trades, planted=a.planted, progress=progress,
                         workers=spare_cores())
        res["verdict"] = verdict(res)
        # 과최적화 확률 풀이 (숫자 줄 다음): 그림 화면은 이 글을 파일 그대로 옮긴다
        res["pbo_text"] = " ".join(x.strip() for x in pbo_lines(res["pbo"])[1:]) if res.get("pbo") else None
        res["dsr_text"] = " ".join(x.strip() for x in dsr_lines(res["dsr"])[1:]) if res.get("dsr") else None
        res["rw_text"] = " ".join(x.strip() for x in rw_lines(res["rw"])[1:]) if res.get("rw") else None
        res["spa_text"] = " ".join(x.strip() for x in spa_lines(res["spa"])[1:]) if res.get("spa") else None
        res["mcs_text"] = " ".join(x.strip() for x in mcs_lines(res["mcs"])[1:]) if res.get("mcs") else None
        res["haircut_text"] = " ".join(x.strip() for x in haircut_lines(res["haircut"])[1:]) if res.get("haircut") else None
        if a.planted:
            res["planted_text"] = " ".join(planted_text(res["planted"])) if res.get("planted") else None
        if a.write:
            krx.write_json(a.write, res)
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print("\n".join(report(res)))
            if a.write:
                print("%s 에 썼습니다." % a.write)
            print("교육과 도구일 뿐 투자 권유가 아닙니다 (not financial advice).")
        return 0
    except (LabError, krx.KrxError, data.DataError, toss.TossError, krxdata.KrxDataError) as e:
        print("lab.py: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
