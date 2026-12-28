"""Single-stroke hand lettering from the Hershey fonts.  OWNER: Team F.

Comic lettering is drawn, not typeset: each glyph is a handful of pen strokes
in a natural order and direction (verticals pulled down, horizontals left to
right), with a little per-glyph jitter in angle, size and baseline.

    lay = layout("WHERE WERE YOU, BRIAN?", size=2.6, width=30)   # Layout
    letter(cv, "HELLO", (20, 30), size=3, align="center")
    font("futural").text_width("ABC", 3.0)

Fonts (vendored public-domain data, inkwell/draw/fonts/*.jhf): futural (default,
comic sans-serif), futuram (duplex, bolder), rowmans, rowmand, timesr, timesrb,
timesi, scripts, cursive, gothiceng, greek. Markup: *word* = bold emphasis
(heavier pen, slight slant). Use '\\n' for forced line breaks.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import geom

FONT_DIR = Path(__file__).with_name("fonts")
KERN = {("A", "V"): -0.12, ("V", "A"): -0.12, ("A", "W"): -0.08, ("W", "A"): -0.08,
        ("A", "T"): -0.1, ("T", "A"): -0.1, ("L", "T"): -0.12, ("L", "Y"): -0.12,
        ("L", "V"): -0.1, ("Y", "A"): -0.1, ("A", "Y"): -0.1, ("P", "A"): -0.06,
        ("F", "A"): -0.06, ("T", "O"): -0.04, ("O", "T"): -0.04, ("L", "'"): -0.15,
        ("T", ","): -0.1, ("T", "."): -0.1, ("Y", "."): -0.1, ("Y", ","): -0.1,
        ("V", ","): -0.08, ("V", "."): -0.08, ("W", "."): -0.06, ("P", "."): -0.08}


@dataclass
class Glyph:
    strokes: list            # list of (N, 2) arrays in font units, y down
    left: int
    right: int

    @property
    def advance(self):
        return self.right - self.left


class Font:
    def __init__(self, name="futural"):
        self.name = name
        self.glyphs = {}
        cap = base = None
        code = 32
        for line in (FONT_DIR / f"{name}.jhf").read_text().splitlines():
            if not line.strip():
                continue
            if line[0] == "#":
                import json
                meta = json.loads(line[1:])
                cap = meta.get("define_cap_line", cap)
                base = meta.get("define_base_line", base)
                continue
            left, right = ord(line[8]) - 82, ord(line[9]) - 82
            strokes = []
            for s in line[10:].split(" R"):
                s = s.strip("\n")
                if len(s) >= 2:
                    pts = [(ord(s[i]) - 82, ord(s[i + 1]) - 82) for i in range(0, len(s) - 1, 2)]
                    strokes.append(np.array(pts, float))
            self.glyphs[chr(code)] = Glyph(strokes, left, right)
            code += 1
        self.cap = cap if cap is not None else -12
        self.base = base if base is not None else 9
        if cap is None:                                   # measure from 'H'
            H = self.glyphs.get("H")
            if H and H.strokes:
                a = np.vstack(H.strokes)
                self.cap, self.base = a[:, 1].min(), a[:, 1].max()
        self._seat_punctuation()
        if "\u2212" not in self.glyphs and "+" in self.glyphs:   # true minus = the plus's crossbar
            g = self.glyphs["+"]
            bars = [s for s in g.strokes if len(s) >= 2 and abs(s[-1, 1] - s[0, 1]) < 1e-6]
            self.glyphs["\u2212"] = Glyph(bars or g.strokes[:1], g.left, g.right)

    def _seat_punctuation(self):
        """Seat the low dots of . , : ; on the baseline and give single-stroke commas a real tail.

        In the vendored futural, timesr and cursive data those dots float 3 units above the
        baseline, and the comma's tail stops at the baseline, so in ink a comma reads as a
        raised period ("WAKE, BRIAN." printed as "WAKE. BRIAN."). Advances are unchanged.
        """
        p = self.glyphs.get(".")
        if not p or not p.strokes:
            return
        dy = float(self.base) - max(float(s[:, 1].max()) for s in p.strokes)
        zone = float(self.base) - 7.0                    # strokes entirely below: low dots/tails
        for ch in ".,:;":
            g = self.glyphs.get(ch)
            if not g or not g.strokes:
                continue
            strokes = [s.copy() for s in g.strokes]
            if dy > 0.5:
                for s in strokes:
                    if float(s[:, 1].min()) >= zone - dy:
                        s[:, 1] += dy
            if ch in ",;":
                low = [i for i, s in enumerate(strokes) if float(s[:, 1].min()) >= zone]
                if len(low) == 1:                        # single-stroke comma: dot loop + tail
                    s = strokes[low[0]]
                    dot_bottom = float(self.base)
                    loop = s[s[:, 1] <= dot_bottom + 1e-6]
                    if len(loop) >= 3:
                        xr = float(loop[:, 0].max())
                        b = float(self.base)
                        tail = np.array([[xr, b + 1.4], [xr - 0.6, b + 3.6], [xr - 2.0, b + 5.6]])
                        strokes[low[0]] = np.vstack([loop, tail])
            self.glyphs[ch] = Glyph(strokes, g.left, g.right)

    @property
    def cap_height(self):
        return float(self.base - self.cap)

    def glyph(self, ch):
        return self.glyphs.get(ch) or self.glyphs.get(ch.upper()) or self.glyphs["?"]

    def text_width(self, text, size, tracking=0.06):
        sc = size / self.cap_height
        w = 0.0
        prev = None
        for ch in text:
            g = self.glyph(ch)
            w += g.advance * sc + tracking * size
            if prev is not None:
                w += KERN.get((prev, ch), 0.0) * size
            prev = ch
        return max(0.0, w - tracking * size)


@lru_cache(maxsize=None)
def font(name="futural") -> Font:
    return Font(name)


@dataclass
class Line:
    words: list              # [(word, bold)]
    width: float
    y: float                 # baseline offset from block top
    x: float = 0.0           # left offset from block left


@dataclass
class Layout:
    lines: list
    size: float
    leading: float
    width: float
    height: float
    font: str

    def line_extents(self):
        """[(x0, x1, y_top, y_base)] per line, block-local (top-left origin)."""
        return [(ln.x, ln.x + ln.width, ln.y - self.size, ln.y) for ln in self.lines]


def _tokens(text):
    """'HELLO *THERE* you' -> [('HELLO', False), ('THERE', True), ('YOU', False)], '\\n' kept."""
    out = []
    for part in re.split(r"(\*[^*]+\*)", text):
        bold = part.startswith("*") and part.endswith("*") and len(part) > 2
        part = part[1:-1] if bold else part
        for i, chunk in enumerate(part.split("\n")):
            if i:
                out.append(("\n", False))
            out.extend((w, bold) for w in chunk.split())
    return out


def _word_width(f, word, size, bold, tracking):
    """Width of a word exactly as letter() spaces it (bold advances are 6% wider)."""
    w = f.text_width(word, size, tracking)
    if bold:
        sc = size / f.cap_height
        w += 0.06 * sum(f.glyph(ch).advance for ch in word) * sc
    return w


def layout(text, size=2.6, width=None, leading=1.55, fnt="futural", align="center",
           shape="balloon", upper=True, tracking=0.06):
    """Break text into lines. shape='balloon' balances the lines into a lens shape
    (widest in the middle, as letterers do; `width` is a target there); 'block' fills to
    `width`, which is a HARD limit: no line is wider (E02; it could overrun by 15%).
    Only a single word wider than `width` still overruns, on a line of its own (warned).
    Line widths are measured exactly as letter() spaces the words."""
    f = font(fnt)
    toks = [(w.upper() if upper else w, b) for w, b in _tokens(text)]
    space = f.glyph(" ").advance * size / f.cap_height * 0.8
    gap = space + tracking * size            # letter() advances the word's last tracking too
    ww = [_word_width(f, w, size, b, tracking) if w != "\n" else 0 for w, b in toks]
    total = sum(ww) + gap * max(0, len(toks) - 1)
    if width is None:
        # aim for a pleasant balloon: about 1.9:1 wide-to-tall text block
        n_est = max(1, round(math.sqrt(total * size * leading / 1.9) / (size * leading)))
        width = max(max(ww) if ww else size, total / n_est * 1.12)
    elif shape == "block":
        wide = [t for (t, b), w in zip(toks, ww) if t != "\n" and w > width + 1e-9]
        if wide:
            import warnings
            warnings.warn(f"lettering.layout: {wide[0]!r} ({max(ww):.2f} mm) is wider than the "
                          f"block width {width:.2f} mm; it overruns on a line of its own", stacklevel=2)

    # split by forced breaks, then DP within each paragraph
    paras, cur = [], []
    for t, w in zip(toks, ww):
        if t[0] == "\n":
            paras.append(cur)
            cur = []
        else:
            cur.append((t, w))
    paras.append(cur)
    lines_words = []
    for para in paras:
        if not para:
            continue
        lines_words.extend(_break(para, width, gap, shape))
    lines = []
    lh = size * leading
    for i, lw in enumerate(lines_words):
        wsum = sum(w for _, w in lw) + gap * (len(lw) - 1)
        lines.append(Line([t for t, _ in lw], wsum, size + i * lh))
    bw = max((ln.width for ln in lines), default=0.0)
    for ln in lines:
        ln.x = (bw - ln.width) / 2 if align == "center" else (bw - ln.width if align == "right" else 0.0)
    height = size + lh * (len(lines) - 1) if lines else 0.0
    return Layout(lines, size, leading, bw, height, fnt)


def _break(items, width, space, shape):
    n = len(items)
    pre = np.concatenate([[0.0], np.cumsum([w for _, w in items])])
    hard = shape == "block"

    def wid(i, j):
        return pre[j] - pre[i] + space * (j - i - 1)

    best = {n: (0.0, [])}
    # number of lines target for shape weighting
    total = wid(0, n)
    nl = max(1, int(math.ceil(total / max(width, 1e-6))))
    for i in range(n - 1, -1, -1):
        bc, bl = 1e18, None
        for j in range(i + 1, n + 1):
            w = wid(i, j)
            if j > i + 1 and w > (width + 1e-9 if hard else width * 1.15):
                break
            k = len(best[j][1])          # lines after this one
            idx = nl - 1 - k             # rough index of this line
            if shape == "balloon" and nl > 1:
                u = (idx + 0.5) / nl * 2 - 1
                target = width * math.sqrt(max(0.15, 1 - 0.55 * u * u))
            else:
                target = width
            cost = ((target - w) / max(width, 1e-6)) ** 2 * 10 + (0 if j == n or shape == "balloon" else 0)
            if w > width:
                cost += ((w - width) / width) ** 2 * 60
            c = cost + best[j][0]
            if c < bc:
                bc, bl = c, [items[i:j]] + best[j][1]
        best[i] = (bc, bl)
    return best[0][1]


def _natural(stroke):
    """Draw straight strokes the way a hand does: down, and left-to-right."""
    a, b = stroke[0], stroke[-1]
    d = b - a
    if len(stroke) <= 3:
        if abs(d[1]) > abs(d[0]) * 0.6:
            return stroke if d[1] > 0 else stroke[::-1]
        return stroke if d[0] > 0 else stroke[::-1]
    return stroke


def letter(cv, text, at, size=2.6, fnt="futural", align="left", width=None, leading=1.55,
           tool="letter", bold_tool=None, F=0.45, jitter=1.0, upper=True, shape="block",
           slant=0.0, layout_obj=None, hand="letterer", tracking=0.06, clip=False):
    """Letter text with the hand model. `at` = top-left of the block (align='left') or
    top-centre (align='center'). Returns the Layout (block size in .width/.height)."""
    lay = layout_obj or layout(text, size, width, leading, fnt, align, shape, upper, tracking)
    f = font(lay.font)
    sc = lay.size / f.cap_height
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 101 + pg._sid)
    ax, ay = at
    if align == "center":
        ax -= lay.width / 2
    space = f.glyph(" ").advance * sc * 0.8
    for ln in lay.lines:
        x = ax + ln.x
        base_y = ay + ln.y
        for wi, (word, bold) in enumerate(ln.words):
            prev = None
            sl = math.tan(math.radians(12.0 if bold else slant))
            for ch in word:
                g = f.glyph(ch)
                if prev is not None:
                    x += KERN.get((prev, ch), 0.0) * lay.size
                prev = ch
                rot = rng.normal(0, 1.2 * jitter)
                s = sc * (1 + rng.normal(0, 0.025 * jitter))
                dy = rng.normal(0, 0.04 * jitter * lay.size / 2.6)
                cos, sin = math.cos(math.radians(rot)), math.sin(math.radians(rot))
                for st in g.strokes:
                    p = (st - [g.left, f.base]) * s                # origin at glyph left, baseline
                    p[:, 0] -= p[:, 1] * sl                       # italic shear (y up negative)
                    p = np.column_stack([cos * p[:, 0] - sin * p[:, 1], sin * p[:, 0] + cos * p[:, 1]])
                    p += [x, base_y + dy]
                    p = _natural(p)
                    if len(p) == 1:
                        p = np.vstack([p, p + [0.02, 0]])
                    dense = geom.resample(p, 0.12) if len(p) > 2 else geom.resample(p, 0.15)
                    cv.stroke(dense, tool=(bold_tool or "letter_bold") if bold else tool,
                              F=F * (1.15 if bold else 1.0), taper=(0.15, 0.25), hand=hand,
                              overshoot=0.0, hook=0.0, clip=clip)
                x += g.advance * sc * (1.06 if bold else 1.0) + tracking * lay.size
            x += space
    return lay


def ensure_bold_tool(pg):
    if "letter_bold" not in pg.tools and "letter_bold" not in pg.rack:
        pg.rack["letter_bold"] = ("rapido-050", {})


# ----------------------------------------------------------- reserved (white) text
def _glyph_strokes(f, ch):
    """Strokes of a character; the true minus (U+2212) is the plus sign's crossbar."""
    if ch == "\u2212":
        g = f.glyph("+")
        bars = [s for s in g.strokes if len(s) >= 2 and abs(s[-1, 1] - s[0, 1]) < 1e-6]
        return (bars or g.strokes[:1]), g
    g = f.glyph(ch)
    return g.strokes, g


