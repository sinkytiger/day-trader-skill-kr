"""공개용 쪽 csv.html: 본인 백테스트 CSV 를 브라우저 안에서 검정한다. htmlreport.py site 가 부른다 (따로 돌리지 않는다).

계산을 자바스크립트로 다시 짜지 않는다. 방문자 브라우저가 파이썬 실행 도구 (Pyodide) 를 받아 이 저장소의 csvcheck.py 와 lab.py 를
그대로 돌린다 (webcheck.py). 오래 걸리는 검정은 작업자 (Web Worker) 여럿에 나눈다.

파일이 밖으로 나가지 않게:
  - 파일을 보낼 서버가 없고, 읽은 파일을 보내는 코드도 없다
  - 스크립트가 요청을 보낼 수 있는 곳을 같은 사이트와 실행 도구를 받는 주소 하나로 묶었다 (Content-Security-Policy. 다른 쪽으로
    옮겨 가는 것까지 막는 장치는 아니다). 작업자도 이 제한을 물려받게 blob 주소로 띄운다 (따로 받은 작업자 파일에는 이 쪽의 제한이
    걸리지 않는다)
  - 이 쪽에 적힌 스크립트 (해시로 묶음) 와 그 스크립트가 blob 으로 띄운 것만 돈다. 실행 도구는 파일마다 해시를 대조해 다르면 멈추고,
    대조한 바로 그 내용만 쓴다 (Pyodide 가 같은 파일을 다시 달라고 하면 받아 둔 것을 준다)
"""

import base64
import hashlib
import json
import os
import re

from krcommon import htmlreport
from krcommon.htmlreport import esc, tr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYODIDE = "314.0.8"
RUNTIME = "https://cdn.jsdelivr.net/pyodide/v%s/full/" % PYODIDE
RUNTIME_MB = 6                                   # 압축해서 받는 크기의 합 (2026-12 에 잰 값 6.2MB)
RUNTIME_FILES = (                                # 판을 올리면 해시도 새로 적는다. 첫 줄이 맨 먼저 돌리는 파일
    ("pyodide.js", "sha384-0Tw0jFeRF+UzB1HbzjzDi5ZNMyMclQPHmYkEquv9V+lAj/rZBHxu1c35Uq28kDPo"),
    ("pyodide.asm.mjs", "sha384-zZV4ZBUhsbFzcmaHqwfipWI/BS8YH7Duesu1Rrtyx1HRqFAyz+Mt/HRiMtNyWdwU"),
    ("pyodide.asm.wasm", "sha384-L3e25SSwmf8Q0I8qcgGD/PNkK1wyivO8lWFSko3xXQZ8uLNcYkZXJlX8LU3oVH/o"),
    ("python_stdlib.zip", "sha384-ShW1Tjb4ytDLumQGuwRa/PTLxHcN6agBzp2wIRZSJNK8tEt2QMRDnG69N58KhHqM"),
    ("pyodide-lock.json", "sha384-o8SQQvpVlZnOl04+3dFTJipKxul9GbViVusA379wlOrfHSgxbzt0yPiqCTxOiYES"))
# 브라우저 안의 파이썬이 불러 쓰는 이 저장소의 파일 전부 (tests/test_csvpage.py 가 이것만으로 도는지 본다)
MODULES = ("krcommon/__init__.py", "krcommon/bars.py", "krcommon/data.py", "krcommon/glance.py", "krcommon/htmlreport.py",
           "krcommon/krx.py", "krcommon/krxdata.py", "krcommon/toss.py", "krcommon/webcheck.py",
           "trader-kr-lab/csvcheck.py", "trader-kr-lab/lab.py")
