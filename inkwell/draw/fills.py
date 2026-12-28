"""Fills, textures and effects for inkwell.draw.  OWNER: Team F.

Every function takes a Canvas (page or panel) first and a Region (geom.Region,
in the canvas frame) to fill. Tone values run 0 (paper white) .. 1 (solid black).

    hatch(cv, region, angle=45, spacing=0.9)           parallel lines, flicked
    crosshatch(cv, region, angles=(45, -45), ...)      layers with drying waits
    contour_hatch(cv, region, spacing=0.8, depth=4, light=(-1, -1))
    flow_hatch(cv, region, field, spacing=1.0)         streamlines of a direction field
    stipple(cv, region, tone=0.4 | fn, dot=0.3)        blue-noise dots
    spot(cv, region)                                   solid brush black: outline + fill
    tone(cv, region, value)                            tone -> hatch layers + spot black
    rain / speed_lines / glint / sparkle               effects
"""
from __future__ import annotations

import math

import numpy as np

from . import geom
from .geom import Region


def _tone_fn(value):
    """Number, callable fn(x, y) or (array, (x, y, w, h)) -> vectorised fn(x, y)."""
    if callable(value):
        return value
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "shape"):
        arr, (rx, ry, rw, rh) = value
        arr = np.asarray(arr, float)
        H, W = arr.shape

        def fn(x, y):
            j = np.clip(((np.asarray(x) - rx) / rw * W).astype(int), 0, W - 1)
            i = np.clip(((np.asarray(y) - ry) / rh * H).astype(int), 0, H - 1)
            return arr[i, j]
        return fn
    v = float(value)
    return lambda x, y: np.full(np.shape(x), v)


def _lines_in(region: Region, angle, spacing, jitter=0.0, rng=None, phase=None, bbox=None):
    """Full-length parallel lines covering the region's bbox at `angle` degrees."""
    x0, y0, x1, y1 = bbox or region.bbox()
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    R = 0.5 * math.hypot(x1 - x0, y1 - y0) + spacing
    a = math.radians(angle)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    if rng is None:
        from ..providence import resolve
        rng = resolve().rng(0, "fills")
    off = -R + (rng.random() * spacing if phase is None else phase % spacing)
    out = []
    while off <= R:
        o = off + (rng.normal(0, jitter * spacing) if jitter else 0.0)
        c = np.array([cx, cy]) + n * o
        out.append((c - d * R, c + d * R))
        off += spacing * (1 + (rng.uniform(-jitter, jitter) * 0.5 if jitter else 0))
    return out, d, n


