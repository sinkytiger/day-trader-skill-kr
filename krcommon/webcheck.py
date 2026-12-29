"""공개용 쪽 csv.html 이 브라우저 안에서 돌리는 부분: 본인 백테스트 CSV 를 csvcheck.py 의 계산에 그대로 넣고 결과를 HTML 로 만든다.

방문자 브라우저 안의 파이썬 (Pyodide) 이 이 파일을 불러 쓴다. 계산은 하나도 새로 하지 않는다: 읽기, 검정, 판정 문장은 모두
trader-kr-lab/csvcheck.py 의 것이고, 여기서는 오래 걸리는 검정을 작업자 여럿에 나누고 결과를 그림 화면의 표와 그림으로 옮긴다.

    start(경로, 선택)     파일을 읽고 할 일 수를 센다. 작업자마다 한 번씩 부른다 (같은 파일이면 같은 목록이 나온다)
    run(i)               i 번째 검정 하나를 돌려 답을 바이트로 준다
    finish(답들, 이름)    답을 모아 판정하고 HTML 과 글을 준다

파일에서 온 글자 (규칙 이름, 파일 이름) 는 모두 esc() 를 거쳐 HTML 에 넣는다. 표준 라이브러리만 쓴다.
"""

import json
import os
import pickle
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "trader-kr-lab")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import csvcheck  # noqa: E402
from krcommon import htmlreport  # noqa: E402
from krcommon.htmlreport import esc, tr  # noqa: E402

KINDS = ("ratio", "pct", "equity", "money")      # 값의 종류: 0.01 = 1%, 1 = 1%, 자산 곡선, 금액이나 R
# 명령줄의 선택 이름을 이 쪽의 칸 이름으로 바꾼다 (앞의 것부터)
WORDS = {
    "ko": (("누적 자산 곡선이면 --equity, 하루 수익률이 맞으면 --as-is 를 붙여 주세요",
            "누적 자산 곡선이면 '값의 종류' 를 바꾸고, 하루 수익률이 맞으면 '누적 수익처럼 보여도 그대로 읽기' 를 켜 주세요"),
           ("1 이 1% 라는 뜻이면 --unit pct, 돈이나 R 이면 --unit 원 처럼 단위 이름을 붙여 주세요",
            "1 이 1% 라는 뜻이거나 돈이나 R 이면 '값의 종류' 를 바꿔 주세요"),
           ("버린 것도 넣거나 --tried 로 모두 센 수를 적으세요", "버린 것도 넣거나 '모두 시험한 규칙 수' 를 적으세요"),
           ("(--tried)", "('모두 시험한 규칙 수')"), ("--tried 는", "'모두 시험한 규칙 수' 는"), ("--bench ", "기준으로 적은 ")),
    "en": (("Add --equity for an equity curve, or --as-is if these are returns",
            "Change the kind of values for an equity curve, or tick the box that reads them as returns anyway"),
           ("Add --unit pct if 1 means 1%, or --unit USD if these are amounts of money", "Change the kind of values if 1 means 1% or if these are amounts of money"),
           ("Add them, or give the full count with --tried", "Add them, or fill in the number of rules you tried"),
           ("(--tried)", "(fill in the number of rules you tried)"), ("--tried must", "The number of rules you tried must"),
           (" for --bench", " to use as the benchmark")),
}
STATE = {}


class _Found(Exception):
    """검정 목록을 얻으려고 계산을 멈춘다."""


def plain(text, en):
    """명령줄 선택 이름이 든 문장을 이 쪽의 말로. 파일에서 온 이름에 같은 글자가 있어도 건드리지 않게 한 번만, "--" 로 시작하는
    말은 문장 맨 앞에서만 바꾼다."""
    for a, b in WORDS["en" if en else "ko"]:
        if not a.startswith("--"):
            text = text.replace(a, b, 1)
        elif text.startswith(a):
            text = b + text[len(a):]
    return text