EXAMPLE = "trader-kr-lab/example-returns.csv"
BUNDLE_OUT, EXAMPLE_OUT = "csvcheck-py.json", "example-returns.csv"
MAX_MB = 20
WORKERS = 3
SLOWER = 2.5                                     # csvcheck.seconds_guess 는 PC 의 파이썬 기준. 브라우저 안에서는 이만큼 더 걸린다 (잰 값)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def bundle():
    """{경로: 소스} JSON 글과 그 지문 (주소 뒤에 붙여 예전 판이 캐시에서 섞이지 않게)."""
    text = json.dumps({p: read(p) for p in MODULES}, ensure_ascii=False, sort_keys=True)
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


CSS = """
.pick { border: 1px dashed var(--ink3); border-radius: 4px; padding: 16px; margin: 18px 0 12px; }
.pick.over { border-color: var(--acc); background: var(--acc-bg); }
.pick label { display: block; font-weight: 700; margin-bottom: 6px; }
input, select, button { font: inherit; color: inherit; }
input[type=file] { max-width: 100%; }
.fields { display: flex; flex-wrap: wrap; gap: 12px 20px; margin: 12px 0; }
.fields > div { flex: 1 1 240px; }
.fields label { display: block; font-size: 13px; font-weight: 700; margin-bottom: 4px; }
.fields input:not([type=checkbox]), .fields select { width: 100%; padding: 7px 10px; border: 1px solid var(--ink3); border-radius: 4px;
  background: var(--bg); font-size: 16px; }
.fields small { display: block; font-size: 12px; color: var(--ink3); margin-top: 3px; }
.fields .tick { flex-basis: 100%; font-weight: 400; }
.fields .tick label { display: inline; font-weight: 400; }
button { background: var(--bg); border: 1px solid var(--ink3); border-radius: 4px; padding: 9px 18px; cursor: pointer; }
button.main { background: var(--acc); border-color: var(--acc); color: var(--bg); font-weight: 700; }
button:disabled { opacity: 0.5; cursor: default; }
button:focus-visible, input:focus-visible, select:focus-visible, summary:focus-visible { outline: 2px solid var(--acc); outline-offset: 2px; }
.go { display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0; }
#csv-state { margin: 12px 0; }
#csv-state progress { width: 100%; accent-color: var(--acc); }
#csv-error { border-left: 4px solid var(--ink); background: var(--soft); border-radius: 4px; padding: 12px 16px; }
.verdict { font-size: 17px; font-weight: 700; }
.mono { font-family: 'Cascadia Mono', Consolas, 'D2Coding', 'Noto Sans KR', 'Malgun Gothic', monospace; }
#result:focus { outline: none; }
[hidden] { display: none !important; }
@media print { form, .go, #csv-how { display: none; } }
"""