def hatch(cv, region: Region, angle=45, spacing=1.0, tool="crow", F=None, taper=(0.9, 1.0),
          jitter=0.12, angle_jitter=1.5, direction="same", flick_from=None, F_tone=None,
          speed=None, gaps=0.0, min_len=0.4, hand=None, wait=0.0, chop=None, clip=None):
    """Parallel hatching clipped to `region`.

    spacing       mm between lines (center to center)
    taper         (start, end) taper of each line; flicked hatching = (0.6, 1)
    direction     'same' (all lines drawn the same way) or 'alternate' (zig-zag hand)
    flick_from    (x, y) or angle in degrees: lines start at the end nearer that
                  point/side (the dark side) and flick out toward the light
    F_tone        fn(x, y) -> 0..1 tone multiplying the force along each line
    gaps          0..1 probability of breaking a long line into two (hand reach)
    chop          max length (mm) of one stroke; longer runs are split with overlap
    """
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 31 + pg._sid)
    if F is None:
        F = 0.2 if tool in ("crow", "pen") else 0.4
    lines, d, n = _lines_in(region, angle, spacing, jitter, rng)
    k = 0
    for (p0, p1) in lines:
        aj = math.radians(rng.normal(0, angle_jitter))
        if aj:
            c = (p0 + p1) / 2
            p0 = geom.rotate([p0], math.degrees(aj), c)[0]
            p1 = geom.rotate([p1], math.degrees(aj), c)[0]
        for piece in geom.clip_polyline([p0, p1], region, step=0.2):
            if geom.length(piece) < min_len:
                continue
            segs = [piece]
            L = geom.length(piece)
            lim = chop or (55.0 if tool in ("crow", "pen", "fine", "letter") else 90.0)
            if L > lim or (gaps and rng.random() < gaps and L > 8):
                m = max(2, int(math.ceil(L / lim)))
                s = geom.cumlen(piece)
                cuts = np.linspace(0, L, m + 1)
                segs = []
                for i in range(m):
                    a_, b_ = cuts[i] - (0.6 if i else 0), cuts[i + 1] + (0.6 if i < m - 1 else 0)
                    sel = (s >= a_) & (s <= b_)
                    if sel.sum() >= 2:
                        segs.append(piece[sel])
            for seg in segs:
                if flick_from is not None:
                    if isinstance(flick_from, (int, float)):
                        fa = math.radians(flick_from)
                        ref = np.array([math.cos(fa), math.sin(fa)])
                        if (seg[-1] - seg[0]) @ ref > 0:
                            seg = seg[::-1]
                    else:
                        fp = np.asarray(flick_from, float)
                        if np.hypot(*(seg[-1] - fp)) < np.hypot(*(seg[0] - fp)):
                            seg = seg[::-1]
                elif direction == "alternate" and k % 2:
                    seg = seg[::-1]
                elif direction == "same" and seg[-1] @ (d + 0.0) < seg[0] @ d:
                    seg = seg[::-1]
                prof = None
                if F_tone is not None:
                    tv = np.clip(np.asarray(F_tone(seg[:, 0], seg[:, 1]), float), 0.05, 1.2)
                    uu = geom.cumlen(seg) / max(geom.length(seg), 1e-9)
                    prof = np.column_stack([uu, tv])[:: max(1, len(seg) // 24)]
                    prof = np.vstack([prof, [1.0, tv[-1]]])
                cv.stroke(seg, tool=tool, F=F * (1 + rng.normal(0, 0.06)), taper=taper,
                          speed=speed, F_profile=prof, hand=hand, clip=clip)
                k += 1
    if wait:
        cv.wait(wait)
    return cv


def crosshatch(cv, region, angles=(45, -45), spacing=1.0, wait=1.5, layers=None, **kw):
    """Cross-hatching: one hatch layer per angle, with a drying wait between layers.
    layers: optional list of Regions (one per angle) so later layers cover less area."""
    for i, a in enumerate(angles):
        r = layers[i] if layers else region
        hatch(cv, r, angle=a, spacing=spacing * (1.0 + 0.08 * i), **kw)
        if wait and i < len(angles) - 1:
            cv.wait(wait)
    return cv


def contour_hatch(cv, region, spacing=0.8, depth=4.0, light=None, tool="crow", F=0.22,
                  taper=(0.7, 0.9), seg_len=14.0, threshold=0.15, res=None, wait=0.0):
    """Form lines that run parallel to the region's outline, packed toward the edge.

    depth      how far in from the edge lines go (mm); spacing grows inward
    light      (dx, dy) direction light comes FROM; lines only on the shadow side
    seg_len    the hand draws long rings as overlapping pieces of about this length
    """
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 17 + pg._sid)
    d = spacing * 0.6
    lv = None
    if light is not None:
        lv = -np.asarray(light, float)
        lv /= max(np.hypot(*lv), 1e-9)
    i = 0
    while d < depth:
        for ring in geom.offset_rings(region, d, res):
            if lv is not None:
                nrm = -geom.normals(ring)          # outward normal of a ring (orientation-agnostic below)
                cen = ring[:-1].mean(0)
                outward = np.sign(np.sum((ring - cen) * nrm, axis=1, keepdims=True) + 1e-9)
                nrm = nrm * outward
                keep = (nrm @ lv) > threshold + 0.25 * (d / depth)
                for i0, i1 in geom.clip_mask_runs(keep):
                    _draw_long(cv, ring[i0:i1], seg_len, tool, F * (1 - 0.4 * d / depth), taper, rng)
            else:
                _draw_long(cv, ring, seg_len, tool, F * (1 - 0.4 * d / depth), taper, rng)
        i += 1
        d += spacing * (1 + 0.35 * i * spacing / max(depth, 1e-6))
    if wait:
        cv.wait(wait)
    return cv


def _straight_cuts(pts, s, m):
    """Cut positions (arc length) for m pieces of a closed ring, each moved to the straightest
    spot nearby: a brush's landing tip and lifting belly run on along the tangent, which
    leaves the ring (and the black) at a curve but stays on it along a straight run."""
    L = s[-1]
    d = np.gradient(pts, axis=0)
    ang = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    k = np.abs(np.gradient(ang)) / np.maximum(np.gradient(s), 1e-9)
    win = max(1, int(3.0 / max(L / len(s), 1e-3)))            # curvature felt over ~6 mm
    kk = np.convolve(np.r_[k[-win:], k, k[:win]], np.ones(2 * win + 1), "valid")
    s0 = s[int(np.argmin(kk))]
    cuts = [s0]
    for i in range(1, m):
        t = s0 + L * i / m
        lo, hi = t - 0.25 * L / m, t + 0.25 * L / m
        cand = np.flatnonzero(((s - lo) % L) <= (hi - lo))
        cuts.append(s[cand[np.argmin(kk[cand])]] if len(cand) else t % L)
    return cuts


def _draw_long(cv, pts, seg_len, tool, F, taper, rng, overlap=0.5, min_len=0.6, clip=None, F_cap=None,
               mode="free"):
    L = geom.length(pts)
    if L < min_len:
        return
    s = geom.cumlen(pts)
    m = max(1, int(round(L / seg_len)))
    closed = len(pts) > 8 and float(np.hypot(*(pts[-1] - pts[0]))) < 1e-6
    if closed and cv.page._need(tool).ttype == "brush":
        cuts = _straight_cuts(pts, s, m)
        ring = np.vstack([pts[:-1], pts[:-1], pts[:-1]])
        sr = np.concatenate([s[:-1], s[:-1] + L, s[:-1] + 2 * L])
        for i in range(m):
            a = cuts[i] - (overlap if m > 1 else 0.0)
            b = (cuts[(i + 1) % m] if m > 1 else cuts[0]) + (overlap if m > 1 else 0.0)
            a, b = a + L, b + L
            if b <= a:
                b += L
            if m == 1:
                b = a + L + overlap
            sel = (sr >= a) & (sr <= b)
            if sel.sum() >= 2:
                Fi = F * (1 + rng.normal(0, 0.05))
                cv.stroke(ring[sel], tool=tool, F=Fi if F_cap is None else min(Fi, F_cap), taper=taper,
                          clip=clip, F_cap=F_cap, mode=mode)
        return
    cuts = np.linspace(0, L, m + 1)
    for i in range(m):
        a, b = cuts[i] - (overlap if i else 0), cuts[i + 1] + (overlap if i < m - 1 else 0)
        sel = (s >= a) & (s <= b)
        if sel.sum() >= 2:
            Fi = F * (1 + rng.normal(0, 0.05))
            cv.stroke(pts[sel], tool=tool, F=Fi if F_cap is None else min(Fi, F_cap), taper=taper,
                      clip=clip, F_cap=F_cap, mode=mode)


def flow_hatch(cv, region, field, spacing=1.0, tool="crow", F=0.22, taper=(0.8, 1.0),
               step=0.3, max_len=30.0, min_len=1.5, seed_spacing=None, F_tone=None):
    """Streamline hatching (Jobard-Lefer): evenly spaced lines following field(x, y).

    field: fn(x, y) -> angle in degrees (or a (dx, dy) tuple of arrays). Helpers:
    around(center) (rings), radial(center), along(angle), wrap(p0, p1) (bands across an axis).
    """
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 13 + pg._sid)
    x0, y0, x1, y1 = region.bbox()
    cell = spacing * 0.5
    W, H = int((x1 - x0) / cell) + 3, int((y1 - y0) / cell) + 3
    occ = [[[] for _ in range(W)] for _ in range(H)]

    def dirn(p):
        v = field(np.array([p[0]]), np.array([p[1]]))
        if isinstance(v, tuple):
            d = np.array([float(np.ravel(v[0])[0]), float(np.ravel(v[1])[0])])
        else:
            a = math.radians(float(np.ravel(v)[0]))
            d = np.array([math.cos(a), math.sin(a)])
        return d / max(np.hypot(*d), 1e-9)

    def free(p, dmin, own=None):
        j, i = int((p[0] - x0) / cell) + 1, int((p[1] - y0) / cell) + 1
        if not (0 <= i < H and 0 <= j < W):
            return False
        r = int(math.ceil(dmin / cell))
        for ii in range(max(0, i - r), min(H, i + r + 1)):
            for jj in range(max(0, j - r), min(W, j + r + 1)):
                for (q, lid) in occ[ii][jj]:
                    if lid != own and (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 < dmin * dmin:
                        return False
        return True

    def trace(p, sgn, lid):
        out = []
        prev = None
        L = 0.0
        while L < max_len / 2:
            d = dirn(p) * sgn
            if prev is not None and d @ prev < 0:
                d = -d
            mid = p + d * step * 0.5
            d2 = dirn(mid)
            if d2 @ d < 0:
                d2 = -d2
            q = p + d2 * step
            if not region.contains(q[None])[0] or not free(q, spacing * 0.55, lid):
                break
            out.append(q)
            prev, p = d2, q
            L += step
        return out

    lines = []
    seeds = [np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)]) for _ in range(6)]
    gx = np.arange(x0 + spacing / 2, x1, seed_spacing or spacing * 3)
    gy = np.arange(y0 + spacing / 2, y1, seed_spacing or spacing * 3)
    grid_seeds = [np.array([a, b]) for b in gy for a in gx]
    rng.shuffle(grid_seeds)
    queue = seeds + grid_seeds
    lid = 0
    while queue:
        p = queue.pop(0)
        if not region.contains(p[None])[0] or not free(p, spacing * 0.95):
            continue
        lid += 1
        fwd = trace(p, 1, lid)
        bwd = trace(p, -1, lid)
        line = np.array(bwd[::-1] + [p] + fwd)
        if len(line) < 2 or geom.length(line) < min_len:
            continue
        for q in line:
            j, i = int((q[0] - x0) / cell) + 1, int((q[1] - y0) / cell) + 1
            if 0 <= i < H and 0 <= j < W:
                occ[i][j].append((q, lid))
        lines.append(line)
        nrm = geom.normals(line)
        new = [line[k] + s * nrm[k] * spacing for k in range(0, len(line), max(1, int(spacing / step * 2)))
               for s in (1, -1)]
        queue = new + queue
    for line in lines:
        prof = None
        if F_tone is not None:
            tv = np.clip(np.asarray(F_tone(line[:, 0], line[:, 1]), float), 0.05, 1.2)
            uu = geom.cumlen(line) / max(geom.length(line), 1e-9)
            prof = np.column_stack([uu, tv])
        cv.stroke(line, tool=tool, F=F, taper=taper, F_profile=prof)
    return cv


