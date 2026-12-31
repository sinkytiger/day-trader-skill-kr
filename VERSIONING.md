# 버전 약속 (초안)

> 초안이다. 1.0.0 을 낼 때부터 지킨다. 그 전(0.x)에는 작은 판에서도 이름이나 형식이 바뀔 수 있고, 바뀌면
> [CHANGELOG.md](CHANGELOG.md) 에 적는다.

목적은 하나다. **1.x 안에서는 업데이트해도 쓰던 설정, 기록, 명령이 그대로 돌아간다.**

In English: a draft of what will stay the same through every 1.x release: setting names, skill names, commands and their
options, where your keys live, the files you build up yourself (journal, holdings, alerts, theses, watchlist, forward-test
locks), the CSV format, and the top-level names in `lab.json` and `csvcheck.py --json`. It takes effect at 1.0.0.

## 번호 올리는 법

| 올리는 자리 | 언제 |
| --- | --- |
| 첫째 (1.4.2 -> 2.0.0) | 아래 "유지하는 것" 에서 이름을 빼거나, 바꾸거나, 뜻을 바꿀 때 |
| 둘째 (1.4.2 -> 1.5.0) | 스킬, 명령, 설정 항목을 더할 때. 계산 방법을 바꿀 때 |
| 셋째 (1.4.2 -> 1.4.3) | 오류나 설명을 고칠 때. 세율이나 호가 단위 같은 국내 규칙이 바뀌어 맞출 때. 단, 잠근 전진 시험이 멈추는 고침은 둘째 자리를 올린다 |

오류를 고치거나 국내 규칙을 맞추면 셋째 자리만 올려도 숫자가 달라질 수 있다. 그런 판에는 변경 기록에 "숫자 달라짐" 이라고
적는다.

## 유지하는 것

### 1. 설정 (`trader-kr/config.json`)

항목의 이름, 단위, 뜻을 바꾸지 않는다. `budget` 만 직접 넣고, 나머지는 파일에 없으면 기본값으로 돈다. 새 항목이 생겨도 옛
설정 파일을 고칠 필요가 없다.

| 항목 | 단위와 뜻 |
| --- | --- |
| `budget` | 원. 단타에 쓸 돈. 기본값이 없다 |
| `cash_buffer_pct` | %. 남겨 둘 현금 |
| `max_position_pct` | %. 한 종목에 넣는 최대 비율 |
| `max_order_krw`, `min_order_krw` | 원. 주문 하나의 최대, 최소 금액 |
| `max_loss_per_trade_krw` | 원. 손절했을 때 한 거래에서 잃는 최대 금액 (비용 포함) |
| `max_daily_loss_krw` | 원. 오늘 진입한 거래들이 모두 손절됐을 때의 손실 합. `/trader-kr-broker` 로 보낸 주문만 센다 |
| `max_trades_per_day`, `max_orders_per_day` | 건. 하루 최대 진입 수, 하루 최대 주문 수. 위와 같이 `/trader-kr-broker` 로 보낸 것만 센다 |
| `min_reward_risk` | 배. 비용을 뺀 손익비의 최솟값 |
| `max_cost_to_risk` | 비율 (0.3 = 30%). 손절 때 비용과 밀림이 주당 위험에서 차지하는 최대 몫 |
| `commission_rate`, `sell_tax_rate` | 비율 (0.002 = 0.20%). 수수료, 매도 거래세 |
| `no_entries_before`, `no_entries_after`, `flat_by` | 한국 시각 `"HH:MM"`. 진입 시작, 진입 끝, 정리 시각. 장 시간이 다른 날에는 진입 시작은 개장에, 진입 끝과 정리 시각은 접속매매가 끝나는 때에 맞춰 옮긴다. 늦게 열고 제때 닫는 날에는 진입 시작만 밀린다 |
| `stop_rule` | 글자. 기본 손절 규칙: `or-mid`, `or-low`, `price:X`, `pct:X` (진입가 X% 아래), `atr:K`. 비우면 시가 범위 돌파는 범위의 중간값을 쓰고, 다른 셋업은 `--stop` 을 줘야 한다. 실험실과 일지는 `pct:X` 만 읽는다 |
| `blocked` | 종목코드 목록. 사지 않을 종목 |
| `require_stop`, `require_market_status` | true/false. 손절이 없거나 종목 상태를 모르면 막는다 |
| `allow_preferred`, `allow_etf`, `allow_margin`, `allow_short` | true/false. 우선주, ETF, 미수, 공매도 막기를 푼다 |
| `use_book_slippage` | true/false. 호가창으로 손절 밀림을 어림한다 |
| `send_orders` | true/false. 모의투자 매수 주문을 보낸다. 기본은 false. 이미 산 것을 파는 `broker.py watch` 와 `flatten` 은 이 값과 상관없이 돈다 |