# 작업자: 파이썬을 한 번 띄워 두고 start, job, finish 를 받는다. 파일 내용은 이 안의 메모리에만 둔다.
WORKER = r"""
var ready = null, conf = null;
function get(url, hash) {
  return fetch(url, hash ? {integrity: hash} : {}).then(function (r) {
    if (!r.ok) throw new Error(r.status + ' ' + url);
    return r;
  });
}
function script(blob) { return URL.createObjectURL(new Blob([blob], {type: 'text/javascript'})); }
async function load() {
  var kept = {}, real = self.fetch;
  var files = get(conf.bundle).then(function (r) { return r.json(); });
  await Promise.all(conf.files.map(function (f) {
    return get(conf.runtime + f[0], f[1]).then(function (r) { return r.blob(); }).then(function (b) { kept[conf.runtime + f[0]] = b; });
  }));
  files = await files;
  // 여기부터는 해시를 대조해 받아 둔 것만 쓴다. 실행 도구의 다른 주소는 다시 받지 않고 멈춘다
  self.fetch = function (url, opt) {
    var u = String(url && url.url || url);
    if (kept[u]) return Promise.resolve(new Response(kept[u], {headers: {'Content-Type': /\.wasm$/.test(u) ? 'application/wasm' : 'application/octet-stream'}}));
    return u.indexOf(conf.runtime) === 0 ? Promise.reject(new Error('not checked: ' + u)) : real.call(self, url, opt);
  };
  importScripts(script(kept[conf.runtime + 'pyodide.js']));
  var core = await import(script(kept[conf.runtime + 'pyodide.asm.mjs']));
  var py = await loadPyodide({indexURL: conf.runtime, createPyodideModule: core.default});
  Object.keys(files).forEach(function (p) {
    var f = '/app/' + p;
    py.FS.mkdirTree(f.slice(0, f.lastIndexOf('/')));
    py.FS.writeFile(f, files[p]);
  });
  py.runPython("import sys; sys.path.insert(0, '/app')");
  return {py: py, web: py.pyimport('krcommon.webcheck')};
}
onmessage = async function (e) {
  var m = e.data;
  try {
    if (m.conf) conf = m.conf;
    if (!ready) ready = load();
    var p;
    try { p = await ready; } catch (x) { postMessage({id: m.id, load: true, crash: String(x && x.message || x)}); return; }
    if (m.cmd === 'start') {
      p.py.FS.writeFile('/tmp/in.csv', new Uint8Array(m.bytes));
      postMessage({id: m.id, data: JSON.parse(p.web.start('/tmp/in.csv', JSON.stringify(m.options)))});
    } else if (m.cmd === 'job') {
      var b = p.web.run(m.i), a = b.toJs();
      b.destroy();
      postMessage({id: m.id, data: a});
    } else {
      var list = p.py.toPy(m.answers), out = JSON.parse(p.web.finish(list, m.name));
      list.destroy();
      postMessage({id: m.id, data: out});
    }
  } catch (x) {
    postMessage({id: m.id, crash: String(x && x.message || x)});
  }
};
"""