def text_strokes(text, at, size=2.6, fnt="futural", align="left", mono=None, tracking=0.06,
                 jitter=0.0, seed=0, upper=False, *, providence=None):
    """Place one line of text as polylines (page or panel mm), without drawing it.

    at: (x, baseline y) for align='left', (centre x, baseline y) for 'center'.
    mono: a fixed advance in mm (typewriter grid) instead of the font's widths.
    jitter: per-character strike variation (baseline drift +-0.15 mm at 1.0).
    Returns (strokes, (x0, x1)): a list of (N, 2) arrays and the line's extent."""
    f = font(fnt)
    sc = size / f.cap_height
    txt = text.upper() if upper else text
    from ..providence import resolve
    rng = resolve(providence).rng(seed, "type")
    if mono:
        width = mono * len(txt)
    else:
        width = f.text_width(txt.replace("\u2212", "+"), size, tracking)
    x = at[0] - (width / 2 if align == "center" else (width if align == "right" else 0.0))
    x_start, out = x, []
    for ch in txt:
        strokes, g = _glyph_strokes(f, ch)
        adv = mono if mono else g.advance * sc + tracking * size
        gx = x + (mono - g.advance * sc) / 2 if mono else x
        dy = rng.normal(0, 0.15 * jitter) if jitter else 0.0
        for st in strokes:
            p = (st - [g.left, f.base]) * sc
            p = p + [gx, at[1] + dy]
            out.append(p if len(p) > 1 else np.vstack([p, p + [0.02, 0]]))
        x += adv
    return out, (x_start, x)