def around(center):
    c = np.asarray(center, float)
    return lambda x, y: np.degrees(np.arctan2(y - c[1], x - c[0])) + 90.0


def radial(center):
    c = np.asarray(center, float)
    return lambda x, y: np.degrees(np.arctan2(y - c[1], x - c[0]))


def along(angle):
    return lambda x, y: np.full(np.shape(x), float(angle))


def stipple(cv, region, tone=0.35, dot=None, tool="fine", F=0.35, min_spacing=None, res=None,
            dwell=0.03, max_dots=6000):
    """Blue-noise stippling. tone: number, fn(x, y) or (array, rect); 0 white .. 1 black.

    Dot spacing follows tone so that coverage ~ tone (dot diameter `dot` mm)."""
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 7 + pg._sid)
    fn = _tone_fn(tone)
    dot = dot or max(pg.width(tool, F), 0.15)
    rmin = min_spacing or dot * 1.05
    x0, y0, x1, y1 = region.bbox()
    if not (x1 > x0 and y1 > y0):              # empty or inverted bbox (e.g. disjoint A & B)
        return cv
    area = (x1 - x0) * (y1 - y0)
    ncand = int(min(max_dots * 6, area / (rmin * rmin) * 1.2))
    if ncand <= 0:
        return cv
    cand = np.column_stack([rng.uniform(x0, x1, ncand), rng.uniform(y0, y1, ncand)])
    cand = cand[region.contains(cand)]
    tv = np.clip(fn(cand[:, 0], cand[:, 1]), 0, 1)
    # spacing r with coverage = (pi/4) dot^2 / (r^2 * 0.87) ~ tone
    r = np.where(tv > 1e-3, dot * np.sqrt(0.9 / np.maximum(tv, 1e-3)), 1e9)
    r = np.maximum(r, rmin)
    order = np.argsort(r + rng.random(len(r)) * rmin)
    cell = rmin
    grid = {}
    pts = []
    for idx in order:
        if r[idx] > 1e8:
            continue
        p = cand[idx]
        rr = r[idx]
        ci, cj = int(p[0] // cell), int(p[1] // cell)
        k = int(math.ceil(rr / cell))
        ok = True
        for a in range(ci - k, ci + k + 1):
            for b in range(cj - k, cj + k + 1):
                for q in grid.get((a, b), ()):
                    if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 < rr * rr * 0.81:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            grid.setdefault((ci, cj), []).append(p)
            pts.append(p)
            if len(pts) >= max_dots:
                break
    # draw in a hand-like order: sweep rows (boustrophedon) rather than random
    if pts:
        P = np.array(pts)
        rows = np.floor((P[:, 1] - y0) / 4.0).astype(int)
        key = np.where(rows % 2 == 0, P[:, 0], -P[:, 0])
        for i in np.lexsort((key, rows)):
            cv.dot(P[i], F=F * (1 + rng.normal(0, 0.08)), tool=tool, dwell=dwell * (0.7 + 0.6 * rng.random()))
    return cv


def spot(cv, region, tool="brush", outline_tool=None, F=0.9, outline_F=0.5, spacing=None,
         method="contour", angle=None, max_len=45.0, res=None, outline=True, wait=0.0, clip=None,
         detail=True, detail_tool="crow"):
    """Spot a solid black with the brush, the way inkers do: outline the shape with a
    controlled line, then fill inside with overlapping strokes.

    method   'contour': strokes parallel to the outline, working inward (follows form)
             'boustro': back-and-forth strokes at `angle` (fast for big rectangles)
    spacing  distance between fill strokes; default 55% of the brush width at F
    clip     None: the region itself; a Region: the region AND that Region (E02: it used
             to replace the region); False: no clip at all (sfx); a callable: used as given
    detail   after planning, any part of the black that none of its strokes reaches (a notch
             narrower than the cut-in pen: the bowl of a small reversed '5', a thin slat)
             gets a light `detail_tool` pass sized to fit it

    E02: cut-in rings and fill strokes keep an even pressure (F_cap) so the per-sample clip
    no longer chops them; rings overlap by >= 20% of their thinnest width; narrow blacks
    are carried to the middle; boustro fills get brush rings round the edge so the brush
    ends, stopped short by its overshoot, never leave paper.
    """
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 5 + pg._sid)
    n_ops0 = len(pg.ops)
    w = pg.width(tool, F)
    w_lo = pg.width(tool, 0.75 * F)
    # rings/lines overlap by more than the hand's sideways wobble (~0.06 mm each way), so a
    # thin pen used as the fill tool leaves no seams (a brush keeps 55% of its width)
    sp = spacing or max(0.12, min(0.55 * w, w_lo - 0.15))
    ot = outline_tool or tool
    if clip is None:
        clip = region            # the black stays inside the shape by its full width
    elif isinstance(clip, Region):
        clip = region & clip
    bx = region.bbox()
    if not (bx[2] > bx[0] and bx[3] > bx[1]):
        return cv
    sd, (sx0, sy0, sr) = geom.signed_distance(region, res)
    dmax = float(sd.max()) if sd.size else 0.0
    if dmax <= 0.0:
        return cv
    brush_like = pg._need(tool).ttype == "brush"
    # a sable swings its trailing tip out round tight corners (~1 mm at a 2 mm radius): when
    # a separate cut-in tool covers the edge band (0.75 w + 0.1), the brush keeps 0.9 mm more
    corner = 0.9 if (brush_like and outline and ot != tool) else 0.0
    fill_d0 = w * 0.5 + (0.1 if outline else 0.0) + corner

    def ring_pass(dd, t, Fr, hwc, r_=None, seg=30.0, taper=(0.1, 0.1), overlap=2.0, mode="guide"):
        # cut-in rings follow the edge as a controlled line ('guide': no sideways wobble,
        # even pressure), so the clip, which holds each sample its half width inside,
        # keeps them whole
        rings = geom.offset_rings(region, dd, r_ if r_ is not None else res, min_len=0.3)
        for ring in rings:
            _draw_long(cv, ring, seg, t, Fr, taper, rng, overlap=overlap, clip=clip, F_cap=Fr,
                       min_len=0.3, mode=mode)
        return rings

    if outline:
        # cut in along the edge with the outline tool, ring after ring, until the band the
        # fill brush cannot reach (its half width, plus its rounded stroke ends) is covered;
        # a black too narrow for the fill is carried to its middle
        ow = pg.width(ot, outline_F)
        ow_lo = pg.width(ot, 0.75 * outline_F)
        ores = res if res is not None else min(sr, 0.05)
        band = (w * 0.75 + 0.1) if ot != tool else 0.0
        if dmax < fill_d0 + 0.05:
            band = dmax                          # the fill draws nothing here
        step = max(0.05, 0.8 * ow_lo)
        dd, last = ow * 0.5 + 0.03, None
        while dd < dmax and (last is None or dd <= band):
            if ring_pass(dd, ot, outline_F, 0.5 * ow_lo, ores):
                last = dd
            dd += step
        reach = (last + 0.5 * ow_lo) if last is not None else 0.0
        if band >= dmax and reach < dmax - 0.02:
            # the middle of a narrow black: a lighter ring that fits (hw <= 0.6 of the depth)
            hw_f = min(0.5 * ow, 0.6 * dmax)
            info = pg._need(ot)
            from .page import force_for_width
            Ff = force_for_width(info.ttype, info.preset, 2 * hw_f)
            if Ff and Ff > 0.01:
                ring_pass(max(0.7 * dmax, hw_f + 0.01), ot, min(Ff, outline_F), 0.5 * pg.width(ot, 0.75 * Ff), ores)
    if method == "boustro":
        if brush_like and outline:
            # brush rings round the edge: the boustro strokes stop short of the clip by the
            # brush overshoot, and these rings cover what their ends leave
            ov = max(pg.overshoot(tool, 0.7 * F, "start"), pg.overshoot(tool, 0.55 * F, "end"))
            d = fill_d0
            while d < dmax and d - 0.5 * w < 0.5 * w + ov + corner + 0.3:
                ring_pass(d, tool, F, 0.5 * w_lo, None, max_len, (0.1, 0.25), 1.5, "free")
                d += sp
        a = angle if angle is not None else (-35 if pg.hand.handed == "right" else 35)
        lines, d_, n_ = _lines_in(region, a, sp, 0.05, rng)
        for k, (p0, p1) in enumerate(lines):
            for piece in geom.clip_polyline([p0, p1], region, 0.2):
                if geom.length(piece) < 0.3:
                    continue
                if k % 2:
                    piece = piece[::-1]
                _draw_long(cv, piece, max_len, tool, F, (0.1, 0.25), rng, overlap=1.5, min_len=0.3,
                           clip=clip, F_cap=F)
    else:
        d = fill_d0
        while True:
            rings = geom.offset_rings(region, d, res, min_len=0.3)
            if not rings:
                break
            for ring in rings:
                _draw_long(cv, ring, max_len, tool, F, (0.1, 0.25), rng, overlap=1.5, min_len=0.3,
                           clip=clip, F_cap=F)
            d += sp
    if detail and outline and clip is not False:
        _detail_pass(cv, region, sd, (sx0, sy0, sr), pg.ops[n_ops0:], detail_tool, clip, rng)
    if wait:
        cv.wait(wait)
    return cv