MAIN = r"""
(function () {
  var C = JSON.parse(document.getElementById('csv-conf').textContent), T = C.text;
  function $(id) { return document.getElementById(id); }
  var form = $('csv-form'), file = $('csv-file'), box = $('csv-pick'), state = $('csv-state'), bar = $('csv-bar'), line = $('csv-line'),
      error = $('csv-error'), result = $('csv-result'), kind = $('csv-kind');
  var team = [], turn = 0, seq = 0, dropped = null;
  function fill(s, a) { return s.replace(/\{(\w+)\}/g, function (_, k) { return a[k]; }); }
  function full(u) { return new URL(u, location.href).href; }
  function make() {
    var url = URL.createObjectURL(new Blob([C.worker], {type: 'text/javascript'}));
    var w = new Worker(url), wait = {};
    w.ask = function (msg) {
      msg.id = ++seq;
      msg.conf = {runtime: C.runtime, files: C.files, bundle: full(C.bundle)};
      return new Promise(function (ok, no) { wait[msg.id] = [ok, no]; w.postMessage(msg); });
    };
    w.onmessage = function (e) {
      var p = wait[e.data.id];
      if (!p) return;
      delete wait[e.data.id];
      if (e.data.crash) { var x = new Error(e.data.crash); x.load = e.data.load; p[1](x); } else p[0](e.data.data);
    };
    w.onerror = function (e) {
      Object.keys(wait).forEach(function (k) { wait[k][1](new Error(e.message || 'worker')); });
      wait = {};
    };
    team.push(w);
    return w;
  }
  function drop(w) { w.terminate(); team = team.filter(function (x) { return x !== w; }); }
  function busy(on) {
    state.hidden = !on;
    $('csv-run').disabled = $('csv-example').disabled = on;
  }
  function say(text, done, all) {
    line.textContent = text;
    if (all) { bar.max = all; bar.value = done; } else bar.removeAttribute('value');
  }
  function fail(text) {
    busy(false);
    result.textContent = '';                       // 앞 파일의 답이 오류 아래 남아 있지 않게
    error.textContent = text;
    error.hidden = false;
    error.focus();
  }
  function took(s) { return s < 90 ? fill(T.seconds, {n: Math.max(5, Math.round(s / 5) * 5)}) : fill(T.minutes, {n: Math.ceil(s / 60)}); }
  function options() {
    return {en: C.en, kind: kind.value, unit: $('csv-unit').value, bench: $('csv-bench').value, tried: $('csv-tried').value,
            per_year: $('csv-year').value, as_is: $('csv-asis').checked};
  }
  // 검정들을 작업자들에 나눈다. 도우미 작업자가 못 뜨거나 멈추면 그 몫은 첫 작업자가 한다
  function spread(bytes, opt, info, my) {
    return new Promise(function (ok, no) {
      var todo = [], answers = [], done = 0, idle = false, first = team[0];
      for (var i = 0; i < info.jobs; i++) todo.push(i);
      function pull(w) {
        if (my !== turn) return;
        if (!todo.length) { if (w === first) idle = true; return; }
        var i = todo.shift();
        w.ask({cmd: 'job', i: i}).then(function (a) {
          if (my !== turn) return;
          answers[i] = a;
          done++;
          say(fill(T.testing, {done: done, all: info.jobs, rules: info.rules, dates: info.dates, time: info.time}), done, info.jobs);
          if (done === info.jobs) ok(answers); else pull(w);
        }, function (x) {
          if (my !== turn) return;
          if (w === first) { no(x); return; }
          todo.unshift(i);
          drop(w);
          if (idle) { idle = false; pull(first); }
        });
      }
      pull(first);
      for (var k = 1; k < info.workers; k++) (function (w) {
        w.ask({cmd: 'start', bytes: bytes, options: opt}).then(function (r) { if (r.ok) pull(w); }, function () { drop(w); });
      })(make());
    });
  }
  async function check(bytes, name) {
    var my = ++turn, opt = options();
    error.hidden = true;
    result.textContent = '';
    busy(true);
    say(team.length ? T.reading : T.loading);
    try {
      var first = team[0] || make();
      var info = await first.ask({cmd: 'start', bytes: bytes, options: opt});
      if (my !== turn) return;
      if (!info.ok) { fail(info.error); return; }
      info.workers = info.seconds < 3 ? 1 : Math.max(1, Math.min(C.workers, (navigator.hardwareConcurrency || 2) - 1, info.jobs));
      info.time = took(info.seconds * C.slower / info.workers + 3);
      say(fill(T.testing, {done: 0, all: info.jobs, rules: info.rules, dates: info.dates, time: info.time}), 0, info.jobs);
      var answers = await spread(bytes, opt, info, my);
      team.slice(1).forEach(drop);
      var out = await first.ask({cmd: 'finish', answers: answers, name: name});
      if (my !== turn) return;
      if (!out.ok) { fail(out.error); return; }
      busy(false);
      result.innerHTML = out.html;                 // webcheck.py 가 파일에서 온 글자를 모두 esc() 로 바꿔 넣었다
      var copy = document.createElement('button');
      copy.type = 'button';
      copy.textContent = T.copy;
      copy.addEventListener('click', function () {
        navigator.clipboard.writeText(out.text).then(function () { copy.textContent = T.copied; }, function () { copy.textContent = T.nocopy; });
      });
      var row = document.createElement('div');
      row.className = 'go';
      row.appendChild(copy);
      result.appendChild(row);
      result.dispatchEvent(new CustomEvent('kr-new', {bubbles: true}));
      $('result').focus();
    } catch (x) {
      if (my !== turn) return;
      team.slice().forEach(drop);
      var last = String(x.message).trim().split('\n').pop().slice(0, 200);
      fail(fill(x.load ? T.noload : T.crash, {why: last}));
    }
  }
  function read(f) {
    if (f.size > C.max * 1e6) { fail(T.big); return; }
    f.arrayBuffer().then(function (b) { check(b, f.name); }, function () { fail(T.unread); });
  }
  function shown() { $('csv-unit-row').hidden = kind.value !== 'money'; }
  kind.addEventListener('change', shown);
  shown();
  file.addEventListener('change', function () { dropped = null; $('csv-name').textContent = ''; });
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var f = dropped || file.files[0];
    if (f) read(f); else fail(T.nofile);
  });
  $('csv-example').addEventListener('click', function () {
    form.reset();
    dropped = null;
    $('csv-name').textContent = '';
    shown();
    fetch(full(C.example)).then(function (r) { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); })
      .then(function (b) { check(b, C.example.split('/').pop()); }, function () { fail(T.noexample); });
  });
  $('csv-stop').addEventListener('click', function () {
    turn++;
    team.slice().forEach(drop);
    busy(false);
    $('csv-run').focus();
  });
  // 쪽 아무 데나 떨어뜨려도 브라우저가 파일을 열며 이 쪽을 떠나지 않게 막는다
  ['dragover', 'drop'].forEach(function (t) { window.addEventListener(t, function (e) { e.preventDefault(); }); });
  box.addEventListener('dragover', function () { box.classList.add('over'); });
  box.addEventListener('dragleave', function () { box.classList.remove('over'); });
  box.addEventListener('drop', function (e) {
    box.classList.remove('over');
    var f = e.dataTransfer.files[0];
    if (!f) return;
    file.value = '';
    dropped = f;
    $('csv-name').textContent = f.name;
  });
  $('csv-run').disabled = $('csv-example').disabled = false;
})();
"""


