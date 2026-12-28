"""Balloons, captions and SFX.  OWNER: Team F.

Each call letters its text, draws the container around it, and **reserves** the
container's area on the canvas so art drawn on that canvas (before or after)
is clipped away underneath, as on a lettered board.

    balloon(cv, "IT'S MOTHER'S DAY.", at=(40, 20), tail=(52, 45))
    thought(cv, "...I almost lost him.", at=(30, 18), tail=(40, 40))
    burst(cv, "BRIAN!!", at=(60, 25), tail=(70, 50))
    caption(cv, "MAY 8, 2005. I-70 MEDIAN.", at=(4, 4))
    sfx(cv, "KRASSH", at=(20, 60), size=16, fill="black", shadow=(1.2, 1.0))
"""
from __future__ import annotations

import math

import numpy as np

from . import geom, lettering
from .geom import Region


def _fit_ellipse(lay, pad):
    """Smallest-area ellipse (a, b) around the line boxes of a layout, centred on the block."""
    H = lay.height
    boxes = []
    for x0, x1, yt, yb in lay.line_extents():
        hw = (x1 - x0) / 2 + pad
        for y in (yt - pad * 0.55 - H / 2, yb + pad * 0.55 - H / 2):
            boxes.append((hw, y))
    best = None
    for b in np.linspace(H / 2 + pad * 0.9, H / 2 * 2.6 + pad * 2.5, 60):
        a = 0.0
        ok = True
        for hw, y in boxes:
            q = 1 - (y / b) ** 2
            if q <= 0.05:
                ok = False
                break
            a = max(a, hw / math.sqrt(q))
        if not ok:
            continue
        a = max(a, b * 1.05)
        score = a * b * (1 + 0.15 * max(0, a / b - 2.6))
        if best is None or score < best[0]:
            best = (score, a, b)
    _, a, b = best
    return a, b


def _ell_pt(c, a, b, t):
    return np.array([c[0] + a * math.cos(t), c[1] + b * math.sin(t)])


def _tail_geom(c, a, b, tail, base=None, curve=0.25):
    tip = np.asarray(tail, float)
    v = tip - c
    th = math.atan2(v[1] / b, v[0] / a)
    r_at = math.hypot(a * math.cos(th), b * math.sin(th))
    bw = base or max(1.8, 0.22 * min(a, b) * 2)
    dth = min(0.6, bw / 2 / max(r_at, 1e-6))
    pa, pb = _ell_pt(c, a, b, th - dth), _ell_pt(c, a, b, th + dth)
    # curved tail: both edges bow the same way (a swept wedge)
    m = (pa + pb) / 2
    d = tip - m
    nrm = np.array([-d[1], d[0]]) * curve
    left = geom.quad(pa, (pa + tip) / 2 + nrm * 0.6, tip, 0.2)
    right = geom.quad(tip, (pb + tip) / 2 + nrm * 0.6, pb, 0.2)
    return th, dth, pa, pb, left, right


def balloon(cv, text, at, tail=None, size=2.6, width=None, tool="tech", F=0.45, fnt="futural",
            pad=None, tail_base=None, tail_curve=0.25, letter_tool="letter", dashed=False,
            halo=0.25, guide=False, F_text=0.42):
    """Speech balloon centred at `at`, tail pointing at `tail` (the speaker's mouth).
    dashed=True: whisper balloon. Returns the reserved Region."""
    lettering.ensure_bold_tool(cv.page)
    lay = lettering.layout(text, size, width, fnt=fnt, shape="balloon")
    pad = pad if pad is not None else size * 0.75
    a, b = _fit_ellipse(lay, pad)
    c = np.asarray(at, float)
    lettering.letter(cv, text, (c[0], c[1] - lay.height / 2), size=size, fnt=fnt, align="center",
                     layout_obj=lay, tool=letter_tool, F=F_text)
    ring = geom.ellipse(c, a, b, 0, 0, 360, step=0.25)
    reg = Region.poly(ring[:-1])
    if tail is not None:
        th, dth, pa, pb, left, right = _tail_geom(c, a, b, tail, tail_base, tail_curve)
        arc = geom.ellipse(c, a, b, 0, math.degrees(th + dth), math.degrees(th - dth) + 360, 0.25)
        _outline(cv, arc, tool, F, dashed, guide)
        cv.stroke(np.vstack([left, right[1:]]), tool=tool, F=F, taper=(0.2, 0.2), clip=False)
        reg = reg | Region.poly(np.vstack([left, right[1:]]))
    else:
        t0 = cv.page._rand(0, 360)
        _outline(cv, geom.ellipse(c, a, b, 0, t0, t0 + 368, 0.25), tool, F, dashed, guide)
    cv.reserve(reg.inset(-halo) if halo else reg)
    return reg