기본값은 바뀔 수 있다. 바뀌면 변경 기록에 "할 일" 로 적는다.

### 2. 스킬과 에이전트 이름

- 오늘 장: `/trader-kr-today`, `/trader-kr-scanner`, `/trader-kr-entry`, `/trader-kr-exit`, `/trader-kr-timemachine`,
  `/trader-kr-budget`, `/trader-kr-risk`, `/trader-kr-broker`, `/trader-kr-journal`
- 검증과 장기: `/trader-kr-lab`, `/trader-kr-invest`, `/trader-kr-masters`
- 알림과 자료: `/trader-kr-news`, `/trader-kr-insider`, `/trader-kr-earnings`, `/trader-kr-alerts`, `/trader-kr-notes`
- 에이전트: `trader-kr-analyst`

### 3. 명령

스크립트의 위치와 이름, 하위 명령, `--선택` 이름, 순서로 주는 값, 정해진 것 중에서 고르는 값을 유지한다. 전체 목록은
[tests/promise/names.json](tests/promise/names.json) 의 `commands` 에 있다. 글자로 적는 값 (`--stop`, `--target`,
`--unit`, `--impact`, `--conviction`) 의 형식도 유지하지만 그 목록에는 없다. 선택의 기본값은 바뀔 수 있고, 바뀌면 변경 기록에
적는다.

공개 쪽을 만드는 것 (`htmlreport.py site`, `csvpage.py`, `webcheck.py`, `docs/make_demo_gif.py`) 은 뺀다.

### 4. 직접 쌓은 기록과 키

1.x 의 어느 판에서 만든 파일이든 그 뒤의 1.x 가 읽는다. 잠근 전진 시험만 예외가 있다 (아래).

| 파일 | 무엇 |
| --- | --- |
| `trader-kr/journal.jsonl` | 거래 일지 |
| `trader-kr/portfolio.json` | 현금과 보유 종목 |
| `trader-kr/alerts.json` | 알림 규칙 |
| `trader-kr/thesis/<종목>.json` | 투자 논지 |
| `trader-kr/notes/us-watchlist.json` | 미국 관심 종목 |
| `trader-kr/forward/<이름>.lock.json`, `trader-kr/forward/value/<이름>.lock.json` | 잠근 전진 시험 |

키를 두는 곳도 그대로 둔다: `~/.tossinvest/credentials.json`, `~/.krx/api_key`, `~/.dart/api_key`, `~/.kis/credentials.json`,
`~/.telegram/bot.json`. 환경변수로 줄 때의 이름도 같다: `TOSS_CLIENT_ID`, `TOSS_CLIENT_SECRET`, `TOSS_CREDENTIALS`,
`KRX_API_KEY`, `DART_API_KEY`, `KIS_APP_KEY`, `KIS_APP_SECRET`, `KIS_ACCOUNT`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

### 5. CSV 검정에 넣는 파일