def text_region(text, at, size=2.6, weight=None, fnt="futural", align="left", mono=None,
                tracking=0.06, jitter=0.0, seed=0, upper=False, res=0.03, *, providence=None):
    """Region covered by the letters' strokes, `weight` mm wide (default 13% of the cap
    height). Subtract it from a black to REVERSE text out of it (white is paper):

        letters = lettering.text_region("GO. DON'T WAKE, BRIAN.", (75, 20), 7, align="center")
        panel.spot(Region.rect(0, 0, panel.w, panel.h) - letters, tool="bigbrush",
                   outline_tool="crow")
    """
    from PIL import Image, ImageDraw
    from ..providence import resolve
    impression = resolve(providence)
    strokes, _ = text_strokes(text, at, size, fnt, align, mono, tracking, jitter, seed, upper,
                              providence=impression)
    w = weight if weight is not None else 0.13 * size
    if not strokes:
        return geom.Region.nothing()
    allp = np.vstack(strokes)
    pad = w + 0.2
    x0, y0 = allp[:, 0].min() - pad, allp[:, 1].min() - pad
    x1, y1 = allp[:, 0].max() + pad, allp[:, 1].max() + pad
    W, H = int(math.ceil((x1 - x0) / res)) + 1, int(math.ceil((y1 - y0) / res)) + 1
    im = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(im)
    rng = impression.rng(seed + 7, "type-weight")
    for st in strokes:
        q = [((px - x0) / res, (py - y0) / res) for px, py in st]
        ww = w * (1 + (rng.uniform(-0.12, 0.12) if jitter else 0.0))
        r = max(1, int(round(ww / res)))
        d.line(q, fill=1, width=r)
        for qx, qy in (q[0], q[-1]):                      # round caps
            d.ellipse([qx - r / 2, qy - r / 2, qx + r / 2, qy + r / 2], fill=1)
    return geom.Mask(np.array(im, bool), x0, y0, res)
