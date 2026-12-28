"""시험과 데모용 합성 1분봉. 실제 시세가 아니다 (토스증권 자료는 공유할 수 없어서 만든다).

make_history() 는 합성 종목 SYN001 의 62 거래일 1분봉을 만든다. 마지막 날
(2026-10-28, 수) 은 정해진 모양이다:
  09:00~09:15 시가 범위: 고가 30,300, 저가 29,900
  09:15~10:10 범위 안에서 움직임 (종가 30,000 ~ 30,250)
  10:10~10:15 5분봉이 30,450 에 끝나 범위 고가를 넘음 -> 10:15 신호, 30,450
그 앞 61 거래일은 시드 고정 무작위 걸음이다. 호가 단위(50원)를 지킨다.
거래일은 평일에서 2026년 KRX 휴장일 (HOLIDAYS) 을 뺀 날이다.
"""

import datetime
import random

from krcommon import krx

SYMBOL = "SYN001"
PLAN_DAY = datetime.date(2026, 10, 28)
TICK = 50
# 합성 달력에서 빼는 2026년 KRX 휴장일 (6~10월만). 2026-12-10 에 휴장일 정리 사이트와 기사로 확인했다: 8/17, 추석,
# 한글날은 여러 곳이 같고, 6/3·7/17 은 기사 한 곳, 10/5 는 한 곳이 다르게 적었다. 거래소 공지 원문은 대조하지 않았다.
# 합성 자료의 날짜일 뿐이고, 실제 장 운영은 토스증권 장 정보로 본다.
HOLIDAYS = frozenset(datetime.date(2026, m, d) for m, d in (
    (6, 3),      # 지방선거
    (7, 17),     # 제헌절
    (8, 17),     # 광복절 대체공휴일
    (9, 24), (9, 25),   # 추석
    (10, 5),     # 개천절 대체공휴일
    (10, 9),     # 한글날
))


def business_days(end, n):
    """end 까지 (포함) 거래일 n 개: 평일에서 HOLIDAYS 를 뺀다."""
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d)
        d -= datetime.timedelta(days=1)
    return sorted(out)


def _tick(x):
    return int(round(x / TICK)) * TICK


def _bar(day, minute, o, h, l, c, v):
    start = datetime.datetime.combine(day, datetime.time(9, 0)) + datetime.timedelta(minutes=minute)
    return {"t": krx.ts_of(start), "o": float(o), "h": float(max(h, o, c)), "l": float(min(l, o, c)), "c": float(c),
            "v": float(v)}


def random_day(day, start_price, rng, vol=0.0011):
    """09:00~15:30 1분봉 390개: 접속매매 380개, 15:20~15:28 거래 없음, 15:29 종가 단일가."""
    out = []
    px = _tick(start_price)
    for m in range(380):
        o = px
        c = _tick(o * (1 + rng.gauss(0, vol)))
        c = min(max(c, 26000), 36000)
        h = max(o, c) + TICK * rng.choice((0, 0, 1))
        l = min(o, c) - TICK * rng.choice((0, 0, 1))
        # 거래량: 첫 1분은 동시호가 몫으로 크게, 나머지는 많이 움직인 봉일수록 많이 거래된다.
        # 난수를 뽑는 차례는 예전과 같아서 (첫 봉은 뽑지 않음) 가격 경로가 바뀌지 않는다.
        if m == 0:
            v = 20000
        else:
            v = rng.randint(1000, 6000) * (1 + 3.0 * abs(c - o) / (o * vol))
        out.append(_bar(day, m, o, h, l, c, int(v)))
        px = c
    for m in range(380, 389):
        out.append(_bar(day, m, px, px, px, px, 0))
    close = _tick(px * (1 + rng.gauss(0, 0.001)))
    out.append(_bar(day, 389, close, close, close, close, 40000))
    return out, close


def plan_day(day, prev_close):
    """정해진 모양의 계획일."""
    out = []
    path = [30000, 30100, 30200, 30300, 30250, 30150, 30050, 29950, 29900, 30000, 30100, 30150, 30200, 30150, 30100]
    prev = prev_close
    for m, c in enumerate(path):          # 09:00 ~ 09:14
        o = prev if m else 30000
        h = max(o, c)
        l = min(o, c)
        out.append(_bar(day, m, o, h, l, c, 60000 if m == 0 else 3000))
        prev = c
    mid = [30000, 30050, 30100, 30150, 30200, 30250, 30200, 30150, 30100, 30050, 30000, 30050, 30100]
    for m in range(15, 70):               # 09:15 ~ 10:09
        c = mid[(m - 15) % len(mid)]
        out.append(_bar(day, m, prev, max(prev, c), min(prev, c), c, 2500))
        prev = c
    for m, c in zip(range(70, 75), (30150, 30250, 30300, 30400, 30450)):   # 10:10 ~ 10:14
        out.append(_bar(day, m, prev, max(prev, c), min(prev, c), c, 5000))
        prev = c
    rest, _ = random_day(day, prev, random.Random(7))
    out.extend(rest[75:])                 # 10:15 이후는 무작위 걸음
    return out


def make_history(sessions=61, seed=11):
    rng = random.Random(seed)
    days = business_days(PLAN_DAY, sessions + 1)
    bars, px = [], 30000
    for d in days[:-1]:
        b, px = random_day(d, _tick(px * (1 + rng.gauss(0, 0.004))), rng)
        bars.extend(b)
    bars.extend(plan_day(days[-1], px))
    bars.sort(key=lambda x: x["t"])
    return {"symbol": SYMBOL, "name": "합성종목", "interval": "1m", "source": "synthetic", "bars": bars}


def flat_day(day=PLAN_DAY, price=30000):
    """범위를 한 번도 넘지 않는 날 (만료 시험용)."""
    out = []
    for m in range(390):
        c = price + (TICK if m % 2 else 0)
        out.append(_bar(day, m, price, c, price, c, 60000 if m == 0 else 1000))
    return {"symbol": SYMBOL, "interval": "1m", "source": "synthetic", "bars": out}


def rule_returns(rules=12, sessions=250, seed=19):
    """본인 백테스트 CSV 검정 (trader-kr-lab/csvcheck.py) 의 예시 파일: 우위가 없는 규칙들의 하루 수익률.
    날마다 공통 몫 0.6 과 규칙마다 따로인 몫 0.8 을 섞은 정규 난수 x 1% 라 참 평균은 모두 0 이고, 규칙끼리 참 상관은 0.36 이다.
    날짜는 PLAN_DAY 까지의 평일에서 HOLIDAYS 를 뺀 날 (business_days). 한 줄은 [날짜, 값...]."""
    rng = random.Random(seed)
    out = [["date"] + ["rule_%02d" % (i + 1) for i in range(rules)]]
    for d in business_days(PLAN_DAY, sessions):
        common = rng.gauss(0, 1)
        out.append([d.isoformat()] + ["%.4f" % (0.01 * (0.6 * common + 0.8 * rng.gauss(0, 1))) for _ in range(rules)])
    return out