def number(text, low, high, whole, ko, en):
    """빈칸이면 None, 아니면 low ~ high 의 수."""
    s = str(text if text is not None else "").strip()
    if not s:
        return None
    if re.match(r"\d{1,3}(,\d{3})+$", s):          # 1,000 은 천. 1,5 는 1.5 인지 15 인지 알 수 없어 받지 않는다
        s = s.replace(",", "")
    try:
        v = int(s) if whole else float(s)
    except ValueError:
        v = None
    if v is None or not low <= v <= high:
        raise csvcheck.CheckError(ko, en)
    return v


def settings(opt):
    """화면의 칸을 csvcheck 의 선택으로."""
    kind = opt.get("kind") or "ratio"
    if kind not in KINDS:
        raise csvcheck.CheckError("값의 종류를 고르세요", "choose the kind of values")
    unit = {"pct": "pct", "money": (opt.get("unit") or "").strip()[:12] or tr("원", "USD")}.get(kind)
    return {"load": {"unit": unit, "equity": kind == "equity", "bench": (opt.get("bench") or "").strip() or None,
                     "as_is": bool(opt.get("as_is"))},
            "tried": number(opt.get("tried"), 1, 10 ** 9, True, "'모두 시험한 규칙 수' 는 1 부터 10억까지의 정수입니다",
                            "The number of rules you tried must be a whole number from 1 to 1,000,000,000"),
            "year": number(opt.get("per_year"), 1, 366, False, "'1년치 줄 수' 는 1 과 366 사이의 수입니다",
                           "Rows per year must be a number between 1 and 366")}


def guarded(fn):
    """멈춘 까닭을 {"ok": false, "error": 글} 로. 브라우저에는 JSON 글로 준다."""
    def wrapped(*args):
        try:
            return json.dumps(dict(fn(*args), ok=True), ensure_ascii=False)
        except csvcheck.CheckError as e:
            en = STATE.get("en", False)
            return json.dumps({"ok": False, "error": plain(e.en if en else str(e), en)}, ensure_ascii=False)
    return wrapped


@guarded
def start(path, options):
    opt = json.loads(options)
    STATE.clear()
    STATE["en"] = bool(opt.get("en"))
    with htmlreport.lang("en" if STATE["en"] else "ko"):
        st = settings(opt)
    doc = csvcheck.load(path, **st["load"])
    STATE.update(doc=doc, tried=st["tried"], year=st["year"])

    def stop(jobs):
        STATE["jobs"] = jobs
        raise _Found()
    try:
        csvcheck.check(doc, st["year"], st["tried"], run=stop)
    except _Found:
        pass
    S, T = len(doc["names"]), len(doc["dates"])
    return {"jobs": len(STATE["jobs"]), "rules": S, "dates": T, "seconds": csvcheck.seconds_guess(S, T, 1)}


def run(i):
    return pickle.dumps(csvcheck.run_tasks([STATE["jobs"][i]], 1)[0])


@guarded
def finish(answers, source):
    en = STATE["en"]
    res = csvcheck.check(STATE["doc"], STATE["year"], STATE["tried"], run=lambda jobs: [pickle.loads(bytes(a)) for a in answers])
    text = csvcheck.report(res, source, en)
    with htmlreport.lang("en" if en else "ko"):
        return {"html": result_html(res, text, en), "text": "\n".join(text)}