def _detail_pass(cv, region, sd, frame, ops, tool, clip, rng):
    """Find what none of the spot's strokes (as the hand performed them, at the width of
    their force) reaches, and trace it with a light pen line that fits: a notch narrower
    than the cut-in pen (the bowl of a small reversed '5'), a channel between letters."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import distance_transform_edt as edt, label, find_objects
    import contourpy
    from .page import _StrokeOp, nominal_widths
    sx0, sy0, r = frame
    H, W = sd.shape
    inside = sd > 0
    im = Image.new("1", (W, H), 0)
    dr = ImageDraw.Draw(im)
    pg = cv.page
    for op in ops:
        if not isinstance(op, _StrokeOp) or len(op.S) < 2:
            continue
        info = pg.tools[op.tool]
        hw = 0.5 * nominal_widths(info.ttype, info.preset, op.S[:, 3])
        hwc = float(np.percentile(hw, 15)) - 0.5 * r          # what it surely covers
        if hwc <= 0:
            continue
        ox, oy = op.canvas.ox - cv.ox, op.canvas.oy - cv.oy
        q = [((x + ox - sx0) / r - 0.5, (y + oy - sy0) / r - 0.5) for x, y in op.S[:, 1:3]]
        dr.line(q, fill=1, width=max(1, int(round(2 * hwc / r))), joint="curve")
    cov = np.array(im, bool)
    resid = inside & ~cov & (sd > 0.03)
    if resid.sum() < 4:
        return
    pg = cv.page
    info = pg._need(tool)
    from .page import force_for_width
    lab, n = label(resid)
    for k, sl in enumerate(find_objects(lab)):
        comp = lab[sl] == k + 1
        if comp.sum() < 4:
            continue
        i0, i1 = max(0, sl[0].start - 3), min(H, sl[0].stop + 3)
        j0, j1 = max(0, sl[1].start - 3), min(W, sl[1].stop + 3)
        sub = sd[i0:i1, j0:j1]
        near = np.zeros(sub.shape, bool)
        near[sl[0].start - i0:sl[0].stop - i0, sl[1].start - j0:sl[1].stop - j0] = comp
        near = edt(~near) <= 2.5
        dc = float(sd[sl][comp].max())
        hw_max = 0.5 * pg.width(tool, 0.25)
        hw_min = 0.5 * pg.width(tool, 0.0) + 0.005
        gen = contourpy.contour_generator(z=sub, line_type=contourpy.LineType.Separate)
        # a descending series of levels: each width of a tapering notch or channel gets a
        # line that fits it (a line at level L, half width ~L, covers depths L/2 .. 2L)
        level = min(0.6 * dc, hw_max)
        while level >= hw_min - 1e-9:
            hw_d = max(min(hw_max, level), hw_min)
            Fd = force_for_width(info.ttype, info.preset, 2 * hw_d)
            if Fd is None:
                break
            Fd = max(Fd, 0.005)
            for ln in gen.lines(level):
                if len(ln) < 2:
                    continue
                ii = np.clip(np.round(ln[:, 1]).astype(int), 0, sub.shape[0] - 1)
                jj = np.clip(np.round(ln[:, 0]).astype(int), 0, sub.shape[1] - 1)
                keep = near[ii, jj]
                for a, b in geom.clip_mask_runs(keep):
                    seg = ln[a:b]
                    pts = np.column_stack([sx0 + (seg[:, 0] + j0 + 0.5) * r, sy0 + (seg[:, 1] + i0 + 0.5) * r])
                    if len(pts) < 2 or geom.length(pts) < 0.08:
                        pts = np.vstack([pts[:1], pts[:1] + [0.04, 0.0]])
                    cv.stroke(geom.resample(pts, 0.08), tool=tool, F=Fd, F_cap=Fd, taper=(0.3, 0.3),
                              overshoot=0.0, hook=0.0, clip=clip, mode="guide")
            level *= 0.7


def tone(cv, region, value, angles=(45, -45, 0, 90), spacing=0.9, tool="crow", F=0.22,
         thresholds=(0.12, 0.38, 0.6, 0.78), black=0.9, method="hatch", res=None, wait=1.0,
         flick_from=None, black_tool="brush"):
    """Render a tone map by hatching layers: layer i covers where tone > thresholds[i],
    force grows with tone, and tone > `black` becomes a brushed solid black.

    value: number, fn(x, y) -> 0..1 (vectorised), or (array, (x, y, w, h)).
    method: 'hatch' (layers of parallel lines) or 'stipple'.
    """
    fn = _tone_fn(value)
    if method == "stipple":
        return stipple(cv, region, tone=fn, tool=tool, F=F)
    bx = region.bbox()
    for i, (a, th) in enumerate(zip(angles, thresholds)):
        sub = region & Region.func(lambda x, y, th=th: np.asarray(fn(x, y)) > th, bx)
        hatch(cv, sub, angle=a, spacing=spacing * (1 + 0.1 * i), tool=tool, F=F,
              F_tone=lambda x, y, th=th: 0.55 + 0.9 * np.clip((np.asarray(fn(x, y)) - th) / (1 - th), 0, 1),
              flick_from=flick_from)
        if wait:
            cv.wait(wait)
    if black is not None and black < 1:
        blk = region & Region.func(lambda x, y: np.asarray(fn(x, y)) > black, bx)
        m, _ = blk.mask(res)
        if m.sum() > 20:
            spot(cv, blk, tool=black_tool, res=res)
    return cv


def sphere_tone(center, r, light=(-1, -1, 1.2), ambient=0.08):
    """Tone fn for a lit sphere (0 lit .. 1 dark): Lambert with the terminator."""
    L = np.asarray(light, float)
    L /= np.linalg.norm(L)
    c = np.asarray(center, float)

    def fn(x, y):
        dx, dy = (np.asarray(x) - c[0]) / r, (np.asarray(y) - c[1]) / r
        q = dx * dx + dy * dy
        nz = np.sqrt(np.clip(1 - q, 0, 1))
        lam = np.clip(dx * L[0] + dy * L[1] + nz * L[2], 0, 1)
        return np.clip(1 - lam - ambient, 0, 1) * (q <= 1)
    return fn


def gradient(p0, p1, t0=0.0, t1=1.0):
    """Linear tone ramp from t0 at p0 to t1 at p1."""
    a, b = np.asarray(p0, float), np.asarray(p1, float)
    d = b - a
    dd = float(d @ d) or 1.0

    def fn(x, y):
        u = np.clip(((np.asarray(x) - a[0]) * d[0] + (np.asarray(y) - a[1]) * d[1]) / dd, 0, 1)
        return t0 + (t1 - t0) * u
    return fn


def rain(cv, region, angle=105, density=0.5, length=(3.0, 9.0), tool="crow", F=0.18,
         speed=160, splashes=0, ground=None):
    """Rain: fast flicked streaks at `angle` (deg), `density` streaks per cm2.
    ground: y (canvas frame) where splashes (tiny 'v' ticks) appear."""
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 3 + pg._sid)
    x0, y0, x1, y1 = region.bbox()
    n = int((x1 - x0) * (y1 - y0) / 100.0 * density)
    a = math.radians(angle)
    d = np.array([math.cos(a), math.sin(a)])
    for _ in range(n):
        p = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
        L = rng.uniform(*length)
        q = p + d * L
        da = math.radians(rng.normal(0, 1.2))
        q = p + geom.rotate([d * L], math.degrees(da))[0]
        if region.contains(p[None])[0]:
            cv.stroke(geom.resample([p, q], 0.25), tool=tool, F=F * rng.uniform(0.7, 1.2),
                      taper=(0.9, 1.0), speed=speed, clip=region)
    if ground is not None and splashes:
        for _ in range(splashes):
            x = rng.uniform(x0, x1)
            c = np.array([x, ground + rng.normal(0, 0.6)])
            s = rng.uniform(0.6, 1.4)
            cv.stroke([c + [-s, -s * 0.9], c], tool=tool, F=F, taper=(1, 0.3), speed=60, clip=region)
            cv.stroke([c, c + [s * 0.8, -s]], tool=tool, F=F, taper=(0.3, 1), speed=60, clip=region)
    return cv


def speed_lines(cv, region, focus=None, angle=None, count=60, tool="crow", F=0.3,
                inner=0.35, length=None, speed=180, clear=None):
    """Speed / focus lines. focus=(x, y): radial 'concentration' lines from the region's
    edge toward focus, stopping short of it (inner = fraction of the radius left clear).
    angle=deg: parallel motion lines. clear: Region kept white (e.g. the figure)."""
    pg = cv.page
    rng = np.random.default_rng(pg.seed * 11 + pg._sid)
    x0, y0, x1, y1 = region.bbox()
    target = region - clear if clear is not None else region
    if focus is not None:
        f = np.asarray(focus, float)
        R = max(np.hypot(x - f[0], y - f[1]) for x in (x0, x1) for y in (y0, y1)) + 2
        angs = np.sort(rng.uniform(0, 2 * math.pi, count))
        for a in angs:
            d = np.array([math.cos(a), math.sin(a)])
            stop = R * (inner + rng.uniform(0, 0.25) * (1 - inner))
            p0, p1 = f + d * R, f + d * stop
            w = rng.uniform(0.6, 1.4)
            for piece in geom.clip_polyline([p0, p1], target, 0.25):
                if geom.length(piece) > 1.0:
                    cv.stroke(piece, tool=tool, F=F * w, taper=(0.1, 1.0), speed=speed, overshoot=0)
    else:
        a = math.radians(angle or 0.0)
        d = np.array([math.cos(a), math.sin(a)])
        lines, _, _ = _lines_in(region, angle or 0.0, (y1 - y0 + x1 - x0) / max(count, 1), 0.6, rng)
        for p0, p1 in lines:
            for piece in geom.clip_polyline([p0, p1], target, 0.25):
                L = geom.length(piece)
                if L < 2:
                    continue
                ln = min(L, length or L * rng.uniform(0.3, 0.9))
                s0 = rng.uniform(0, max(L - ln, 0))
                s = geom.cumlen(piece)
                seg = piece[(s >= s0) & (s <= s0 + ln)]
                if len(seg) >= 2:
                    cv.stroke(seg, tool=tool, F=F * rng.uniform(0.6, 1.3), taper=(1.0, 0.7), speed=speed)
    return cv


def glint(cv, center, size=4.0, angle=-55, count=3, tool="crow", F=0.2, spacing=None):
    """Window/glass glint: short parallel tapered strokes (2-3) across a pane."""
    c = np.asarray(center, float)
    a = math.radians(angle)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    sp = spacing or size * 0.28
    lens = [1.0, 0.65, 0.4][:count]
    for i, k in enumerate(lens):
        m = c + n * sp * (i - (count - 1) / 2)
        L = size * k
        cv.stroke(geom.resample([m - d * L / 2, m + d * L / 2], 0.2), tool=tool, F=F,
                  taper=(1, 1), speed=110)
    return cv


def sparkle(cv, center, size=3.0, tool="crow", F=0.18, rays=4, rot=0.0):
    """A four-point star twinkle: tapered rays flicked out from the centre."""
    c = np.asarray(center, float)
    for i in range(rays):
        a = math.radians(rot + i * 360.0 / rays)
        L = size * (1.0 if i % 2 == 0 else 0.6)
        d = np.array([math.cos(a), math.sin(a)])
        cv.stroke(geom.resample([c + d * 0.15, c + d * L], 0.15), tool=tool, F=F,
                  taper=(0.3, 1), speed=70, overshoot=0)
    return cv