def _outline(cv, arc, tool, F, dashed=False, guide=False):
    if dashed:
        s = geom.cumlen(arc)
        L, dash = s[-1], 1.6
        k = 0.0
        while k < L:
            sel = (s >= k) & (s <= k + dash)
            if sel.sum() >= 2:
                cv.stroke(arc[sel], tool=tool, F=F, taper=(0.3, 0.3), clip=False)
            k += dash * 1.9
        return
    L = geom.length(arc)
    n = 1 if (guide or L < 45) else 2
    s = geom.cumlen(arc)
    for i in range(n):
        lo, hi = L * i / n - (0.8 if i else 0), L * (i + 1) / n + (0.8 if i < n - 1 else 0)
        sel = (s >= lo) & (s <= hi)
        cv.stroke(arc[sel], tool=tool, F=F, taper=(0.25, 0.25), clip=False,
                  mode="guide" if guide else "free")


def thought(cv, text, at, tail=None, size=2.6, width=None, tool="tech", F=0.4, fnt="futural",
            bumps=None, letter_tool="letter", halo=0.25):
    """Cloud-shaped thought balloon with a trail of shrinking bubbles toward `tail`."""
    lay = lettering.layout(text, size, width, fnt=fnt, shape="balloon")
    a, b = _fit_ellipse(lay, size * 0.85)
    c = np.asarray(at, float)
    lettering.letter(cv, text, (c[0], c[1] - lay.height / 2), size=size, fnt=fnt, align="center",
                     layout_obj=lay, tool=letter_tool)
    per = math.pi * (a + b)
    n = bumps or max(8, int(per / max(3.2, 0.5 * min(a, b))))
    rng = np.random.default_rng(cv.page.seed * 19 + cv.page._sid)
    ts = np.sort((np.arange(n) + rng.uniform(-0.2, 0.2, n)) / n * 2 * math.pi)
    ring = []
    for i in range(n):
        t0, t1 = ts[i], ts[(i + 1) % n] + (2 * math.pi if i == n - 1 else 0)
        p0, p1 = _ell_pt(c, a, b, t0), _ell_pt(c, a, b, t1)
        mid = _ell_pt(c, a * 1.0, b * 1.0, (t0 + t1) / 2)
        out = (mid - c) / max(np.hypot(*(mid - c)), 1e-9)
        bulge = np.hypot(*(p1 - p0)) * 0.42
        bump = geom.quad(p0, mid + out * bulge * 1.3, p1, 0.2)
        cv.stroke(bump, tool=tool, F=F, taper=(0.35, 0.35), clip=False)
        ring.append(bump)
    reg = Region.poly(np.vstack(ring))
    if tail is not None:
        tip = np.asarray(tail, float)
        d = tip - c
        th = math.atan2(d[1] / b, d[0] / a)
        start = _ell_pt(c, a * 1.12, b * 1.12, th)
        for k, f in enumerate((0.3, 0.62, 0.9)):
            p = start + (tip - start) * f
            r = max(0.5, min(a, b) * 0.16 * (1 - 0.3 * k))
            cv.ellipse(p, r * 1.2, r, tool=tool, F=F * 0.9, clip=False, strokes=1)
            reg = reg | Region.ellipse(p, r * 1.2, r)
    cv.reserve(reg.inset(-halo) if halo else reg)
    return reg