def texts():
    """자바스크립트가 보이는 글."""
    return {
        "loading": tr("파이썬 실행 도구를 받는 중입니다 (처음 한 번, %dMB쯤)..." % RUNTIME_MB, "Getting the Python runtime (first time only, about %d MB)..." % RUNTIME_MB),
        "reading": tr("파일을 읽는 중입니다...", "Reading the file..."),
        "testing": tr("규칙 {rules}개, 날짜 {dates}개를 검정합니다 ({time}쯤, 기기마다 다름). 검정 {all}개 중 {done}개 끝남",
                      "Testing {rules} rules on {dates} dates (about {time}, depending on your device). {done} of {all} tests done"),
        "seconds": tr("{n}초", "{n} seconds"), "minutes": tr("{n}분", "{n} min"),
        "copy": tr("결과를 글로 복사", "Copy the result as text"), "copied": tr("복사했습니다", "Copied"),
        "nocopy": tr("복사하지 못했습니다. 아래 '글로 보기' 에서 직접 복사해 주세요", "Could not copy: open 'As plain text' and copy it by hand"),
        "nofile": tr("CSV 파일을 먼저 골라 주세요.", "Choose a CSV file first."),
        "unread": tr("파일을 읽지 못했습니다. 다시 골라 주세요.", "Could not read the file. Choose it again."),
        "noexample": tr("예시 파일을 받지 못했습니다. 인터넷 연결을 확인해 주세요.", "Could not get the example file. Check the connection."),
        "big": tr("%dMB 가 넘는 파일은 여기서 돌리지 않습니다. 아래의 명령을 써 주세요." % MAX_MB,
                  "Files over %d MB are not run here. Use the command below." % MAX_MB),
        "noload": tr("파이썬 실행 도구를 받거나 켜지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요. 오래된 브라우저거나 회사망이 cdn.jsdelivr.net 을 막아도 "
                     "이렇게 됩니다. ({why})",
                     "Could not get or start the Python runtime. Check the connection and try again. An old browser, or a network that blocks "
                     "cdn.jsdelivr.net, also causes this. ({why})"),
        "crash": tr("계산하다 멈췄습니다. 기기의 메모리가 모자라면 이렇게 됩니다. 다시 눌러 보고, 또 멈추면 아래의 명령을 써 주세요. ({why})",
                    "The calculation stopped. Running out of memory can cause this. Try again; if it stops again, use the command below. ({why})")}