`csvcheck.py` 와 [브라우저 쪽](https://sinkytiger.github.io/day-trader-skill-kr/csv.html)이 받는 형식이다. 첫 줄은 이름,
첫 칸은 날짜, 나머지 칸은 규칙마다 비용을 뺀 수익률이고 0.01 이 1% 다.

### 6. 실험실 결과의 이름

`trader-kr/lab.json` 과 `csvcheck.py --json` 의 맨 위 항목 이름은 빼지 않고 더하기만 한다. 조건이 맞아야 나오는 항목은
없을 수 있다 (예: `lab.json` 의 `planted` 는 `--planted` 를 준 때만, CSV 검정의 `one` 은 규칙이 하나일 때만). 그 안쪽 항목은
약속하지 않는다.

### 7. 하지 않는 것

- 실전 계좌로 주문을 보내는 코드를 넣지 않는다. 주문은 모의투자 계좌로만 나간다.
- 매수는 세 겹 승인을 모두 거친 뒤에만 나간다. 목표가, 손절가, 정리 시각의 매도는 그 매수 승인에 들어 있다 (손절과
  정리는 `broker.py watch` 가 도는 동안만 나간다). `flatten` 은 따로 답을 받는다.
- 무엇을 사거나 팔라고 추천하지 않는다. 진입 타이머의 "신호" 는 사용자가 고른 규칙에 맞았다는 표시다. 계산은 파이썬이 하고
  Claude 는 결정하지 않는다.

## 잠근 전진 시험

규칙 정의나 계산 함수가 잠근 때와 다르면 채점이 일부러 멈춘다. 중간에 계산이 바뀐 성적은 믿을 수 없기 때문이다. 그래서
1.x 에서는 이 계산을 되도록 고치지 않는다. 오류라서 꼭 고쳐야 하면 둘째 자리를 올리고 변경 기록 맨 앞에 "할 일" 로 적는다.
그때는 새 이름으로 다시 잠가야 하고, 그 전 성적은 이어지지 않는다.

멈추지 않는데 숫자가 달라지는 경우도 있다. 단타 실험실은 체결 계산 함수 하나만 견주기 때문에, 그 함수가 쓰는 호가 단위표나
정리 시각이 바뀌면 멈추지 않고 잠근 뒤의 거래를 모두 새 값으로 다시 채점한다. 이미 본 성적과 판정이 달라질 수 있다. 가치 규칙도
자료를 읽는 부분과 판정 보정은 견주지 않는다. 그런 것을 바꾼 판에는 "숫자 달라짐" 에 전진 시험도 적는다.

## 약속하지 않는 것

- **화면의 문장과 모양.** 출력 문장, 표, 그림 화면은 언제든 다듬을 수 있다. 값을 읽는 스크립트를
  만든다면 6번의 두 가지를 쓴다. 다른 `--json` 출력의 이름은 바뀔 수 있다.
- **그날 쓰는 파일.** `plan.json`, `orders.json`, `entry.json`, `watchlist.json`, `timemachine.json`, `today.json`, `today/`.
  업데이트한 날에는 새로 만든다.
- **다시 만들 수 있는 결과.** `universe.json`, 전진 시험의 채점 결과, `notes/` 의 결과, `*.html`. 명령을 다시 돌리면 나온다.
- **프로그램이 스스로 적는 파일.** `state/` 에는 모의투자로 산 주식의 손절가, 오늘 보낸 주문, 이미 알린 공시가 들어 있다. 지우지
  않는다. 모의투자로 산 주식이 남아 있으면 정리한 뒤에 업데이트한다. `cache/` 도 그대로 둔다. 다시 받는 데 오래 걸리고,
  오래된 1분봉은 다시 받지 못할 수 있다.
- **계산 결과의 숫자.** 오류를 고치거나 더 나은 방법으로 바꾸면 달라진다. 변경 기록에 "숫자 달라짐" 으로 적는다.
- **`krcommon/` 안의 파이썬 함수.** 이 저장소 안에서만 쓴다. 직접 돌리는 명령 (`demo.py`, `doctor.py`, `keys.py`,
  `htmlreport.py`) 은 3번에 든다.
- **밖의 서비스.** 토스증권, KRX, DART, 한국투자증권의 API 가 바뀌면 그에 맞춰 고친다. 그동안 안 되는 기능이 있을 수 있다.

## 이름을 빼야 할 때

1. 둘째 자리를 올린 판에서 새 이름을 더하고, 옛 이름도 그대로 받는다. 옛 이름을 쓰면 곧 빠진다고 알려 준다.
2. 다음 첫째 자리에서 옛 이름을 뺀다. 무엇을 어떻게 고칠지 변경 기록에 "할 일" 로 적는다.

## 파이썬

3.8 이상에서 돈다. 지원하는 가장 낮은 버전을 올려야 하면 둘째 자리를 올리고, 그 전 판의 변경 기록에서 미리 알린다.

## 어떻게 지키나

푸시마다 도는 시험이 지킨다 (`tests/test_promise.py`, 결과 이름은 `test_demo.py` 와 `test_csvcheck.py`).

- 이름은 [tests/promise/names.json](tests/promise/names.json) 과 견준다. 하나라도 빠지면 실패한다.
- 기록은 0.26.0 때의 견본 파일을 지금 코드로 연다. 미국 관심 종목은 항목 이름만 본다.
- 단타 실험실은 견본 규칙을 합성 자료로 다시 채점해 거래 수와 평균이 그대로인지 보고, 호가 단위표와 시각 상수도 견준다.

단위와 뜻이 그대로인지는 시험이 다 잡지 못한다. 바꿀 때 사람이 본다.