def result_html(res, text, en):
    """결과 화면. text 는 csvcheck.report 가 만든 줄들: 머리 줄과 알림, 맺음 글은 그대로 옮긴다."""
    first, last = text.index(""), len(text) - text[::-1].index("")
    word = csvcheck.PERIOD[res["period"]]
    out = ["<h2 id='result' tabindex='-1'>%s</h2>" % esc(tr("판정", "Verdict")),
           "<div class='box verdict'>%s</div>" % esc(plain(csvcheck.verdict(res, en), en)),
           "<p class='note'>%s</p>" % esc(text[0])]
    out += ["<p class='skip'>%s</p>" % esc(x) for x in text[1:first]]
    rows = csvcheck.glance_rows(res, en)
    basis = csvcheck.verdict_basis(res, en)
    out.append("<h3>%s</h3><p class='sub'>%s</p><table class='glance'><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
        esc(tr("한눈에 보기", "At a glance")),
        esc(tr("%s입니다. 줄마다 묻는 것이 달라 몇 개를 통과했는지는 세지 않습니다.",
               "%s. Each line asks something different, so there is no count of tests passed.") % (basis[:1].upper() + basis[1:])),
        "".join("<th>%s</th>" % esc(x) for x in (tr("질문", "Question"), tr("이 자료의 답", "Answer on this data"), tr("근거 숫자", "Numbers"))),
        "".join("<tr><td>%s<span class='how'>%s</span></td><td>%s</td><td>%s</td></tr>" % (
            esc(r["q"]), esc(csvcheck.METHOD[r["key"]][en]),
            ("<span class='badge pass'>%s</span>" if r["found"] else "<b>%s</b>") % esc(r["a"]), esc(r["n"])) for r in rows)))

    def tip(r):
        return tr("%s: t %+.2f, 조정 p %.3f", "%s: t %+.2f, adjusted p %.3f") % (r["rule"], r["t"], r["p_adj"])
    svg = htmlreport.rw_svg(res["rw"], tip=tip, axis_note=tr("t = %s 평균 / 표준오차 (자기상관 포함) →" % word[0],
                                                             "t = %s mean / standard error (with autocorrelation) →" % word[5]))
    if svg:
        out.append("<h3>%s</h3><p class='sub'>%s</p><div class='chart'>%s</div>" % (
            esc(tr("규칙마다 얼마나 떨어져 있나 (Romano-Wolf)", "How far each rule is from the cut-off (Romano-Wolf)")),
            esc(tr("점 하나가 규칙 하나입니다. 실력이 없어도 규칙이 많으면 몇 개는 오른쪽으로 갑니다. 초록 선은 그 몫까지 감안한 문턱입니다. "
                   "점에 마우스를 올리거나 누르면 이름이 나옵니다.",
                   "Each dot is a rule. With many rules, some land on the right by luck alone; the green line is the cut-off that allows for "
                   "that. Hover over or tap a dot for its name.")), svg))
    top = sorted(res["table"], key=lambda r: -r["sharpe_year"])[:10]
    out.append("<h3>%s</h3><p class='sub'>%s</p>%s" % (
        esc(tr("전 기간 성적", "Whole period")),
        esc(tr("고르기 전 성적이라 참고만 하세요. 연 샤프가 높은 차례입니다%s.", "Before any picking, for reference. Sorted by yearly Sharpe%s.") % (
            tr(" (앞의 %d개)", " (top %d)") % len(top) if len(res["table"]) > len(top) else "")),
        htmlreport.table([tr("규칙", "Rule"), tr("%s 평균" % word[0], "%s mean" % word[5].capitalize()), tr("연 샤프", "Yearly Sharpe"),
                          tr("성적 난 %s" % word[2], "Active %s" % word[4]), tr("홀름 보정 p", "Holm p")],
                         [[r["rule"], csvcheck.num(r["avg_R_net"], res["unit"]), "%+.2f" % r["sharpe_year"], format(r["trades"], ","),
                           "%.3f" % r["p_holm"]] for r in top], "num")))
    out.append("<h3>%s</h3><ul>%s</ul>" % (esc(tr("읽을 때 주의", "Before you rely on it")),
                                           "".join("<li>%s</li>" % esc(plain(x, en)) for x in text[last:])))
    out.append("<details><summary>%s</summary><pre class='mono' id='plain-text'>%s</pre></details>" % (
        esc(tr("글로 보기 (csvcheck.py 의 출력 그대로)", "As plain text (the output of csvcheck.py)")), esc("\n".join(text))))
    return "".join(out)