def burst(cv, text, at, tail=None, size=3.0, width=None, tool="tech", F=0.55, fnt="futural",
          spikes=None, depth=0.28, letter_tool="letter_bold", halo=0.3):
    """Jagged shout/burst balloon (bold lettering), optional jagged tail."""
    lettering.ensure_bold_tool(cv.page)
    lay = lettering.layout(text, size, width, fnt=fnt, shape="balloon")
    a, b = _fit_ellipse(lay, size * 0.8)
    a, b = a * 1.12, b * 1.2
    c = np.asarray(at, float)
    lettering.letter(cv, text, (c[0], c[1] - lay.height / 2), size=size, fnt=fnt, align="center",
                     layout_obj=lay, tool=letter_tool, F=0.5)
    rng = np.random.default_rng(cv.page.seed * 23 + cv.page._sid)
    n = spikes or max(10, int(math.pi * (a + b) / 3.2))
    pts = []
    for i in range(2 * n):
        t = (i + rng.uniform(-0.25, 0.25)) / (2 * n) * 2 * math.pi
        k = 1 + depth * rng.uniform(0.6, 1.3) if i % 2 == 0 else 1 - depth * 0.15
        pts.append(_ell_pt(c, a * k, b * k, t))
    pts = np.array(pts)
    tip_i = None
    if tail is not None:
        tip = np.asarray(tail, float)
        ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
        ta = math.atan2(tip[1] - c[1], tip[0] - c[0])
        tip_i = int(np.argmin(np.abs(np.angle(np.exp(1j * (ang - ta))))))
        if tip_i % 2 == 1:
            tip_i = (tip_i + 1) % len(pts)
        mid = (pts[tip_i] + tip) / 2 + rng.normal(0, 0.8, 2)
        pts = np.vstack([pts[:tip_i], [mid, tip, mid + (tip - c) * 0.0 + rng.normal(0, 0.6, 2)],
                         pts[tip_i + 1:]])
    ring = np.vstack([pts, pts[:1]])
    m = len(ring)
    k = max(2, m // 3)
    for i in range(0, m - 1, k):
        cv.stroke(geom.resample(ring[i:min(m, i + k + 1)], 0.2), tool=tool, F=F,
                  taper=(0.15, 0.15), clip=False)
    reg = Region.poly(pts)
    cv.reserve(reg.inset(-halo) if halo else reg)
    return reg


def caption(cv, text, at, width=None, size=2.4, tool="tech", F=0.45, fnt="futural",
            pad=None, letter_tool="letter", align="left", halo=0.2):
    """Rectangular caption box; `at` = top-left corner (canvas frame). Ruled with a tech pen."""
    lettering.ensure_bold_tool(cv.page)
    pad = pad if pad is not None else size * 0.6
    lay = lettering.layout(text, size, (width - 2 * pad) if width else None, fnt=fnt,
                           shape="block", align=align)
    W = (width if width else lay.width + 2 * pad)
    H = lay.height + 2 * pad
    x, y = at
    tx = x + pad if align == "left" else x + W / 2
    lettering.letter(cv, text, (tx, y + pad), size=size, fnt=fnt, align=align,
                     layout_obj=lay, tool=letter_tool)
    corners = [(x, y), (x + W, y), (x + W, y + H), (x, y + H), (x, y)]
    for p0, p1 in zip(corners[:-1], corners[1:]):
        cv.ruler(p0, p1, tool=tool, F=F, overshoot=0.15, clip=False)
    reg = Region.rect(x, y, W, H)
    cv.reserve(reg.inset(-halo) if halo else reg)
    return reg


# ------------------------------------------------------------------ SFX
class _Thick(Region):
    """Polylines thickened to half-width hw (a round-capped pen-stroke shape).

    contains() is a raster lookup (E02): the shape is drawn once, lazily, at
    res = clamp(hw / 5, 0.008, 0.02) mm, instead of testing every point against every
    segment (O(points x segments): minutes for long smooth lines used in fills)."""

    def __init__(self, lines, hw):
        segs = []
        self.lines = []
        for ln in lines:
            ln = geom.pts(ln)
            if len(ln) == 1:
                ln = np.vstack([ln, ln])
            segs.append(np.column_stack([ln[:-1], ln[1:]]))
            self.lines.append(ln)
        self.segs = np.vstack(segs)
        self.hw = hw
        allp = np.vstack(self.lines)
        self._bbox = (*(allp.min(0) - hw), *(allp.max(0) + hw))
        self._m = None

    def _mask(self):
        if self._m is None:
            from PIL import Image, ImageDraw
            hw = float(self.hw)
            res = min(0.02, max(0.008, hw / 5.0))
            x0, y0, x1, y1 = self._bbox
            x0, y0 = x0 - 2 * res, y0 - 2 * res
            W = int(math.ceil((x1 - x0) / res)) + 3
            H = int(math.ceil((y1 - y0) / res)) + 3
            im = Image.new("1", (W, H), 0)
            d = ImageDraw.Draw(im)
            rp = hw / res
            for ln in self.lines:
                q = [((px - x0) / res - 0.5, (py - y0) / res - 0.5) for px, py in ln]
                if len(q) >= 2 and rp >= 0.5:
                    d.line(q, fill=1, width=max(1, int(round(2 * rp))))
                for qx, qy in q:                       # round joins and caps
                    d.ellipse([qx - rp, qy - rp, qx + rp, qy + rp], fill=1)
            self._m = geom.Mask(np.array(im, bool), x0, y0, res)
        return self._m

    def contains(self, p):
        return self._mask().contains(geom.pts(p))

    def bbox(self):
        return self._bbox


class _Shift(Region):
    def __init__(self, r, dx, dy):
        self.r, self.dx, self.dy = r, dx, dy

    def contains(self, p):
        return self.r.contains(geom.pts(p) - [self.dx, self.dy])

    def bbox(self):
        x0, y0, x1, y1 = self.r.bbox()
        return (x0 + self.dx, y0 + self.dy, x1 + self.dx, y1 + self.dy)


def sfx(cv, text, at, size=14.0, weight=0.22, fnt="futural", rot=-8.0, wobble=7.0, grow=0.25,
        fill="black", shadow=None, tool="pen", F=0.7, fill_tool="brush", hatch_angle=45,
        halo=0.9, spacing=None, res=0.07):
    """Bold display lettering. Letters are pen skeletons thickened to `weight`*size,
    outlined with `tool`, then filled: fill='black' (brush), 'hatch', or None (open).
    rot: overall angle; wobble: per-letter rotation jitter (deg); grow: size ramp
    across the word (0.25 = last letter 25% bigger); shadow=(dx, dy) adds a solid
    drop shadow (the classic 3-D SFX). Returns the letter Region."""
    f = lettering.font(fnt)
    rng = np.random.default_rng(cv.page.seed * 29 + cv.page._sid)
    x, y = at
    n = len(text)
    letters = []
    hw = weight * size / 2
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    adv = 0.0
    for i, ch in enumerate(text.upper()):
        g = f.glyph(ch)
        s = size * (1 + grow * (i / max(n - 1, 1))) / f.cap_height
        if not g.strokes:
            adv += g.advance * s
            continue
        r = rng.normal(0, wobble)
        lines = []
        cw, sw = math.cos(math.radians(r)), math.sin(math.radians(r))
        for st in g.strokes:
            p = (st - [g.left, f.base]) * s
            p = np.column_stack([cw * p[:, 0] - sw * p[:, 1], sw * p[:, 0] + cw * p[:, 1]])
            p[:, 0] += adv
            p = np.column_stack([cr * p[:, 0] - sr * p[:, 1], sr * p[:, 0] + cr * p[:, 1]]) + [x, y]
            lines.append(p)
        letters.append(_Thick(lines, hw))
        adv += g.advance * s + hw * 1.1
    if not letters:
        return None
    reg = letters[0]
    for L in letters[1:]:
        reg = reg | L
    # mask once, reuse (much faster than re-evaluating the distance field)
    m, (x0, y0, rr) = reg.mask(res, pad=1.5 + (max(abs(shadow[0]), abs(shadow[1])) if shadow else 0))
    mreg = geom.Mask(m, x0, y0, rr)
    if shadow:
        sh = geom.Mask(np.zeros_like(m), x0, y0, rr)
        di, dj = int(round(shadow[1] / rr)), int(round(shadow[0] / rr))
        shifted = np.zeros_like(m)
        H, W = m.shape
        shifted[max(0, di):H + min(0, di), max(0, dj):W + min(0, dj)] = \
            m[max(0, -di):H - max(0, di), max(0, -dj):W - max(0, dj)]
        sh = geom.Mask(shifted & ~m, x0, y0, rr)
        cv.spot(sh, tool=fill_tool, outline_tool=tool, F=0.8, outline_F=F * 0.8, res=rr, clip=False)
    for ring in geom.offset_rings(mreg, 0.0, rr):
        L = geom.length(ring)
        k = max(1, int(L / 25))
        s = geom.cumlen(ring)
        for i in range(k):
            sel = (s >= L * i / k - 0.6) & (s <= L * (i + 1) / k + 0.6)
            cv.stroke(ring[sel], tool=tool, F=F, taper=(0.2, 0.2), clip=False)
    if fill == "black":
        cv.spot(mreg.inset(0.15), tool=fill_tool, outline=False, res=rr, clip=False)
    elif fill == "hatch":
        cv.hatch(mreg.inset(0.2), angle=hatch_angle, spacing=spacing or 0.7, tool="crow", clip=False)
    full = mreg if not shadow else geom.Mask(m | sh.m, x0, y0, rr)
    if halo:
        cv.reserve(full.inset(-halo))
    return full