def body(repo):
    field = "<div%s><label for='%s'>%s</label>%s<small>%s</small></div>"
    kinds = "".join("<option value='%s'>%s</option>" % (v, esc(x)) for v, x in (
        ("ratio", tr("수익률, 0.01 = 1%", "Returns, 0.01 = 1%")), ("pct", tr("수익률, 1 = 1%", "Returns, 1 = 1%")),
        ("equity", tr("누적 자산 곡선 (잔고)", "Equity curve (account value)")), ("money", tr("금액이나 R", "Amounts of money, or R"))))
    word = tr("칸 이름", "column name")
    out = ["<h1>%s</h1><p class='lead'>%s</p>" % (
        esc(tr("내 백테스트가 운인지 CSV 한 장으로 확인하기", "Was my backtest just luck? Check it with one CSV")),
        esc(tr("규칙을 여러 개 시험해 가장 좋은 것을 고르면, 실력이 없어도 성적은 좋아 보입니다. 여기서는 시험한 규칙 수까지 감안해, 넣은 성적이 "
               "운만으로도 나올 만한지 계산합니다. 국내 주식이 아니어도 됩니다.",
               "Try enough rules and the best one looks good even with no skill behind it. This page takes the number of rules into account and "
               "works out whether luck alone could have produced your results. Any market works.")))]
    out.append("<div class='box'>%s</div>" % esc(tr(
        "파일은 이 기기 밖으로 나가지 않습니다. 계산은 브라우저 안에서 하고, 파일을 받는 서버는 없습니다. 설치도 로그인도 필요 없습니다. 처음 돌릴 때 "
        "파이썬 실행 도구 (Pyodide, %dMB쯤) 를 cdn.jsdelivr.net 에서 받습니다." % RUNTIME_MB,
        "Your file does not leave this device. The calculation runs inside the browser and there is no server that receives the file. Nothing to "
        "install, no login. The first run downloads a Python runtime (Pyodide, about %d MB) from cdn.jsdelivr.net." % RUNTIME_MB)))
    out.append("<noscript><p class='skip'>%s</p></noscript>" % esc(tr("이 쪽은 자바스크립트가 켜져 있어야 돕니다.", "This page needs JavaScript.")))
    out.append("<form id='csv-form'><div class='pick' id='csv-pick'><label for='csv-file'>%s</label>"
               "<input type='file' id='csv-file' accept='.csv,.tsv,.txt,text/csv,text/plain'> <span id='csv-name'></span></div>" % esc(
                   tr("CSV 파일을 고르거나 여기에 끌어다 놓으세요", "Choose a CSV file, or drop it here")))
    out.append("<div class='fields'>%s%s%s</div>" % (
        field % ("", "csv-kind", esc(tr("값의 종류", "What the values are")), "<select id='csv-kind'>%s</select>" % kinds,
                 esc(tr("비용을 뺀 값이어야 합니다", "They should be after costs"))),
        field % (" id='csv-unit-row' hidden", "csv-unit", esc(tr("단위 이름", "Unit name")),
                 "<input id='csv-unit' maxlength='12' placeholder='%s'>" % esc(tr("원", "USD")), esc(tr("표에 붙여 적습니다", "Shown next to the numbers"))),
        field % ("", "csv-tried", esc(tr("모두 시험한 규칙 수", "Number of rules you tried")), "<input id='csv-tried' inputmode='numeric'>",
                 esc(tr("파일에 없는 버린 규칙까지 센 수. 비우면 파일에 든 것만 셉니다", "Count the dropped ones too. Blank: only those in the file")))))
    out.append("<details><summary>%s</summary><div class='fields'>%s%s<div class='tick'><input type='checkbox' id='csv-asis'> "
               "<label for='csv-asis'>%s</label></div></div></details>" % (
                   esc(tr("더 정하기 (기준 지수, 1년치 줄 수)", "More settings (benchmark, rows per year)")),
                   field % ("", "csv-bench", esc(tr("기준으로 뺄 칸", "Benchmark column")), "<input id='csv-bench' placeholder='%s'>" % esc(word),
                            esc(tr("모든 규칙에서 이 칸을 뺍니다 (예: 지수 수익률)", "Subtracted from every rule, for example an index"))),
                   field % ("", "csv-year", esc(tr("1년치 줄 수", "Rows per year")), "<input id='csv-year' inputmode='decimal'>",
                            esc(tr("비우면 날짜 간격으로 어림합니다", "Blank: estimated from the dates"))),
                   esc(tr("누적 수익처럼 보여도 그대로 읽기", "Read the values as returns even if they look cumulative"))))
    out.append("<div class='go'><button class='main' id='csv-run' disabled>%s</button><button type='button' id='csv-example' disabled>%s</button></div></form>" % (
        esc(tr("검정하기", "Run the tests")), esc(tr("예시 파일로 해 보기", "Try the example file"))))
    out.append("<div id='csv-state' hidden><progress id='csv-bar'></progress><p class='sub' id='csv-line' role='status'></p>"
               "<button type='button' id='csv-stop'>%s</button></div><p id='csv-error' role='alert' tabindex='-1' hidden></p><div id='csv-result'></div>" % esc(tr("그만두기", "Stop")))
    out.append("<section id='csv-how'><h2>%s</h2><pre class='mono'>%s</pre><ul>%s</ul>" % (
        esc(tr("파일 모양", "What the file looks like")),
        esc(tr("date,돌파,평균회귀,갭매매\n2026-01-02,0.0031,-0.0012,0\n2026-01-05,-0.0044,0.0027,0.0018\n...",
               "date,breakout,mean_reversion,gap\n2026-01-02,0.0031,-0.0012,0\n2026-01-05,-0.0044,0.0027,0.0018\n...")),
        "".join("<li>%s</li>" % esc(x) for x in (
            tr("첫 줄은 이름, 첫 칸은 날짜, 나머지 칸은 규칙마다 하루 수익률입니다. 한 주나 한 달에 한 줄이어도 됩니다.",
               "Names on the first line, dates in the first column, then one column of daily returns per rule. Weekly or monthly rows work too."),
            tr("30줄은 있어야 합니다 (자산 곡선은 31줄). 빈칸은 쉰 날 (0) 로 칩니다.", "At least 30 rows (31 for an equity curve). Blank cells count as idle days (0)."),
            tr("시험했다가 버린 규칙도 넣어야 합니다. 남긴 것만 넣으면 답이 실제보다 좋게 나옵니다.",
               "Include the rules you tried and dropped. With only the survivors, the answers come out too good.")))))
    out.append("<h2>%s</h2><p class='sub'>%s</p><ul>%s</ul>" % (
        esc(tr("무엇을 계산하나", "What it calculates")),
        esc(tr("저장소의 csvcheck.py 를 그대로 돌립니다. 판정은 워크포워드와 Romano-Wolf 두 가지로 하고 나머지는 참고로 보입니다. '모두 시험한 규칙 수' 를 "
               "파일보다 크게 적으면 그 수로 낸 본페로니 보정도 판정에 들어갑니다. 규칙이 하나뿐이면 고르기를 "
               "보는 검정은 빠지고, 워크포워드 대신 하루 평균을 봅니다.",
               "It runs csvcheck.py from the repository as it is. The verdict uses the walk-forward result and Romano-Wolf; the rest is for reference. "
               "If you enter more tries than the file holds, a Bonferroni check for that number also enters the verdict. "
               "With a single rule, the tests about picking are left out and the daily mean replaces the walk-forward result.")),
        "".join("<li>%s</li>" % esc(x) for x in (
            tr("워크포워드: 앞 기간에서 가장 좋은 규칙을 골라 바로 뒤 기간에 적용하면 얼마가 남나", "Walk-forward: what is left when the best rule of one period is applied to the period right after it"),
            tr("Romano-Wolf: 파일에 든 규칙을 함께 검정해도 평균이 0 보다 크다고 말할 규칙이 있나", "Romano-Wolf: whether any rule's mean is above zero when all rules in the file are tested together"),
            tr("PBO: 기간을 반으로 나눴을 때, 한쪽에서 가장 좋았던 규칙이 다른 쪽에서 중간 이하로 떨어지는 비율",
               "PBO: with the period split in half, how often the best rule on one side ranks at or below the middle on the other"),
            tr("DSR, SPA, MCS, 샤프 깎기, 알아볼 수 있는 크기", "Deflated Sharpe ratio, SPA, model confidence set, haircut Sharpe, detectable size")))))
    skill = (repo.rstrip("/") + "/blob/main/trader-kr-lab/SKILL.md") if repo else None
    out.append("<p>%s%s</p>" % (
        "<a href='lab.html'>%s</a>" % esc(tr("검정마다 그림으로 보기 (실험실 화면)", "A chart for each test (lab page)")),
        " · <a href='%s'>%s</a>" % (esc(skill), esc(tr("검증 방법과 논문", "Methods and papers (in Korean)"))) if skill else ""))
    out.append("<h2>%s</h2><p class='sub'>%s</p><pre class='mono'>%s</pre></section>" % (
        esc(tr("큰 파일은 명령으로", "For large files, use the command")),
        esc(tr("규칙이나 날짜가 많으면 PC 의 파이썬이 더 빠릅니다. 같은 코드라 답은 같습니다. 저장소를 받은 폴더에서:",
               "With many rules or dates, Python on your computer is faster. It is the same code, so the answers are the same. In the cloned repository:")),
        esc("python trader-kr-lab/csvcheck.py %s" % tr("내파일.csv", "yourfile.csv --en"))))
    return "".join(out)


