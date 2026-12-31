# day-trader-skill-kr

[![tests](https://github.com/sinkytiger/day-trader-skill-kr/actions/workflows/tests.yml/badge.svg)](https://github.com/sinkytiger/day-trader-skill-kr/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-1F6B4A.svg)](LICENSE)

**한국어** | [English](README.en.md)

국내 주식(코스피·코스닥) 단타 한 건을 사기 전에 숫자로 따져 보는 Claude Code 스킬 17종이다. Claude 에게 "오늘 장 봐
줘" 라고 하면 차트에서 신호를 찾고, 손절가와 목표가를 먼저 정하고, 남은 장을 10,000번 다시 돌려 보고, 최대 손실에
맞춰 수량을 정하고, 한도를 넘는 거래는 BLOCK 한다. 계산은 파이썬이 하고 Claude 는 결정하지 않는다. 주문은
한국투자증권 모의투자 계좌로만 내고, 사는 주문마다 세 겹 승인을 받는다. 파이썬 표준 라이브러리만 써서 따로 설치할 패키지가 없다.

![키 없이 도는 데모: 합성 종목 3개로 8단계와 한 번에 보기를 돌린 실제 출력](docs/demo.ko.gif)

**키 없이 돌려 보기.** 합성 종목 3개로 돌고, 네트워크와 키를 쓰지 않고, 30초쯤이면 끝난다 (코어가 적은 컴퓨터는 1분쯤).

```bash
git clone https://github.com/sinkytiger/day-trader-skill-kr.git && cd day-trader-skill-kr && python krcommon/demo.py
```

설치 없이 브라우저에서 해 보려면 아래 단추를 누른다. GitHub 계정으로 열리고, 열리면 데모가 저절로 돈다. 개인 계정은
매달 주어지는 무료 사용량 안에서 쓸 수 있다.

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/sinkytiger/day-trader-skill-kr?quickstart=1)

**설치 없이 결과 화면만 보기.** 데모가 만든 그림 화면을 [sinkytiger.github.io/day-trader-skill-kr](https://sinkytiger.github.io/day-trader-skill-kr/) 에서 바로 볼 수
있다 (8단계 결과, 오늘 장 한 번에 보기, 실험실·미래 검증 세 쪽과 아래의 CSV 검정). 합성 종목 3개로 만든 화면이고, main 에 커밋이 올라올 때마다 GitHub Actions 가 다시 만든다.
영어판은 [/en/](https://sinkytiger.github.io/day-trader-skill-kr/en/) 에 있다.

**본인 백테스트 CSV 넣어 보기.** 규칙을 여러 개 시험해 가장 좋은 것을 골랐다면, 그 성적이 운으로도 나올 만한지 본다. 첫 칸은 날짜,
나머지 칸은 규칙마다 비용을 뺀 하루 수익률인 CSV 한 장이면 된다. 국내 주식이 아니어도 되고, 키가 필요 없고, 스크립트는 네트워크를
쓰지 않는다.

설치 없이 하려면 **[내 CSV 검정하기](https://sinkytiger.github.io/day-trader-skill-kr/csv.html)** 에서 파일을 고른다. 같은 파이썬 코드가 브라우저 안에서 돌고, 파일은
기기 밖으로 나가지 않는다 (처음 돌릴 때 파이썬 실행 도구 Pyodide 를 cdn.jsdelivr.net 에서 6MB쯤 받는다). 명령으로 하려면:

```bash
python trader-kr-lab/csvcheck.py 내파일.csv
```

내파일.csv 자리에 `trader-kr-lab/example-returns.csv` 를 넣으면 참 평균이 모두 0 인 합성 규칙 12개를 시험한다. 가장 좋은 규칙의 연 샤프가
1.80 인데도 답은 "운과 구별되지 않습니다" 다 (아래는 출력의 일부).

```text
   규칙          하루 평균   연 샤프     성적 난 날    보정 p
   rule_05         +0.106%     +1.80            249     0.433
   Romano-Wolf           12개를 함께 검정해도 통과하는 규칙이 있나  없음                 가장 큰 t +1.75, 문턱 +2.60
   Harvey-Liu 샤프 깎기  시험 횟수를 감안하면 샤프가 얼마나 깎이나  92% 깎임             연 +1.80 -> +0.15 (홀름)
판정: 운과 구별되지 않습니다. 남는다고 말할 근거가 없습니다. 우위가 없다는 뜻은 아닙니다. 이 길이로는 연 샤프 3.4 인 우위도 열 번에 두 번쯤 놓치고, 더 작으면 더 자주 놓칩니다.
```

파일 형식과 선택 사항은 [trader-kr-lab/SKILL.md](trader-kr-lab/SKILL.md) 의 "본인 백테스트 CSV" 에 있다.

**Claude Code 에 설치.**

```
/plugin marketplace add sinkytiger/day-trader-skill-kr
/plugin install day-trader-skill-kr@day-trader-skill-kr
```

**남는 규칙이 없으면 없다고 말한다.** 단타 실험실은 규칙을 앞 거래일에서 고르고 뒤 거래일에서 확인해, 비용을 내고도
남는지만 본다. 2010년부터의 KRX 일별 자료(상장폐지 종목 포함)로 미리 적어 둔 장기 규칙 16가지를 시험했을 때, 여러 번
시험한 것을 보정한 뒤에도 시가총액 비중대로 그냥 들고 가는 것보다 낫다고 말할 수 있는 규칙은 없었다 (배당을 뺀 가격
수익률). 단타 규칙 시험은 토스증권 1분봉으로 해서, 자료 이용 조건 때문에 결과를 공개하지 않는다. 그 16가지 규칙은
`/trader-kr-invest` 에 들어 있어 본인 KRX 키로 하나씩 같은 기준과 다시 견줘 볼 수 있다.

> 교육과 도구일 뿐 투자 권유가 아니다 (not financial advice). 단타를 하는 사람 대부분은 돈을 잃는다.

[Jake Schincariol 의 day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill) (MIT, 미국 주식 전용)을
국내 시장 규칙과 토스증권 Open API 시세로 옮겼다. 원본의 원칙은 그대로 지켰다. 주문을 내는 것은
`/trader-kr-broker` 하나이고, 실전 계좌와 토스증권 주문 API 는 이 저장소의 어떤 스크립트도 부르지 않는다. 기본값은 보내지 않음이다. 토스증권 계좌는 일지가 읽기만 한다 (보유 주식, 체결 내역).

## 이렇게 보인다

위 데모에서 10:15 에 "오늘 장 봐 줘" 라고 한 결과다 (합성 종목이고 실제 시세가 아니다). 후보마다 신호, 손절·목표,
수량, PASS / BLOCK 을 한 덩어리로 보여 주고 (남은 장 재생은 통과한 앞 두 후보만), 주문은 내지 않는다.

```text
오늘 장: 2026-10-28 (수) 10:15, 접속매매 중. 새 진입은 14:50 까지, 정리는 15:15.
스캔: 오프라인 3종목. 시가 범위 돌파 1종목.
신호가 가까운 1종목을 계획했습니다.

1. PASS      SYN001 합성종목  신호 10:15 (방금), 30,450
   손절 30,100 / 목표 31,150 (2R) / 15:15 까지 정리. 비용 뺀 손익비 1.50
   119주 = 3,623,550원. 손절 때 -49,893원, 목표 때 +74,788원 (비용 뺀 추정)
   호가: 시장가면 평균 30,500, 중간가보다 주당 25원 비쌈
   재생 2,000번: 목표 먼저 23%, 손절 먼저 60%. 닿은 것 중 목표 28% (본전 33%). 손절 쪽으로 기웁니다

통과 1, 막힘·주문 없음 0. 후보마다 따로 점검했습니다. 여러 개를 사면 하루 한도 (거래 3번, 하루 손실 150,000원) 를 함께 봐야 합니다.
주문은 내지 않았습니다. 모의투자로 넣으려면 /trader-kr-broker (후보마다 yes), 직접 샀다면 가격·시각·수량을 알려 주면 일지에 적습니다.
```

데모 8단계의 마지막인 실험실은 같은 합성 자료 (평일에서 2026년 휴장일을 뺀 62 거래일) 에서 48가지 규칙을 앞에서 고르고
뒤에서 확인한다. 합성 자료는 시드를 고정한 무작위 걸음이라 남는 규칙이 없어야 맞고, 실험실도 그렇게 말한다.

```text
고른 규칙의 시험 기간 성적: 거래 24건, 비용 뺀 평균 R -0.295 (95% 구간 -0.671 ~ +0.119).
0과 구별되지 않습니다. 남는다고 말할 근거가 없습니다.
전 기간 48개 규칙 중 비용 뺀 평균 R 이 양수인 것 0개, 홀름 보정 뒤 유의한 것 0개.
```

이 판정에 이르기까지 던진 질문은 출력 끝에 한 줄씩 모아 준다. 판정 문장은 앞의 두 줄로 만들고 나머지는 참고다. 줄마다 묻는 것이
달라 "몇 개 통과" 로 세지 않는다.

| 번호 | 질문 | 이 자료의 답 | 근거 숫자 | 방법 |
| --- | --- | --- | --- | --- |
| 2 | 고른 규칙이 그 뒤에도 비용 내고 벌었나 | 말할 수 없음 | 평균 -0.295R (95% 구간 -0.671 \~ +0.119), 24건 | 워크포워드 |
| 1 | 전 기간 평균이 0 보다 큰 규칙이 있나 | 없음 | 규칙 48개 중 0개 (홀름 보정 뒤 0개) | 홀름 보정 |
| 3 | 비용이 얼마나 가져갔나 | 이익의 57% | 비용 전 -0.311R, 비용 뒤 -0.535R | 비용 전후 비교 |
| 4 | 반쪽에서 고른 규칙이 나머지에서도 벌었나 | 절반 이상 잃음 | 잃은 비율 100%, 중간 이하 (PBO) 28% | 과최적화 확률 PBO (Bailey 외 2017) |
| 5 | 고른 운을 빼도 가장 높은 샤프가 남나 | 처음부터 0 이하 | 참 샤프가 0 보다 클 확률 0.0% (기준 95%) | DSR (Bailey·López de Prado 2014) |
| 6 | 48개를 함께 검정해도 통과하는 규칙이 있나 | 없음 | 가장 큰 t -1.94, 문턱 +3.36 | 단계별 동시 검정 (Romano·Wolf 2005) |
| 7 | 매매 안 함보다 나은 규칙이 하나라도 있나 | 말할 수 없음 | p 1.000 (5% 이하면 있음) | SPA (Hansen 2005) |
| 8 | 매매 안 함이 최고 후보에서 빠지나 | 안 빠짐 | 후보로 남은 규칙 37개 (48개 중) | MCS (Hansen·Lunde·Nason 2011) |
| 9 | 시험 횟수를 감안하면 샤프가 얼마나 깎이나 | 깎을 것 없음 | 가장 높은 샤프가 0 이하 (연 -3.27) | 샤프 깎기 (Harvey·Liu 2015) |
| 10 | 거래당 +0.2R 우위가 있었다면 알아봤을까 | 대개 놓침 | 62 거래일 22%, 250 거래일 85% | 우위를 일부러 심는 시험 |

- **순위가 높은 것과 남는 것은 다르다.** 4번에서 고른 규칙은 나머지 반쪽에서 대체로 중간 위였지만 (PBO 28%), 그 반쪽에서
  늘 잃었다. 덜 잃는 규칙을 골랐을 뿐이다.
- **"없다" 는 답도 의심한다.** 우위가 없어서일 수도, 자료가 짧아 못 본 것일 수도 있다. 10번은 우위를 일부러 심어 본다. 거래당
  +0.2R 을 심으면 62 거래일로는 22%, 250 거래일이면 85% 를 알아봤다. 데모는 `--planted` 를 켜서 돌리고, 본인 자료로 돌릴 때는
  켠 때만 낸다.
- **검정도 틀린다.** 우위가 없는 62 거래일 자료에서 6번이 잘못 통과시키는 비율은 6.3% (10,080번 되풀이) 로 목표 5% 를 조금
  넘는다. v0.22.0 과 v0.23.0 은 다시 뽑은 자료에도 원래 자료의 표준오차를 그대로 써서 9~10% 였다. 고친 대신 짧은 자료에서는
  진짜 우위도 전보다 더 놓친다 (62 거래일에서 거래당 +0.3R 을 찾는 비율이 60% 에서 50% 로).

번호마다 무엇을 어떻게 계산하고 무엇을 가정하는지는 [trader-kr-lab/SKILL.md](trader-kr-lab/SKILL.md) 의 "검증 방법" 에 같은 번호로
적었다. 그림은 [실험실 화면](https://sinkytiger.github.io/day-trader-skill-kr/lab.html) 에 있다.

이어서 규칙 하나를 잠그고 그 뒤 거래일에만 적용한다 (미래 검증). 결과를 보고 고르지 않도록 데모는 1회차가
2026-09-08 까지의 자료로 고른 규칙을 그날 16:00 에 잠갔다고 치고, 판정에 쓸 건수 (30건) 도 그때 정한다. 아직
15건이라 판정하지 않는다.

```text
미래 검증: ORB15 중간손절 1R 비용필터 (잠금 demo, 2026-09-08 16:00 에 잠금, 2026-09-08 뒤 거래일만)
거래 15건, 비용 뺀 평균 R -0.457 (95% 구간 -0.954 ~ +0.063), 승률 40%, 비용 전 평균 R -0.192.
판정: 아직 (표본 부족): 거래 15건 / 판정에 필요한 30건. 이 건수 전에는 남는다고도 안 남는다고도 말할 수 없습니다.
```

같은 결과를 그림으로도 남긴다. 데모가 끝나면 `trader-kr-demo/trader-kr/report.html` 을 브라우저로 연다. 실험실과 잠근 규칙의
미래 검증은 같은 폴더의 `lab.html` 에 따로 있다. 외부 글꼴이나 스크립트를 불러오지 않아 인터넷 없이도 열린다.

- **담긴 것.** 남은 장 재생의 가격 띠, 같은 규칙을 지난 거래일에 다시 적용한 거래마다의 R 과 목표 비율 (95% 구간과 본전선),
  수량을 정한 한도, 위험 점검, 거래 일지, 실험실의 "한눈에 보기" 표와 그림 열 장. 그림의 숫자는 대부분 표로도 볼 수 있다.
- **보는 법.** 점과 막대에 마우스를 올리거나 (휴대폰에서는 누르거나) 그림을 골라 (Tab) 화살표 키를 누르면 숫자 상자가 뜬다.
  컴퓨터가 어두운 화면이면 그림도 어둡게 바뀐다. 휴대폰에서는 글자가 읽히도록 넓은 그림을 줄이지 않고 옆으로 밀어 본다.
- **숫자의 출처.** 판정 문장과 95% 구간은 각 스킬이 남긴 파일 값을 그대로 쓰고, 화면은 그 값으로 합계, 건수, 비율, 선택별
  평균과 그림 제목만 만든다. 한 5분봉에서 손절과 목표가 다 닿으면 그 안의 1분봉으로 먼저 닿은 쪽을 가린다.
- **예시 일지.** 일지 추이 그림 (비용 뺀 R 누적, 주마다 어긴 거래, 비용이 가져간 돈) 은 거래가 여러 건이어야 의미가 있다. 그래서
  데모는 타임머신이 같은 규칙을 지난 거래일에 다시 적용한 거래 49건으로 예시 일지 (`journal-example.jsonl`, 합성) 를 만들고 늦은
  진입 6건, 손절 어김 2건, 청산 시각 넘김 1건을 일부러 섞는다.
- **영어판.** `python krcommon/demo.py --en` 은 `report.en.html`, `lab.en.html` 도 쓴다 (판정 문장은 파일 그대로 한국어).
- **본인 자료로.** 실제 시세로 "오늘 장 봐 줘" 를 하면 `trader-kr/today/report.html` 이 같은 모양으로 생긴다. 본인 일지는
  `python krcommon/htmlreport.py journal` 이 `trader-kr/journal.html` 로, 실험실 결과와 잠근 규칙은
  `python krcommon/htmlreport.py lab` 이 `trader-kr/lab.html` 로 그린다. 모두 본인 자료가 들어 있으니 본인만 보고 공유하거나
  게시하지 않는다. 저장된 파일로 돌린 "오늘 장" 화면도 파일마다 합성 자료라는 표시 (`"source": "synthetic"`) 가 없으면 실제
  시세로 보고 공유하지 말라는 문구를 붙인다.

[![데모가 쓴 그림 화면의 윗부분: 남은 장 재생 가격 띠와 먼저 닿은 쪽 막대 (합성 자료)](docs/report.ko.png)](https://sinkytiger.github.io/day-trader-skill-kr/)

## 스킬 17종

| 명령 | 이름 | 하는 일 |
| --- | --- | --- |
| `/trader-kr-today` | 오늘 장 한 번에 | 지금 시각에 맞춰 아래 스킬을 이어서 돌린다. 장중에는 후보마다 신호, 손절·목표, 수량, PASS / BLOCK 을 한 덩어리로, 통과한 앞 두 후보는 남은 장 재생까지 |
| `/trader-kr-scanner` | 차트 스캐너 | 거래대금 상위 100 (또는 전 종목) 에서 시가 범위 돌파, 20일 신고가, 깃발, 과매도 반등을 찾는다 |
| `/trader-kr-news` | 공시 알림 | 관심 종목(스캐너 결과, 계획, 일지의 열린 거래)에 새로 나온 DART 공시만 꼬리표와 함께 보여 준다. 잠정실적·유상증자·거래정지 같은 공시에는 ! 를 붙이고, 한 번 보여 준 것은 다시 보여 주지 않는다. `market` 은 시장 전체의 ! 공시, `read` 는 공시 원문 (생년월일·주소·전화번호는 가림) |
| `/trader-kr-insider` | 임원·주요주주 보고 | 임원과 주요주주가 산 뒤에 내는 소유상황보고서와 사기 30일 전에 내는 거래계획보고서를 관심 종목이나 시장 전체에서 한 번씩 알리고, 원문에서 사유·결제일·수량·단가·계획 기간을 뽑는다. 장내 매매만 금액으로 더하고, 접수까지 걸린 평일을 보인다. 공개된 보고일 뿐 미공개 정보가 아니다 |
| `/trader-kr-earnings` | 실적 요약 | DART 분기·반기·사업보고서로 분기마다 매출, 영업이익, 순이익, EPS 를 전년 같은 분기와 견준다. 4분기는 사업보고서에서 3분기 누적을 뺀 계산값으로 표시하고, 순이익이 영업이익보다 큰 분기(일회성 이익일 수 있음), 정기보고서보다 새 잠정실적, 다음 보고서의 법정 기한을 알려 준다 |
| `/trader-kr-entry` | 진입 타이머 | 5분봉이 시가 범위 고가 위에서 끝나는 순간을 알려 준다 |
| `/trader-kr-exit` | 청산 계획 | 사기 전에 손절가와 목표가를 호가 단위로 정하고 비용 뺀 손익비를 보여 준다 |
| `/trader-kr-alerts` | 가격 알림 | 계획의 손절가, 목표가, 정리 시각 알림을 한 번에 만들고, 지정한 가격, 기준가 대비 % 움직임, 시각, 개장을 한 번씩 알린다. 장 시간은 토스증권 장 운영 정보, 시세는 토스증권 현재가. 알림은 정보이고 주문은 `/trader-kr-broker` 만 낸다 |
| `/trader-kr-notes` | 시장 노트 자료 | 24개 나라 ETF·원자재·국내 ETF 비교, 미국 관심 종목 주간 점검(SEC 새 공시, 최근 4개 분기 PER), 공부용 회사 20곳의 5년 재무제표(미국 SEC, 국내 DART, 네이버 실적과 대조), 공유용 공부 노트와 주식 기초편 예시 숫자를 JSON 으로 만들고 텔레그램으로 나에게 보낸다. 하나라도 못 읽으면 지난 숫자를 두고 멈춘다. 사라·팔라는 말은 하지 않는다 |
| `/trader-kr-timemachine` | 타임머신 | 지난 60 거래일 5분봉으로 남은 장을 10,000번 재생하고 같은 규칙을 지난 거래일에 다시 적용한다. 한 5분봉에서 손절과 목표가 다 닿으면 지난 거래일 재적용은 1분봉으로 먼저 닿은 쪽을 가리고, 재생은 손절로 세되 그 수를 적는다 |
| `/trader-kr-budget` | 수량 계산 | 수수료와 매도 거래세까지 넣은 최대 손실에 맞춰 몇 주 살지 정한다 |
| `/trader-kr-risk` | 위험 점검 | 투자경고·VI·거래정지 종목, 시간 밖 진입, 한도 초과, 비용에 비해 작은 위험을 PASS / BLOCK 으로 가른다 |
| `/trader-kr-broker` | 주문 실행 | 한국투자증권 모의투자로만 낸다. 사는 주문은 위험 점검 PASS, 채팅의 "네", 도구 승인 카드를 모두 지나야 한다. 체결되면 목표가 지정가를 걸고, watch 가 손절가와 청산 시각을 지킨다 |
| `/trader-kr-journal` | 거래 일지 | 실제 진입·청산을 적고 늦은 진입, 손절 어김, 청산 시각 어김, 낸 비용을 숫자로 보여 준다. 토스증권에서 산 것은 계좌의 체결 내역을 읽어 적고, 보유 주식이 손절가에서 얼마나 떨어져 있는지 보여 준다 (읽기만) |
| `/trader-kr-lab` | 전략 검증 실험실 | 48가지 규칙을 앞 120 거래일에서 고르고 뒤 20 거래일에서 확인한다. 우연을 홀름 보정으로 걸러 낸다. 과최적화 확률 (PBO, CSCV) 을 손실 비율과 함께, 여러 번 고른 것을 감안한 샤프 (DSR) 와 최소 기록 길이 (MinTRL), 여러 규칙을 한꺼번에 보는 단계별 검정 (Romano-Wolf), 가장 좋은 규칙이 매매 안 함보다 나은지 보는 검정 (Hansen SPA), 가장 좋은 것과 구별되지 않는 묶음 (MCS), 시험한 수만큼 깎은 샤프 (Haircut) 도 낸다. `--planted` 를 주면 일부러 심은 우위를 알아보는지도 센다. 규칙 하나를 잠그고 그 뒤 거래일에만 적용하는 미래 검증도 한다. `csvcheck.py` 는 본인 백테스트 CSV 를 같은 검정에 넣는다 (키 필요 없음) |
| `/trader-kr-invest` | 장기 투자 실험실 | 모멘텀, 저변동성, 소형, 52주 고가, 추세 타이밍 등 매달 또는 분기마다 종목을 바꾸는 전략 16가지를 2010년부터의 KRX 일별매매정보(상장폐지 종목 포함)로 시험해, 시가총액 상위 300 을 시가총액 비중대로 들고 가는 기준과 비용 뒤 초과수익으로 비교한다. `value.py` 는 저PBR, 저PER, 고배당, 대가 점검표 등 가치 규칙 8가지, F-score·매출총이익/자산 규칙 4가지, 시가총액가중에서 위험 신호(발생액·순발행·적자) 종목을 빼는 규칙 5가지를 그때 접수된 DART 사업보고서와 배당을 넣은 수익률로, 해마다 4월 말에 바꿔 시험한다. `value.py forward` 는 규칙을 지금 잠그고 앞으로의 달만 채점한다. 지금 살 종목은 내지 않는다 |
| `/trader-kr-masters` | 투자 대가 점검표 | 한 회사의 DART 사업보고서 숫자(2015년~)와 KRX 시가총액으로 그레이엄 8개, 버핏 7개, 린치 6개 기준을 재고 기준마다 숫자와 충족 여부를 보여 준다. 산 이유(논지)를 근거·위험·촉매로 적어 두고 새 사업보고서와 공시로 다시 보는 논지 추적도 한다. `implied.py` 는 지금 시가총액이 깔고 있는 가정을 거꾸로 푼다: PER·PBR·배당수익률의 지난 월말 밴드, 역DCF (앞 10년 잉여현금 성장률), 필요한 ROE. 매수·매도 신호는 내지 않는다 |

## 분석 에이전트

`@agent-day-trader-skill-kr:trader-kr-analyst` (또는 "삼성전자 한 장으로 정리해 줘") 는 회사 하나를 넣으면 대가
점검표, 지금 가격이 깔고 있는 가정, 논지 점검을 차례로 돌리고, 물으면 장기 전략의 과거 성적을 붙여 한 장으로 돌려준다. 숫자는 스크립트가 낸
것만 옮기고, 대가별 해석은 그 숫자로만 쓴다. 매수·매도·목표가를 제안하지 않고, 주문 스크립트와 토스증권 계좌를
부르지 않으며, 파일을 직접 고치지 않는다 (도구는 Bash, Read, Glob, Grep). 논지가 없으면 대신 만들지 않는다.
DART 키와 KRX 키가 필요하다. 파일은 `agents/trader-kr-analyst.md`.

원본의 열한 스킬은 모두 옮겼다. 뉴스는 DART 공시 알림 (`/trader-kr-news`), 의원 매매 공시는 임원·주요주주 보고
(`/trader-kr-insider`), 실적 요약은 DART 분기·반기·사업보고서 (`/trader-kr-earnings`), 가격 알림은 토스증권 시세와
장 운영 정보 (`/trader-kr-alerts`) 로 바꿨다. 주문 실행은 아래 "주문 (모의투자)" 를 보라.

## 흐름

모든 결과는 프로젝트의 `trader-kr/` 폴더에 쌓이고, 다음 스킬이 앞 스킬의 파일을 읽는다.

```
today = scanner -> entry -> exit -> budget -> risk -> timemachine  (한마디로, 후보 여러 개)
scanner -> entry -> exit -> timemachine -> budget -> risk      (거래 하나, 단계별로)
news: check / market / read                                    (장 전, 스캐너 뒤, 진입 전. 새 공시와 원문)
alerts: add --from-plan / check                               (계획 뒤, 거래가 열려 있는 동안 몇 분마다)
notes: markets / us-watch / study / share / basics / tg send    (주말마다. 대시보드·공부 노트에 올릴 숫자, 텔레그램 알림)
earnings: 종목코드 [--quarters 8]                              (실적 발표 전후, 하룻밤 들고 가기 전)
insider: new / market --plans / show                           (임원·주요주주의 소유상황·거래계획 보고)
journal: sync / open / close / holdings / report              (산 뒤, 판 뒤, 주말마다. sync 는 토스 체결 읽기)
lab: run                                                       (규칙을 바꾸기 전에)
lab: forward lock -> forward update                            (규칙 하나를 잠그고, 매주 그 뒤 거래일만 다시 잼)
invest: data -> run / dca                                      (장기 전략을 시장 기준과 비교, KRX 키)
invest value.py: data -> check -> run                          (가치 규칙, 연 1회, 배당 포함. DART 키 + KRX 키)
invest value.py forward: lock (한 번) -> update (매달 초)         (전진 시험: 잠근 뒤의 달만 채점, 판정은 첫 36달)
masters: check --symbol                                        (한 회사를 대가들의 기준으로, DART 키 + KRX 키)
masters: thesis new -> add -> check                            (논지를 적고, 분기마다 숫자·공시로 다시 봄)
broker: show -> approve -> place -> watch                      (모의투자, 주문마다 "네" 와 승인 카드)
```

## 키 없이 먼저 돌려 보기

```bash
python krcommon/demo.py          # 저장소 폴더에서
python krcommon/demo.py --en     # 단계마다 영어 요약 줄을 붙여서 (English summary lines)
```

합성 종목 3개(실제 시세 아님)로 8단계를 차례로 돌리고, 끝에 같은 자료로 `/trader-kr-today` 한 번에 보기를 보여 준다. 각 스킬이 쓰는 스크립트를 오프라인 옵션으로 그대로 부르고,
돌린 명령과 출력을 단계마다 보여 준다. 30초쯤이면 끝나고, 결과 파일과 그림 화면 `report.html`, `lab.html` 은 `trader-kr-demo/trader-kr/` 에
남는다. Codespaces 에서는 그 파일을 열고 편집기 오른쪽 위의 Show Preview 단추를 누른다 (Live Preview 확장이 함께 깔린다). 네트워크를
쓰지 않고 실제 키도 읽지 않는다: 스크립트의 홈 폴더를 데모 폴더로 바꾸고 키 환경변수를 지운 채 돌린다. 플러그인으로
설치했다면 Claude 에게 "데모 돌려 줘" 라고 하면 된다.

```
== 6/8 위험 점검: 종목 상태, 시간, 한도 (/trader-kr-risk) ==
PASS  #1 매수 SYN001 합성종목 119주, 진입
          진입 30,450 (계획 진입가), 손절 30,100, 목표 31,150: 주당 위험 350원
          손절 때 손실 49,893원 (한도 50,000원), 비용 뺀 손익비 1.50 (최소 1)
...
== 8/8 전략 검증 실험실: 48개 규칙을 앞에서 고르고 뒤에서 확인 (/trader-kr-lab) ==
고른 규칙의 시험 기간 성적: 거래 24건, 비용 뺀 평균 R -0.295 (95% 구간 -0.671 ~ +0.119).
0과 구별되지 않습니다. 남는다고 말할 근거가 없습니다.
전 기간 48개 규칙 중 비용 뺀 평균 R 이 양수인 것 0개, 홀름 보정 뒤 유의한 것 0개.
```

합성 자료는 시드를 고정한 무작위 걸음이라 남는 규칙이 없어야 정상이고, 실제로 그렇게 나온다.

위 GIF 와 그림(`docs/demo.ko.gif`, `docs/demo.en.gif`, `docs/today-card.ko.png`, `docs/today-card.en.png`)은
`python docs/make_demo_gif.py` 가 이 데모를 돌린 출력에서 줄을 골라 그린 것이다 (그림을 그리는 데만 Pillow 가 필요하다).
`docs/report.ko.png` 와 `docs/report.en.png` 는 같은 데모가 쓴 `report.html`, `report.en.html` 을 크롬으로 찍은 것이다.

## 설치

Claude Code 플러그인으로:

```
/plugin marketplace add sinkytiger/day-trader-skill-kr
/plugin install day-trader-skill-kr@day-trader-skill-kr
```

2026-10-29 에 Claude Code 2.1.309 의 빈 설정에서 위 두 줄로 0.3.0 을 설치해 스킬 9개가 올라오고 설치된 사본에서 데모가 끝까지 도는 것을 확인했다 (항상 드는
토큰 약 1,180). 또는 폴더를 복사한다. 스크립트가 공통 모듈 `krcommon/` 을 옆 폴더에서 찾으므로 같이 복사해야 한다.

```bash
git clone https://github.com/sinkytiger/day-trader-skill-kr.git
cp -r day-trader-skill-kr/trader-kr-* day-trader-skill-kr/krcommon ~/.claude/skills/
```

파이썬 3.8 이상. Windows 에서는 `python`, macOS·리눅스에서는 `python3` 으로 돌린다.

## 토스증권 Open API 준비

1. 토스증권 계좌가 있어야 한다. 토스증권 PC 웹(WTS) 의 설정 > Open API 에서 클라이언트를 만들어
   `client_id` 와 `client_secret` 을 받는다.
2. 같은 메뉴의 허용 IP 관리에 이 컴퓨터의 공인 IP 를 등록한다. 등록하지 않은 IP 에서 부르면 403 으로 막힌다.
   집 인터넷의 IP 가 바뀌면 다시 등록해야 한다.
3. 키를 등록한다. 본인 터미널에서 아래 명령을 돌리고 client_id 와 client_secret 을 붙여 넣는다. 입력은 화면에
   보이지 않고, 저장소 밖 `~/.tossinvest/credentials.json` 에 저장된다. 채팅에는 붙여 넣지 않는다.

   ```bash
   python krcommon/keys.py toss
   ```

   환경변수 `TOSS_CLIENT_ID`, `TOSS_CLIENT_SECRET` 이나, 파일 위치를 가리키는 `TOSS_CREDENTIALS` 도 된다.
   토큰은 `~/.tossinvest/token.json` 에 만료 시각과 함께 저장한다. 클라이언트당 토큰이 하나만 유효해서다.
4. 연결을 점검한다. 인증 정보, 토큰, 오늘 장 운영 정보, 1분봉 하나를 차례로 확인하고, 키 값은 찍지 않는다.

   ```bash
   python krcommon/doctor.py
   ```

5. (선택) OpenDART 키를 등록하면 그날 공시를 경고하고, 대가 점검표가 사업보고서 재무제표를 읽는다
   (`python krcommon/keys.py dart`, 또는 `DART_API_KEY` 환경변수).
   없으면 확인하지 않았다고 말한다. 어떤 키가 어디 있는지는 `python krcommon/keys.py status` 로 본다 (값은 찍지 않는다).

6. 설정 파일을 만든다: `trader-kr-budget/config.example.json` 을 `trader-kr/config.json` 으로 복사하고 숫자를 바꾼다.
   `commission_rate` 0.00015 는 토스증권 문서의 예시 값이다. 본인 계좌 수수료율로 바꾼다.

이 팩이 부르는 토스증권 API 는 시세와 종목 정보(캔들, 현재가, 상·하한가, 종목 정보, 전체 종목, 매수 유의사항,
장 운영 정보, 랭킹)와, 일지의 `sync`·`holdings` 가 쓰는 본인 계좌 읽기 셋(계좌 목록, 보유 주식, 주문 내역)이다.
모두 GET 이고, 주문·정정·취소·조건주문은 부르지 않는다. 그룹별 초당 한도에 여유를 두고 쉬어 가며 부르고, 429 를
받으면 `Retry-After` 만큼 기다린다.

**자료 이용 범위.** 토스증권 Open API 자료는 "투자자 본인의 매매 목적" 으로만 쓸 수 있다. 받은 1분봉은
`trader-kr/cache/` 에만 쌓고, 이 폴더는 `.gitignore` 에 들어 있다. 공유하지 않는다. 그래서 이 저장소의 시험은 전부
합성 자료로 돈다.

## KRX Open API 준비 (선택, 장 전 스캔용)

토스증권 일봉(1d) 종가는 KRX+NXT 통합이라 20:00 NXT 애프터마켓 마지막 가격이다. 2026-10-28 삼성전자는 토스 일봉
종가가 245,000원, 한국거래소 종가(15:30 종가 단일가)가 242,000원이었다. 장 전 스캔의 신고가, 이동평균, RSI 는
KRX 종가로 재야 하므로, KRX Open API 키가 있으면 한국거래소 공식 일별매매정보를 쓴다.

1. [KRX Open API](https://openapi.krx.co.kr) 에 회원가입하고 로그인한다.
2. 마이페이지에서 API 인증키를 신청한다. 승인되면 키가 나온다.
3. 서비스 이용에서 주식의 "유가증권 일별매매정보" 와 "코스닥 일별매매정보" 를 각각 이용신청한다. 서비스마다 승인이 따로다.
4. 키를 등록한다. 본인 터미널에서 아래 명령을 돌리고 키를 붙여 넣으면 `~/.krx/api_key` 에 저장하고, 두 서비스를
   하나씩 불러 승인됐는지 바로 알려 준다. 환경변수 `KRX_API_KEY` 를 써도 되고, 둘 다 있으면 환경변수가 먼저다.

   ```bash
   python krcommon/keys.py krx
   ```

   저장하지 않고 지금 키의 승인만 보려면 `python krcommon/keys.py krx --check`.

한 번 부르면 그날 한 시장 전 종목이 온다. 자료는 매일 08:00 에 전 거래일 것으로 갱신되고, 키당 하루 10,000건까지다.
KRX 응답이 한 번에 몇 초씩 걸려서 날짜 여섯 개씩 동시에 받는다. 처음 60 거래일을 받는 데 86초, 그다음부터는 캐시에서
몇 초다 (2026-10-29 실측). 키가 없으면 토스 일봉을 쓰고, 종가 기준이 다르다고 경고한다. 장중 판단과 상·하한가 추정은
토스 1분봉의 KRX 종가 단일가 봉을 직접 써서 이 문제의 영향을 받지 않는다.

장기 투자 실험실(`/trader-kr-invest`)은 이 키로 2010-01-04 부터의 일별매매정보를 받는다. 평일 약 4,400일, 두 시장이라
약 8,800건으로 하루 한도 안이고, 날짜 여섯 개씩 동시에 받아 20분쯤 걸린다 (2026-11-01 실측). 보통주만 줄여 날짜마다
압축해 두면 200MB 쯤이다. 그날 상장된 전 종목이 오므로 그 뒤 상장폐지·합병된 종목도 들어 있다.
가치 규칙(`value.py data`)은 그 위에 4월 말 종목군에 든 회사 약 600곳의 DART 기업개황, 사업보고서 접수 기록,
재무제표, 배당을 받는다 (약 1만 ~ 1만 5천 건, OpenDART 는 하루 2만 건쯤에서 요청 제한).

## 미국판에서 바꾼 것

| 항목 | 원본 (미국) | 국내판 |
| --- | --- | --- |
| 시세 | Yahoo 5분봉 60일 (비공식) | 토스증권 1분봉을 5분봉으로 묶음. 국내 1분봉은 2022-11-23 이후 제공 |
| 일봉 | Yahoo 일봉 | KRX Open API 일별매매정보 (한국거래소 공식 종가). 키가 없으면 토스 일봉과 경고 |
| 장 시간 | 09:30 ~ 16:00, 5분봉 78개 | 접속매매 09:00 ~ 15:20, 5분봉 76개. 15:20 ~ 15:30 종가 단일가는 단타 판단에 안 씀 |
| 늦게 여는 날 | 조기 폐장 목록 | 토스증권 장 운영 정보로 개장·마감 시각을 받아 진입 시간과 청산 시각을 함께 옮김 |
| 기본 시간 | 진입 09:45 ~ 15:30, 청산 15:55 | 진입 09:15 ~ 14:50, 청산 15:15 |
| 가격 | 센트 | 호가 단위 (2,000원 미만 1원 ~ 50만원 이상 1,000원). 손절은 내림, 목표는 반올림, 호가 사이 진입가는 올림 |
| 가격제한 | 없음 | 상·하한가 ±30%. 목표가가 상한가 위면 거절, 시뮬레이션 가격도 그 안으로 자름 |
| 비용 | 손익에 안 넣음 | 수수료와 매도 거래세 0.20% (2026년 1월 매도분부터) 를 최대 손실과 손익비에 넣음 |
| 종목 상태 | 주식·ETF 형식 검사 | 투자경고·투자위험·단기과열·정리매매·VI 발동·거래정지·우선주·ETF 를 막음. 상태를 못 받으면 막음 |
| 데이트레이더 규칙 | 미국 PDT 선택 | 국내에 없어서 뺌 |
| 재생 보조 결과 | 없음 | 30분 묶음 재생, 120 거래일 과거 재적용과 95% 구간 |
| 사건 | 뉴스 스킬 따로 (Yahoo 뉴스 제목, SEC 8-K) | `/trader-kr-news` 가 DART 공시만 읽는다 (뉴스 제목은 안 읽음). `DART_API_KEY` 가 있으면 위험 점검과 타임머신도 그날 공시를 경고 |
| 늦은·깨진 계획 | 신선한 가격으로 손실 재기 | 같음. 그리고 현재가가 손절가 이하면 막고, 신호 뒤 15분이 지나면 경고 |
| 체결 비용 | 없음 | 토스 호가창으로 시장가 평균 체결가, 중간가 절약, 손절 때 밀림을 재서 수량과 최대 손실에 넣음 |
| 비용 필터 | 없음 | 손절 때 비용과 밀림이 주당 위험의 30% 를 넘는 거래를 막음 |
| 기록과 검증 | 없음 | 거래 일지, 워크포워드 전략 검증 실험실 |
| 가격 알림 | NYSE 시계와 휴일 목록, Yahoo·Stooq 시세 | 토스증권 장 운영 정보와 현재가. 기준가 대비 % 는 상·하한가의 가운데(기준가) 와 견줌 |
| 실적 | SEC XBRL (10-Q, 10-K), 8-K 보도자료 | DART 분기·반기·사업보고서 재무제표, 잠정실적 공시. 4분기는 연간 - 3분기 누적 |
| 내부자 매매 | 하원의원 거래 보고 (PTR, 45일 안) | 임원·주요주주 소유상황보고 (결제일부터 5일 안) 와 거래계획보고 (30일 전) |
| 주문 | Alpaca, IBKR (모의계좌 기본, 손절·목표는 브래킷 주문) | 한국투자증권 모의투자만. 목표가는 지정가로 걸고, 손절은 watch 가 지켜보다 시장가로 |

**호가 단위와 체결가.** 손절가, 목표가, 지정가는 한국거래소의 2023-01-25 표 (2,000원 미만 1원, 5,000원 미만 5원,
2만원 미만 10원, 5만원 미만 50원, 20만원 미만 100원, 50만원 미만 500원, 그 이상 1,000원) 에 맞춘다. 2026-10-29
토스증권 호가창으로 확인했다. 그런데 토스증권 1분봉의 체결가에는 호가 사이 가격이 섞여 나온다. 삼성전자는 245,250원
(500원 칸의 한가운데)에, 5원 단위 종목은 4,012원 (4,012.5원을 원 단위로 버린 값) 에 체결됐다. 최우선 매수·매도 호가의
중간에서 체결되는 중간가호가 체결이다. 2025년 3월 넥스트레이드 출범 때 한국거래소와 넥스트레이드가 함께 도입했다
([금융위원회 자료](https://www.fsc.go.kr/no010101/83953)).
그래서 진입 신호 가격이 호가 사이면 바로 위 호가로 올려 위험을 잰다. `krcommon/doctor.py` 는 호가창 간격이 표와 맞는지
점검한다.

**가격제한폭.** 기준가의 30% 를 기준가 호가 단위로 버린 폭을 위아래로 똑같이 적용한다. 2026-10-29 토스증권이 준
삼성전자 상한가 314,500원, 하한가 169,500원 (기준가 242,000원) 과 맞는다.

**증권거래세.** 2026-01-01 매도분부터 코스피 0.05% 에 농어촌특별세 0.15%, 코스닥 0.20% 로 둘 다 실효 0.20% 다.

## 주문 (모의투자)

`/trader-kr-broker` 가 한국투자증권 Open API 모의투자 서버(openapivts.koreainvestment.com:29443)로만 주문한다.
토스증권 Open API 에는 모의투자 서버가 없어서(2026-10-29 문서 확인) 주문은 한국투자증권 모의투자로 연습한다. 실전 서버
주소는 이 저장소에 없고, 인증 정보가 실전 계좌라고 하면 거절한다.

사는 주문은 원본처럼 세 겹 승인을 지킨다: trader-kr-risk 가 오늘 그 주문 그대로 통과시켰고(지문이 같음), 사용자가 채팅에서 그
주문 하나에 "네" 라고 했고(`approve` 가 답을 글자 그대로 기록, 10분 안에 한 번만), Claude 의 도구 승인 카드에서 허용을
눌렀을 때만. 그리고 `trader-kr/config.json` 의 `"send_orders"` 가 true 여야 하는데, 이 값은 사용자가 직접 바꾼다.
그 "네" 하나는 체결된 수량의 목표가 지정가 매도와, watch 가 손절가나 청산 시각에 내는 시장가 매도까지 덮는다. 새로 사는
주문은 늘 새 "네" 가 필요하다. `flatten` (보유분 지금 팔기) 은 따로 "네" 와 승인 카드를 받는다.

체결되면 일지에 적고 목표가 지정가 매도를 증권사에 건다. 손절은 증권사에 걸리지 않는다: `broker.py watch` 가 현재가를
보다가 손절가 이하이거나 청산 시각(15:15)이 되면 목표가 주문을 취소하고 시장가로 판다. watch 가 돌고 있지 않으면 손절이
지켜지지 않는다. 쓰는 API 와 거래 ID 는 한국투자증권 공식 예제(github.com/koreainvestment/open-trading-api)로 확인했다:
주문 VTTC0012U(매수)·VTTC0011U(매도), 취소 VTTC0013U, 주문체결 조회 VTTC0081R, 잔고 VTTC8434R, 현재가 FHKST01010100.

준비는 사용자가 한다: 한국투자증권 계좌, KIS Developers 모의투자 신청과 모의투자 앱키, 그리고 본인 터미널에서
`python krcommon/keys.py kis` (앱키·앱시크릿·계좌번호를 숨김 입력, `~/.kis/credentials.json`), `python krcommon/keys.py kis --check`
(잔고를 한 번 조회). 토큰은 하루 쓰고 1분에 한 번만 발급되며 발급 때 알림톡이 가서 `~/.kis/token.json` 에 저장해 다시 쓴다.

세 번째 문인 도구 승인 카드는 Claude Code 권한 설정에 달려 있다. 명령을 늘 허용해 두면 카드가 뜨지 않으므로, 사용자가
본인 설정 파일(`~/.claude/settings.json` 또는 이 프로젝트의 `.claude/settings.json`)에 아래 `ask` 규칙 두 줄을 넣는다.
플러그인은 권한 규칙을 함께 실어 보낼 수 없어서 사용자가 직접 넣어야 한다.

```json
{
  "permissions": {
    "ask": [
      "Bash(*broker.py* place *)",
      "Bash(*broker.py* flatten *)"
    ]
  }
}
```

Claude Code 는 deny, ask, allow 순서로 규칙을 보므로 넓은 `allow` 규칙(예: `Bash(python *)`)이 있어도 이 두 명령은 묻는다.
자동 모드와 권한 건너뛰기 모드(bypassPermissions)에서도 묻고, `cd 폴더 && python ... place` 처럼 이어 붙인 명령도 잡는다.
묻지 않는 모드(dontAsk)에서는 묻는 대신 거절한다. 이 두 명령은 `allow` 에 넣지 않는다.
(Claude Code 권한 문서 code.claude.com/docs/en/permissions, permission-modes 로 2026-11-25 확인.)

## 토스증권 계좌 읽기 (일지)

토스증권 앱에서 직접 사고판 거래를 일지에 옮겨 적는다. 주문은 사용자가 앱에서 내고, 이 팩은 계좌를 읽기만 한다.

```bash
python trader-kr-journal/journal.py sync --dry-run    # 오늘 체결을 보여 주기만 (처음 한 번 확인용)
python trader-kr-journal/journal.py sync              # 오늘 체결을 일지에 적기
python trader-kr-journal/journal.py holdings          # 보유 주식, 손절가까지 거리, 확인할 것
```

- 쓰는 API 는 셋이고 모두 GET 이다: 계좌 목록(`/api/v1/accounts`), 보유 주식(`/api/v1/holdings`), 주문
  목록(`/api/v1/orders`, 끝난 주문과 진행 중 주문). 이 경로는 `krcommon/tossacct.py` 에만 있고, 그 파일에 POST 나
  주문·정정·취소·조건주문 경로가 들어오면 `tests/test_repo.py` 가 실패한다.
- `sync` 는 산 체결을 그날 계획(`trader-kr/plan.json` 또는 `trader-kr/today/<종목>/plan.json`)과 묶고, 계획이 없으면
  설정 `stop_rule` 이 `pct:X` 일 때 그 손절가를 적는다. 판 체결로 거래를 닫고, 청산 이유는 가격으로 짐작한다.
  손익은 토스증권이 준 실제 수수료·세금으로 잰다. 같은 주문을 두 번 적지 않는다.
- 같은 날 나눠 산 것은 평균가로 합치고, 일부만 판 것은 판 만큼 떼어 닫는다. 일지에 없는 주식(전부터 갖고 있던
  주식)을 판 것은 적지 않는다. 모의투자 기록(`trader-kr-broker`)과는 섞지 않는다.
- 토스증권 명세상 주문 목록에는 Open API 가 받는 호가(지정가·시장가·장마감지정가)로 낸 주문만 나온다. 시간외
  종가 주문은 보이지 않는다. 앱에서 낸 지정가·시장가 주문이 실제로 나오는지는 처음에 `--dry-run` 으로 확인한다.
- 계좌번호는 끝 네 자리만 찍는다. 403 `forbidden` 이 나오면 이 키에 계좌 조회 권한이 없다는 뜻이다.
- 장기 보유 주식이 같은 계좌에 있으면 `--symbol 005930` 처럼 단타 종목만 고른다.

## 시험

```bash
python -m unittest discover -s tests -v
```

네트워크 없이 돈다. GitHub Actions 가 푸시마다 리눅스·Windows·macOS 의 파이썬 3.12 와 리눅스 파이썬 3.8 에서 시험과
데모를 돌린다. 시세는 `krcommon/synth.py` 가 만드는 합성 종목 SYN001 (62 거래일, 시드 고정 무작위 걸음, 마지막 날은
10:15 에 시가 범위를 돌파하도록 정한 모양) 이고, 토스증권 서버는 `tests/fake_toss.py` 가 흉내 낸다. 가짜 서버로
토큰 저장, 401 재발급, 429 대기, 403 안내, 1분봉 페이지 넘김과 캐시, 계좌 읽기(주문 목록 쪽 넘김, 권한 없음 안내,
GET 만 보내는지), 가짜 DART 공시와 사업보고서 재무제표, 손으로 만든 16년치 일별 표(장기 투자 실험실), 그리고 스캔부터 위험 점검까지 온라인 흐름 전체를 시험한다. 시험은 실제 키 환경변수를 지우고 돈다. 스킬 문서의 예시 출력은 이 합성 자료에서 실제로 나온 값이다. 실제 시세가 아니므로 시뮬레이션 숫자에는
의미가 없다.

## 주의

- **모의일 뿐 예측이 아니다.** 원본 방식은 최근 거래일 5분봉을 서로 독립으로 다시 고른다. 그래서 같은 거래일 봉을
  30분씩 이어 붙인 묶음 재생을 나란히 보여 주고, 둘이 5%p 넘게 다르면 알린다. 과거 재적용은 120 거래일에 하고 95% 구간을
  붙인다. 구간이 본전을 포함하면 표본으로는 본전과 구별되지 않는다고 말한다. 그래도 실적, 공시, 거래정지, VI 단일가,
  상·하한가 잔량은 재료에 없으면 만들지 못한다. `DART_API_KEY` 가 있으면 그날 그 종목의 공시를 경고한다.
- **손절은 약속이 아니다.** 갭, 급락, 하한가, VI 단일가 중에는 손절가보다 나쁘게 체결되거나 체결되지 않을 수 있다.
  최대 손실은 손절가에서 체결된다고 친 값이다.
- **시세는 KRX 와 NXT 통합이다.** 토스 API 는 거래소를 골라 받을 수 없다. 접속매매 시간 밖 NXT 봉은 쓰지 않고, 일봉은
  KRX Open API 로 한국거래소 종가를 받는다. 장중 1분봉에는 같은 시간 NXT 체결도 섞여 있다.
- **세금.** 국내 상장주식 매매차익은 대주주가 아니면 보통 비과세지만 거래세는 매도마다 낸다. 세무 조언이 아니다.
- **토스증권 API 는 바뀔 수 있다.** 호출 한도와 응답 형식은 예고 없이 바뀔 수 있다. 중요한 숫자는 증권사 화면과
  대조한다.

## 파일

```
trader-kr-scanner/      SKILL.md, scan.py
trader-kr-news/         SKILL.md, news.py (관심 종목의 새 DART 공시, 시장 전체 ! 공시, 공시 원문)
trader-kr-alerts/       SKILL.md, alerts.py (손절·목표·정리 시각, 가격, % 움직임, 시각, 개장 알림)
trader-kr-notes/        SKILL.md, notes.py (markets, uswatch, study, share, basics, tg: 시장 노트 자료와 텔레그램 알림)
trader-kr-earnings/     SKILL.md, earnings.py (분기 실적, 전년 같은 분기 대비, 4분기 계산, 다음 보고서 기한)
trader-kr-insider/      SKILL.md, insider.py (임원·주요주주 소유상황보고와 거래계획보고, 원문의 거래 줄)
trader-kr-entry/        SKILL.md, entry.py
trader-kr-exit/         SKILL.md, exit.py
trader-kr-timemachine/  SKILL.md, timemachine.py
trader-kr-budget/       SKILL.md, size.py, config.example.json
trader-kr-risk/         SKILL.md, check.py
trader-kr-journal/      SKILL.md, journal.py
trader-kr-lab/          SKILL.md, lab.py, csvcheck.py (본인 백테스트 CSV 를 같은 검정에), example-returns.csv (운만 있는 합성 규칙 12개)
trader-kr-invest/       SKILL.md, invest.py (장기 전략 대 시장 기준, KRX 일별매매정보 2010년~),
                        value.py (가치 규칙 8 + 4 + 5가지, 그때 접수된 DART 사업보고서, 배당 포함, 연 1회, 전진 시험)
trader-kr-masters/      SKILL.md, masters.py (그레이엄·버핏·린치 점검표, 논지 추적. DART 재무제표 + KRX 시가총액),
                        implied.py (PER·PBR 밴드, 역DCF, 필요한 ROE)
agents/                 trader-kr-analyst.md (회사 한 장 분석 에이전트: 점검표 -> 가격의 가정 -> 논지 점검 -> 물으면 장기 전략)
trader-kr-today/        SKILL.md, today.py (다른 스킬을 시각에 맞춰 이어서 부름)
trader-kr-broker/       SKILL.md, broker.py (한국투자증권 모의투자 주문, 세 겹 승인)
krcommon/               krx.py (시장 규칙), toss.py (토스증권 시세), tossacct.py (토스증권 계좌 읽기, GET 만),
                        bars.py (1분봉 캐시, 5분봉), data.py,
                        dart.py (그날 공시), dartdoc.py (공시 원문, 개인 정보 가림), watch.py (관심 종목과 기간), financials.py (DART 사업보고서 재무제표, 시가총액), krxdata.py (KRX 공식 일봉), kis.py (한국투자증권 모의투자), keys.py (키 등록), liquidity.py (호가창),
                        doctor.py (연결 점검), demo.py (키 없이 8단계), synth.py (합성 1분봉),
                        htmlreport.py (결과 그림 화면: report.html, report.en.html, 일지 journal.html, 실험실 lab.html),
                        glance.py (실험실 결과를 질문마다 한 줄로 줄인 표),
                        csvpage.py, webcheck.py (공개용 CSV 검정 쪽: csvcheck.py 를 브라우저 안에서 돌림)
tests/                  unittest, 가짜 토스증권 서버
docs/                   demo.ko.gif, demo.en.gif, today-card.*.png (데모 출력 그림), make_demo_gif.py (그림 만들기, Pillow 필요),
                        report.ko.png, report.en.png (데모 그림 화면), social-preview.png (링크 미리보기)
.github/workflows/      tests.yml (시험과 데모, 키 없음), pages.yml (데모 그림 화면과 CSV 검정 쪽을 GitHub Pages 에, 합성 자료만)
CHANGELOG.md            판마다 바뀐 것, 숫자가 달라진 판, 쓰던 사람이 할 일
VERSIONING.md           버전 약속 초안: 1.x 동안 유지할 설정, 명령, 기록 파일
THIRD_PARTY_NOTICES.md  다른 저장소에서 옮기거나 참고한 것 (원본, 라이선스, 바꾼 것)
LICENSES/               Apache-2.0.txt (논지 추적이 옮긴 원본의 라이선스 전문)
```

## In English

The English README is [README.en.md](README.en.md). In short: seventeen Claude Code skills that check one KOSPI/KOSDAQ day
trade with numbers before you buy (scanner, entry timer, exit plan, 10,000-replay time machine, position size, risk check,
journal, strategy labs, DART filings and earnings), ported from
[Jakeschincariol/day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). Orders go only to a Korea
Investment & Securities paper account after three approvals. Try it offline with `python krcommon/demo.py --en`.

MIT. 원본 저작권 표시는 [LICENSE](LICENSE) 에 그대로 있다. 논지 추적은 anthropics/financial-services 의 thesis-tracker
(Apache-2.0) 를 옮기고 고친 것이고, 그 부분은 Apache-2.0 을 따른다. 출처와 바꾼 것은
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), 전문은 [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).
