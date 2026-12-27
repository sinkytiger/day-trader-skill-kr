#!/usr/bin/env python3
"""README 의 데모 GIF 를 실제 데모 출력으로 만든다 (합성 자료만, 네트워크·키 없음).

    python docs/make_demo_gif.py                  # docs/demo.ko.gif, docs/demo.en.gif, docs/today-card.*.png
    python docs/make_demo_gif.py --hangul 글꼴.ttf  # 한글 글꼴을 직접 고름

krcommon/demo.py 를 임시 폴더에서 돌리고 (영어판은 --en), 단계마다 출력에서 몇 줄을 골라 터미널처럼 그린다.
고르는 줄은 정규식으로 찾고, 하나라도 못 찾으면 그리지 않고 멈춘다: 그림 속 숫자는 모두 그 실행의 출력이다.
스킬은 표준 라이브러리만 쓰지만 이 스크립트는 그림을 그리려고 Pillow 가 필요하다 (pip install pillow).
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from krcommon import glance  # noqa: E402

OUT = os.path.join(ROOT, "docs")

# 색: 초록 하나 + 회색 단계
GREEN, GREEN_BG = (0x1F, 0x6B, 0x4A), (0xEA, 0xF4, 0xEE)
INK, DIM, DIMMER = (0x26, 0x26, 0x26), (0x59, 0x59, 0x59), (0xA6, 0xA6, 0xA6)
RULE, BAR, BG = (0xD9, 0xD9, 0xD9), (0xF4, 0xF4, 0xF4), (255, 255, 255)

COLS, ROWS = 110, 20
MONO_FONTS = ["C:/Windows/Fonts/consola.ttf", "/System/Library/Fonts/Menlo.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
HANGUL_FONTS = [os.path.join(ROOT, "posts", "fonts", "NotoSansKR-Regular.ttf"), "C:/Windows/Fonts/malgun.ttf",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/System/Library/Fonts/AppleSDGothicNeo.ttc"]

# 장면마다 보일 줄 (정규식, 출력 순서대로). 장면 키: 단계 번호 1~8, 8g (8단계 끝의 한눈에 보기
# 표, 고르지 않고 통째로), 8f (8단계 끝의 미래 검증), today.
PICK = {
    1: [r"^\$ ", r"종목이 .* 끝났습니다", r"^  \d\d:\d\d  SYN001"],
    2: [r"^\$ ", r"^신호 ", r"^들어간다면"],
    3: [r"^\$ ", r"^  진입 ", r"^  손절 ", r"^  목표 ", r"^  손익비 ", r"^  청산 시각 "],
    4: [r"^\$ ", r"^  목표 먼저 ", r"^  손절 먼저 ", r"^  둘 다 아님 ", r"^(손절|목표) 쪽으로 기웁니다|^본전"],
    5: [r"^\$ ", r"^  최대 손실 ", r"^수량: ", r"^주문 제안", r"^  매수 "],
    6: [r"^\$ ", r"^(PASS|BLOCK)  #1", r"^          진입 ", r"^          손절 때 손실", r"^\d+건 통과"],
    7: [r"^\$ python trader-kr-journal/journal.py close", r"^청산했습니다", r"^  늦은 진입", r"^  손절 어김"],
    8: [r"^\$ ", r"^2\. 워크포워드", r"^   20\d\d-.*고름", r"^   20\d\d-.*고름", r"^   고른 규칙이 나머지 반쪽에서 중간 이하였던 비율 \(PBO\)",
        r"^고른 규칙의 시험 기간 성적"],
    "8f": [r"^\(미래 검증: ", r"^\$ python trader-kr-lab/lab.py forward lock", r"^  20\d\d-.* 에 잠금\. ",
           r"^\$ python trader-kr-lab/lab.py forward update", r"^거래 \d+건, 비용 뺀 평균 R", r"^판정: "],
    "today": [r"^\$ ", r"^오늘 장: ", r"^스캔: ", r"^신호가 가까운", r"^1\. (PASS|BLOCK) ", r"^   손절 .* 정리",
              r"^   \d+주 = ", r"^   호가: ", r"^   재생 ", r"^통과 \d+", r"^주문은 내지 않았습니다"],
}
CAPTIONS = {
    "intro": ("키 없이 도는 데모: 합성 종목 3개, 네트워크와 키를 쓰지 않음",
              "Offline demo: three synthetic stocks, no network, no API keys"),
    1: ("1/8 스캐너: 10:15 까지 시가 범위를 넘은 차트", "1/8 Scanner: charts that broke the opening range by 10:15"),
    2: ("2/8 진입 타이머: 5분봉이 범위 위에서 끝난 순간", "2/8 Entry timer: a 5-minute bar closed above the range"),
    3: ("3/8 사기 전에 손절가, 목표가, 청산 시각부터", "3/8 Exit plan before buying: stop, target, flat-by time"),
    4: ("4/8 타임머신: 남은 장을 10,000번 다시 돌리기", "4/8 Time machine: the rest of the day replayed 10,000 times"),
    5: ("5/8 최대 손실에 맞춘 수량 (수수료, 거래세, 호가창 포함)", "5/8 Position size from the max loss, fees, tax and order book"),
    6: ("6/8 위험 점검: PASS 아니면 BLOCK", "6/8 Risk check: PASS or BLOCK"),
    7: ("7/8 거래 일지: 계획을 지켰나", "7/8 Journal: did the trade follow the plan?"),
    8: ("8/8 실험실: 비용을 내고 남는 규칙이 없으면 없다고 말한다", "8/8 Strategy lab: if no rule beats costs, it says so"),
    "8g": ("8/8 실험실의 끝: 질문마다 한 줄로 답과 근거 숫자", "8/8 The lab ends with one line per question: answer and numbers"),
    "8f": ("8/8 미래 검증: 규칙 하나를 잠그고 그 뒤 거래일에만 적용, 판정 건수도 미리 정함",
           "8/8 Forward test: one rule locked, scored only on later sessions, verdict count fixed in advance"),
    "today": ("한 번에: \"오늘 장 봐 줘\" 한마디. 주문은 내지 않는다",
              "One card for \"오늘 장 봐 줘\" (how does the market look today?). No order sent"),
}


class GifError(Exception):
    pass


def run_demo(en):
    folder = tempfile.mkdtemp(prefix="trader-kr-demo-gif-")
    args = [sys.executable, "-X", "utf8", os.path.join(ROOT, "krcommon", "demo.py"), "--dir", folder]
    if en:
        args.append("--en")
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=ROOT)
    finally:
        shutil.rmtree(folder, ignore_errors=True)     # mkdtemp 로 방금 만든 데모 폴더만 지운다
    text = p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    if p.returncode != 0:
        raise GifError("demo.py 가 종료 코드 %d 로 끝났습니다:\n%s" % (p.returncode, text[-2000:]))
    return text


def split_steps(text):
    """{1..8, '8f', 'today'}: (머리줄, 본문 줄들, 영어 줄들). 8단계는 '(미래 검증:' 줄부터 8f 로 나눈다."""
    out, key, head, body = {}, None, None, []
    lines = text.splitlines()

    def close():
        if key is not None:
            kept, en = [], []
            for x in body:
                if x.startswith("EN: ") or (en and x.startswith("    ") and kept[-1:] == [None]):
                    en.append(x)
                    if kept[-1:] != [None]:
                        kept.append(None)
                else:
                    kept.append(x)
            out[key] = (head, [x for x in kept if x is not None], en)

    for x in lines:
        m = re.match(r"^== (\d)/8 ", x)
        if m or x.startswith("== 한 번에"):
            close()
            key, head, body = (int(m.group(1)) if m else "today"), x, []
        elif key == 8 and x.startswith("(미래 검증:"):
            close()
            key, body = "8f", [x]                     # 머리줄은 8단계 그대로
        elif key is not None:
            if x.startswith("8단계와 한 번에 보기를 모두 돌렸습니다"):
                close()
                key = None
                continue
            body.append(x)
    close()
    if sorted(k for k in out if isinstance(k, int)) != list(range(1, 9)) or "8f" not in out or "today" not in out:
        raise GifError("데모 출력에서 단계를 다 찾지 못했습니다: %s" % sorted(map(str, out)))
    if "10,000번" not in out[4][0]:
        raise GifError("4단계 머리줄에 10,000번이 없습니다 (캡션과 다름): %s" % out[4][0])
    intro_en = []
    for x in lines:
        if x.startswith("== "):
            break
        if x.startswith("EN: ") or (intro_en and x.startswith("    ")):
            intro_en.append(x)
    return out, intro_en


def pick(key, body):
    """PICK 의 정규식을 차례로 찾는다. 같은 정규식이 두 번이면 그다음 줄에서 찾는다. 못 찾으면 멈춘다."""
    got, i = [], 0
    for pat in PICK[key]:
        while i < len(body) and not re.search(pat, body[i]):
            i += 1
        if i >= len(body):
            raise GifError("%s 단계에서 %r 줄을 찾지 못했습니다" % (key, pat))
        got.append(body[i])
        i += 1
    return got


def table(lines, title):
    """한눈에 보기 표: 제목 줄과 그 뒤 열 줄."""
    i = next((i for i, x in enumerate(lines) if x.strip() == title), None)
    rows = lines[i:i + 11] if i is not None else []
    if len(rows) != 11 or not all(x.strip() for x in rows):
        raise GifError("8단계 출력에서 한눈에 보기 표 (제목과 열 줄) 를 찾지 못했습니다")
    return rows


def cells(ch):
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def wrap_cells(line, cols=COLS):
    rows, cur, w = [], "", 0
    for ch in line:
        c = cells(ch)
        if w + c > cols:
            rows.append(cur)
            cur, w = "", 0
        cur += ch
        w += c
    rows.append(cur)
    return rows


class Term:
    def __init__(self, mono, hangul, scale, caption_font):
        from PIL import ImageFont
        size = 15 * scale
        self.scale = scale
        self.mono = ImageFont.truetype(mono, size)
        self.hangul = ImageFont.truetype(hangul, size + scale)
        self.cap = ImageFont.truetype(caption_font, 15 * scale)
        self.small = ImageFont.truetype(caption_font, 12 * scale)
        self.cw = self.mono.getlength("M")
        self.lh = 21 * scale
        self.pad = 18 * scale
        self.top = 34 * scale
        self.capbar = 46 * scale
        self.w = int(round(2 * self.pad + COLS * self.cw))
        self.h = int(self.top + 2 * self.pad + ROWS * self.lh + self.capbar)

    @staticmethod
    def style(line, in_en):
        """(글자색, 굵게?, 바탕색) 를 줄마다 고른다."""
        if line.startswith("== "):
            return GREEN, True, None
        if in_en:
            return GREEN, False, GREEN_BG
        if line.startswith("$ "):
            return DIM, False, None
        if re.match(r"^\(\d+\.\d초, 종료 코드", line):
            return DIMMER, False, None
        return INK, False, None

    def frame(self, lines, caption, title):
        from PIL import Image, ImageDraw
        s = self.scale
        im = Image.new("RGB", (self.w, self.h), BG)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, self.w - 1, self.top], fill=BAR)
        for k in range(3):
            cx = self.pad + k * 16 * s
            d.ellipse([cx, self.top / 2 - 5 * s, cx + 10 * s, self.top / 2 + 5 * s], fill=RULE)
        d.text((self.pad + 60 * s, self.top / 2), title, font=self.small, fill=DIM, anchor="lm")
        d.line([0, self.top, self.w, self.top], fill=RULE, width=s)
        y = self.top + self.pad
        in_en = False
        if len(lines) > ROWS:
            raise GifError("한 화면에 %d줄이 넘습니다 (%d줄): %s" % (ROWS, len(lines), lines[0]))
        for raw in lines:
            if raw.startswith("EN: "):
                in_en = True
            elif not raw.startswith("    "):
                in_en = False
            color, bold, band = self.style(raw, in_en)
            if band:
                d.rectangle([self.pad - 6 * s, y, self.w - self.pad + 6 * s, y + self.lh], fill=band)
            x = self.pad
            for ch in raw:
                c = cells(ch)
                font = self.hangul if c == 2 or ord(ch) > 0x2E7F else self.mono
                gx = x + max(0.0, (c * self.cw - font.getlength(ch)) / 2) if font is self.hangul else x
                d.text((gx, y + self.lh / 2), ch, font=font, fill=color, anchor="lm")
                if bold:
                    d.text((gx + 0.6 * s, y + self.lh / 2), ch, font=font, fill=color, anchor="lm")
                x += c * self.cw
            y += self.lh
        # 캡션 띠: 연한 초록 바탕, 왼쪽 초록 세로줄
        cy = self.h - self.capbar
        d.rectangle([0, cy, self.w, self.h], fill=GREEN_BG)
        d.rectangle([0, cy, 5 * s, self.h], fill=GREEN)
        d.text((self.pad + 4 * s, cy + self.capbar / 2), caption, font=self.cap, fill=GREEN, anchor="lm")
        d.rectangle([0, 0, self.w - 1, self.h - 1], outline=RULE, width=s)
        return im


def screen_rows(lines):
    rows = []
    for x in lines:
        rows.extend(wrap_cells(x))
    return rows


def build(text, lang, term, en):
    steps, intro_en = split_steps(text)
    li = 0 if lang == "ko" else 1
    title = "python krcommon/demo.py%s   |   %s" % (" --en" if en else "", ("합성 자료, 실제 시세 아님",
                                                                     "synthetic data, not market prices")[li])
    frames = []        # (image, ms)
    last = {}

    def add(lines, cap, ms):
        last.update(lines=list(lines), cap=cap, title=title)
        frames.append((term.frame(screen_rows(lines), cap, title), ms))

    cmd = "$ python krcommon/demo.py" + (" --en" if en else "")
    cap = CAPTIONS["intro"][li]
    for n in range(2, len(cmd) + 1, 2):
        add([cmd[:n]], cap, 45)
    add([cmd], cap, 400)
    first = text.splitlines()[0]
    add([cmd, first] + intro_en, cap, 2600 if en else 1600)

    for key in list(range(1, 9)) + ["8f", "today"]:
        head, body, en_lines = steps[key]
        if key == 8 and en:                   # 영어 요약의 표는 다음 장면에
            grid = table(en_lines, glance.TITLE[1])
            en_lines = en_lines[:en_lines.index(grid[0])]
        elif key == 8:
            grid = table(body, glance.TITLE[0])
        chosen = pick(key, body)
        cap = CAPTIONS[key][li]
        if key != "8f":                       # 8f 는 8단계 머리줄을 이어 쓴다
            add([head], cap, 300)
        shown = [head] + chosen + ([""] + en_lines if en and en_lines else [])
        hold = {8: 4500, "8f": 4500, "today": 6000}.get(key, 2700 if en else 1600)
        add(shown, cap, hold)
        if key == 8:
            add([head, ""] + grid, CAPTIONS["8g"][li], 6500)
    return frames, last


def save_gif(frames, path):
    from PIL import Image
    # 모든 장면에 같은 팔레트: 여러 장면을 이어 붙여 한 번에 줄인다
    sample = [im for im, _ in frames[:: max(1, len(frames) // 12)]] + [frames[-1][0]]
    w, h = sample[0].size
    sheet = Image.new("RGB", (w, h * len(sample)), BG)
    for k, im in enumerate(sample):
        sheet.paste(im, (0, h * k))
    pal = sheet.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im, _ in frames]
    q[0].save(path, save_all=True, append_images=q[1:], duration=[ms for _, ms in frames], loop=0,
              optimize=True, disposal=1)


def first_font(paths, what):
    for p in paths:
        if p and os.path.isfile(p):
            return p
    raise GifError("%s 글꼴을 찾지 못했습니다. --%s 로 주세요" % (what, what))


def main(argv=None):
    ap = argparse.ArgumentParser(description="실제 데모 출력으로 README 의 GIF 와 PNG 를 만든다 (Pillow 필요).")
    ap.add_argument("--mono", help="영문 고정폭 글꼴 (기본: Consolas, Menlo, DejaVu Sans Mono 순서로 찾음)")
    ap.add_argument("--hangul", help="한글 글꼴 (기본: posts/fonts/NotoSansKR-Regular.ttf, 맑은 고딕 순서로 찾음)")
    ap.add_argument("--out", default=OUT, help="저장할 폴더 (기본 docs/)")
    a = ap.parse_args(argv)
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Pillow 가 필요합니다: pip install pillow", file=sys.stderr)
        return 1
    try:
        mono = first_font([a.mono] + MONO_FONTS, "mono")
        hangul = first_font([a.hangul] + HANGUL_FONTS, "hangul")
        os.makedirs(a.out, exist_ok=True)
        for lang, en in (("ko", False), ("en", True)):
            text = run_demo(en)
            frames, last = build(text, lang, Term(mono, hangul, 1, hangul), en)
            gif = os.path.join(a.out, "demo.%s.gif" % lang)
            save_gif(frames, gif)
            png = os.path.join(a.out, "today-card.%s.png" % lang)
            big = Term(mono, hangul, 2, hangul)
            big.frame(screen_rows(last["lines"]), last["cap"], last["title"]).save(png, optimize=True)
            print("%s: 장면 %d개, %.0f초, %d KB / %s" % (
                os.path.relpath(gif, ROOT), len(frames), sum(ms for _, ms in frames) / 1000.0,
                os.path.getsize(gif) // 1024, os.path.relpath(png, ROOT)))
    except GifError as e:
        print("make_demo_gif.py: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