def seal(text):
    """이 쪽에 적힌 스크립트의 해시로 Content-Security-Policy 를 채운다 (__CSP__ 자리)."""
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
                      for s in re.findall(r"<script>(.*?)</script>", text, re.S))
    policy = ("default-src 'none'; script-src %s blob: 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self' %s; "
              "style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'" % (hashes, RUNTIME))
    if text.count("__CSP__") != 1:
        raise htmlreport.ReportError("csv.html 의 보안 설정 자리를 찾지 못했습니다")
    return text.replace("__CSP__", policy)


def build(code, nav, repo=None, up=""):
    """csv.html 한 쪽. code 는 ko 나 en, up 은 묶음과 예시 파일이 있는 자리 (en/ 에서는 ../)."""
    with htmlreport.lang(code):
        conf = {"en": code == "en", "runtime": RUNTIME, "files": RUNTIME_FILES, "bundle": "%s%s?v=%s" % (up, BUNDLE_OUT, bundle()[1]),
                "example": up + EXAMPLE_OUT, "worker": WORKER, "workers": WORKERS, "slower": SLOWER, "max": MAX_MB, "text": texts()}
        text = htmlreport.page(
            tr("내 백테스트가 운인지 CSV 한 장으로 확인하기", "Was my backtest just luck? Check it with one CSV"),
            tr("내 CSV 검정 | 브라우저 안에서 계산", "Test your CSV | runs inside your browser"), body(repo),
            [tr("고른 CSV (이 브라우저 안에서만 읽음)", "the CSV you choose (read only inside this browser)")],
            tr("파이썬 실행 도구: Pyodide %s (MPL-2.0, github.com/pyodide/pyodide).", "Python runtime: Pyodide %s (MPL-2.0, github.com/pyodide/pyodide).") % PYODIDE,
            nav)
    head = ("<meta http-equiv='Content-Security-Policy' content=\"__CSP__\"><meta name='referrer' content='no-referrer'><style>%s</style></head>" % CSS)
    tail = "<script type='application/json' id='csv-conf'>%s</script><script>%s</script></body>" % (
        json.dumps(conf, ensure_ascii=False).replace("<", "\\u003c"), MAIN)
    return seal(text.replace("</head>", head, 1).replace("</body>", tail, 1))
