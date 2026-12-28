"""Geometry for inkwell.draw: curves, regions, clipping.  OWNER: Team F.

All coordinates are mm in whatever frame the caller uses (page or panel).
Polylines are (N, 2) float arrays. A **Region** is an area used for fills
and clipping. Regions combine with ``|`` (union), ``&`` (intersection) and
``-`` (difference); every region answers ``contains(points)`` and ``bbox()``.

    r = Region.rect(10, 10, 60, 40) - Region.ellipse((40, 30), 12, 8)
    pieces = clip_polyline(line_pts, r)          # list of (M, 2) arrays
"""
from __future__ import annotations

import math

import numpy as np
from matplotlib.path import Path as _MPath

TAU = 2 * math.pi


# ------------------------------------------------------------------ curves
def pts(p) -> np.ndarray:
    """Anything point-like -> (N, 2) float array."""
    return np.asarray(p, dtype=np.float64).reshape(-1, 2)


def length(p) -> float:
    p = pts(p)
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def cumlen(p) -> np.ndarray:
    p = pts(p)
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])


def resample(p, step: float = 0.25) -> np.ndarray:
    """Uniform arc-length resampling; keeps both end points (and corners approximately)."""
    p = pts(p)
    if len(p) < 2:
        return p.copy()
    s = cumlen(p)
    L = s[-1]
    if L <= 1e-9:
        return p[[0, -1]].copy()
    n = max(2, int(math.ceil(L / step)) + 1)
    t = np.linspace(0, L, n)
    return np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])])


def bezier(p0, c1, c2, p3, step=0.25) -> np.ndarray:
    """Cubic bezier sampled about every `step` mm."""
    P = pts([p0, c1, c2, p3])
    est = length(P)
    n = max(4, int(est / step) + 1)
    u = np.linspace(0, 1, n)[:, None]
    a, b, c, d = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
    return a * P[0] + b * P[1] + c * P[2] + d * P[3]


def quad(p0, c, p2, step=0.25) -> np.ndarray:
    P = pts([p0, c, p2])
    return bezier(P[0], P[0] + 2 / 3 * (P[1] - P[0]), P[2] + 2 / 3 * (P[1] - P[2]), P[2], step)


def spline(points, closed=False, step=0.25, alpha=0.5) -> np.ndarray:
    """Centripetal Catmull-Rom spline through `points` (no cusps, no overshoot loops)."""
    P = pts(points)
    if len(P) < 2:
        return P.copy()
    if len(P) == 2:
        return resample(P, step)
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        t0 = 0.0
        t1 = t0 + max(np.hypot(*(p1 - p0)), 1e-6) ** alpha
        t2 = t1 + max(np.hypot(*(p2 - p1)), 1e-6) ** alpha
        t3 = t2 + max(np.hypot(*(p3 - p2)), 1e-6) ** alpha
        seg = np.hypot(*(p2 - p1))
        n = max(2, int(seg / step) + 1)
        t = np.linspace(t1, t2, n)[:, None]
        a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        c = (t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2
        out.append(c if not out else c[1:])
    return np.vstack(out)


def arc(center, r, a0_deg, a1_deg, step=0.25) -> np.ndarray:
    """Circular arc from angle a0 to a1 (degrees, +x toward +y, i.e. clockwise on the page)."""
    return ellipse(center, r, r, 0.0, a0_deg, a1_deg, step)


def ellipse(center, rx, ry, rot_deg=0.0, a0_deg=0.0, a1_deg=360.0, step=0.25) -> np.ndarray:
    cx, cy = center
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    per = math.pi * (3 * (rx + ry) - math.sqrt(max((3 * rx + ry) * (rx + 3 * ry), 0)))
    n = max(8, int(abs(a1 - a0) / TAU * per / step) + 1)
    a = np.linspace(a0, a1, n)
    x, y = rx * np.cos(a), ry * np.sin(a)
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    return np.column_stack([cx + c * x - s * y, cy + s * x + c * y])


def svg_path(d: str, step=0.25) -> list[np.ndarray]:
    """Parse SVG path data (M L H V C S Q T Z, abs/rel) into polylines (one per subpath)."""
    import re
    toks = re.findall(r"[MLHVCSQTZmlhvcsqtz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", d)
    i, cmd = 0, None
    cur = np.zeros(2)
    start = np.zeros(2)
    last_c = None
    subs, poly = [], []

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if poly:
                    poly.append(np.array([start]))
                cur = start.copy()
                continue
        rel = cmd.islower()
        C = cmd.upper()
        base = cur if rel else np.zeros(2)
        if C == "M":
            p = base + [num(), num()]
            if poly:
                subs.append(np.vstack(poly))
            poly = [p[None]]
            cur = start = p
            cmd = "l" if rel else "L"
        elif C == "L":
            p = base + [num(), num()]
            poly.append(resample([cur, p], step)[1:])
            cur = p
        elif C == "H":
            p = np.array([(cur[0] if rel else 0) + num(), cur[1]])
            poly.append(resample([cur, p], step)[1:])
            cur = p
        elif C == "V":
            p = np.array([cur[0], (cur[1] if rel else 0) + num()])
            poly.append(resample([cur, p], step)[1:])
            cur = p
        elif C in "CS":
            if C == "C":
                c1 = base + [num(), num()]
            else:
                c1 = 2 * cur - last_c if last_c is not None else cur.copy()
            c2 = base + [num(), num()]
            p = base + [num(), num()]
            poly.append(bezier(cur, c1, c2, p, step)[1:])
            last_c, cur = c2, p
            continue
        elif C in "QT":
            if C == "Q":
                c = base + [num(), num()]
            else:
                c = 2 * cur - last_c if last_c is not None else cur.copy()
            p = base + [num(), num()]
            poly.append(quad(cur, c, p, step)[1:])
            last_c, cur = c, p
            continue
        else:
            raise ValueError(f"svg_path: unsupported command {cmd!r}")
        last_c = None
    if poly:
        subs.append(np.vstack(poly))
    return subs


def smooth(p, window_mm=1.0, step=0.25, keep_ends=True) -> np.ndarray:
    """Gaussian-smooth a polyline along its arc length."""
    q = resample(p, step)
    k = max(1, int(window_mm / step))
    if len(q) < 3 or k < 1:
        return q
    w = np.exp(-0.5 * (np.arange(-2 * k, 2 * k + 1) / k) ** 2)
    w /= w.sum()
    pad = np.pad(q, ((2 * k, 2 * k), (0, 0)), mode="edge")
    out = np.column_stack([np.convolve(pad[:, j], w, mode="valid") for j in range(2)])
    if keep_ends:
        out[0], out[-1] = q[0], q[-1]
    return out


def normals(p) -> np.ndarray:
    p = pts(p)
    d = np.gradient(p, axis=0)
    n = np.hypot(d[:, 0], d[:, 1])[:, None]
    d = d / np.maximum(n, 1e-12)
    return np.column_stack([-d[:, 1], d[:, 0]])


def offset(p, d) -> np.ndarray:
    """Offset a polyline by d mm along its left normal (+y down: 'left' of travel)."""
    p = pts(p)
    return p + normals(p) * np.asarray(d, float).reshape(-1, 1)


def rotate(p, deg, about=(0, 0)) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    q = pts(p) - about
    return np.column_stack([c * q[:, 0] - s * q[:, 1], s * q[:, 0] + c * q[:, 1]]) + about


def polygon_area(ring) -> float:
    r = pts(ring)
    x, y = r[:, 0], r[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


# ------------------------------------------------------------------ regions
class Region:
    """An area of the page. Subclasses implement contains() and bbox()."""

    def contains(self, p) -> np.ndarray:            # (N,2) -> bool (N,)
        raise NotImplementedError

    def bbox(self):                                 # (x0, y0, x1, y1)
        raise NotImplementedError

    def __or__(self, o):
        return _Bool("or", self, o)

    def __and__(self, o):
        return _Bool("and", self, o)

    def __sub__(self, o):
        return _Bool("sub", self, o)

    # constructors ------------------------------------------------------
    @staticmethod
    def rect(x, y, w, h):
        return Shape([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])

    @staticmethod
    def poly(points):
        return Shape(points)

    @staticmethod
    def ellipse(center, rx, ry=None, rot=0.0):
        return Shape(ellipse(center, rx, ry if ry is not None else rx, rot, step=0.2)[:-1])

    @staticmethod
    def circle(center, r):
        return Region.ellipse(center, r, r)

    @staticmethod
    def func(fn, bbox):
        """Region from a vectorised predicate fn(x, y) -> bool array, inside bbox."""
        return _Func(fn, bbox)

    @staticmethod
    def everything():
        return _Func(lambda x, y: np.ones(np.shape(x), bool), (-1e6, -1e6, 1e6, 1e6))

    @staticmethod
    def nothing():
        return _Func(lambda x, y: np.zeros(np.shape(x), bool), (0, 0, 0, 0))

    # derived ------------------------------------------------------------
    def area(self, res=None) -> float:
        m, (x0, y0, r) = self.mask(res)
        return float(m.sum()) * r * r

    def mask(self, res=None, pad=1.0):
        """Rasterise: returns (bool[H, W], (x0, y0, res)); cell (i, j) centre = x0 + (j+.5)res."""
        bx0, by0, bx1, by1 = self.bbox()
        if not all(np.isfinite((bx0, by0, bx1, by1))) or max(abs(bx0), abs(by0), abs(bx1), abs(by1)) > 1e5:
            raise ValueError(
                f"Region.mask: the region's bbox {tuple(round(float(v), 1) for v in (bx0, by0, bx1, by1))} "
                "is unbounded (built on Region.everything()?), so it cannot be rasterised; "
                "intersect it with a finite region first, e.g. Region.rect(0, 0, panel.w, panel.h) - x. "
                "(Stroke clips need not: they are bounded by the canvas.)")
        bx0, by0, bx1, by1 = bx0 - pad, by0 - pad, bx1 + pad, by1 + pad
        if res is None:
            res = max(0.04, math.sqrt(max((bx1 - bx0) * (by1 - by0), 1e-6) / 1.2e6))
        W, H = max(2, int(math.ceil((bx1 - bx0) / res))), max(2, int(math.ceil((by1 - by0) / res)))
        xs = bx0 + (np.arange(W) + 0.5) * res
        ys = by0 + (np.arange(H) + 0.5) * res
        return _raster(self, bx0, by0, res, W, H), (bx0, by0, res)

    def rings(self, res=None) -> list[np.ndarray]:
        """Boundary rings of the region (via rasterisation for boolean combinations)."""
        return offset_rings(self, 0.0, res)

    def inset(self, d, res=None) -> "Region":
        """Region shrunk by d mm (negative d grows it)."""
        m, (x0, y0, r) = self.mask(res, pad=max(1.0, -d + 1.0) if d < 0 else 1.0)
        if d == 0:
            return Mask(m, x0, y0, r)
        key = _cache_key("inset", m, x0, y0, r, d)
        keep = _disk_get(key)
        if keep is None:
            from scipy.ndimage import distance_transform_edt
            if d >= 0:
                keep = distance_transform_edt(m) * r > d
            else:
                keep = distance_transform_edt(~m) * r <= -d
            _disk_put(key, keep)
        return Mask(keep, x0, y0, r)


class Shape(Region):
    """One or more rings (polygons) combined with the even-odd rule (holes allowed)."""

    def __init__(self, *rings):
        if len(rings) == 1 and isinstance(rings[0], (list, tuple)) and rings[0] and \
                np.asarray(rings[0][0]).ndim == 2:
            rings = tuple(rings[0])
        self.ring_list = [pts(r) for r in rings]
        self._paths = [_MPath(np.vstack([r, r[:1]]), closed=True) for r in self.ring_list]

    def contains(self, p):
        p = pts(p)
        inside = np.zeros(len(p), bool)
        for path in self._paths:
            inside ^= path.contains_points(p)
        return inside

    def bbox(self):
        a = np.vstack(self.ring_list)
        return (*a.min(0), *a.max(0))

    def rings(self, res=None):
        return [np.vstack([r, r[:1]]) for r in self.ring_list]


class _Bool(Region):
    def __init__(self, op, a, b):
        self.op, self.a, self.b = op, a, b

    def contains(self, p):
        p = pts(p)
        A = self.a.contains(p)
        if self.op == "or":
            return A | self.b.contains(p)
        if self.op == "and":
            out = A.copy()
            if A.any():
                out[A] = self.b.contains(p[A])
            return out
        out = A.copy()
        if A.any():
            out[A] = ~self.b.contains(p[A])
        return out

    def bbox(self):
        a, b = self.a.bbox(), self.b.bbox()
        if self.op == "or":
            return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
        if self.op == "and":
            return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
        return a


class _Func(Region):
    def __init__(self, fn, bbox):
        self.fn, self._bbox = fn, tuple(bbox)

    def contains(self, p):
        p = pts(p)
        return np.asarray(self.fn(p[:, 0], p[:, 1]), bool)

    def bbox(self):
        return self._bbox


class Mask(Region):
    """Raster region: bool grid with origin (x0, y0) and cell size res (mm)."""

    def __init__(self, m, x0, y0, res):
        self.m, self.x0, self.y0, self.res = np.asarray(m, bool), x0, y0, res

    def contains(self, p):
        p = pts(p)
        j = np.floor((p[:, 0] - self.x0) / self.res).astype(int)
        i = np.floor((p[:, 1] - self.y0) / self.res).astype(int)
        H, W = self.m.shape
        ok = (i >= 0) & (i < H) & (j >= 0) & (j < W)
        out = np.zeros(len(p), bool)
        out[ok] = self.m[i[ok], j[ok]]
        return out

    def bbox(self):
        H, W = self.m.shape
        return (self.x0, self.y0, self.x0 + W * self.res, self.y0 + H * self.res)


def offset_rings(region: Region, d: float, res=None, min_len=0.5) -> list[np.ndarray]:
    """Closed iso-distance curves `d` mm inside the region boundary (d=0: the boundary).

    Built from a distance transform of the rasterised region, so it works for any
    boolean combination. Rings come back closed (first point repeated)."""
    import contourpy
    m, (x0, y0, r) = region.mask(res)
    if not m.any():
        return []
    key = _cache_key("rings", m, x0, y0, r, d, min_len)
    hit = _disk_get(key, rings=True)
    if hit is not None:
        return hit
    sd = _sdf(m, r)                                                          # +inside
    gen = contourpy.contour_generator(z=sd, line_type=contourpy.LineType.Separate)
    out = []
    for ln in gen.lines(d + 0.5 * r * 0.0):
        if len(ln) < 4:
            continue
        q = np.column_stack([x0 + (ln[:, 0] + 0.5) * r, y0 + (ln[:, 1] + 0.5) * r])
        if length(q) < min_len:
            continue
        q = smooth(q, window_mm=max(r * 1.5, 0.12), step=min(0.25, max(r, 0.05)), keep_ends=False)
        q = np.vstack([q, q[:1]])
        out.append(q)
    _disk_put(key, out, rings=True)
    return out


def signed_distance(region: Region, res=None):
    """(sd[H,W] mm, +inside; (x0, y0, res)) for tone fields and contour hatching."""
    m, (x0, y0, r) = region.mask(res)
    return _sdf(m, r), (x0, y0, r)


# ------------------------------------------------- fast rasterising and caching
# Regions rasterise on a grid without per-point polygon tests (polygons are scan
# filled), and the expensive results built on rasters (distance transforms, insets,
# iso-distance rings) are cached in memory and on disk, keyed by a hash of the
# raster itself: identical geometry costs nothing the second time, in this build or
# the next one. $INKWELL_DRAW_CACHE sets the folder (default /tmp/inkwell_draw_cache);
# INKWELL_DRAW_CACHE=0 disables the disk cache. Files are written atomically.
import hashlib as _hashlib
import os as _os
from collections import OrderedDict as _OD

_CACHE_DIR = _os.environ.get("INKWELL_DRAW_CACHE", "/tmp/inkwell_draw_cache")
_MEM = _OD()
_MEM_MAX = 48
_SDF = _OD()


def _mem_get(store, key):
    v = store.get(key)
    if v is not None:
        store.move_to_end(key)
    return v


def _mem_put(store, key, v, cap=_MEM_MAX):
    store[key] = v
    store.move_to_end(key)
    while len(store) > cap:
        store.popitem(last=False)


def _raster(region, x0, y0, res, W, H):
    """bool[H, W] of `region` at cell centres x0 + (j + .5) res, y0 + (i + .5) res."""
    if isinstance(region, Shape):
        from PIL import Image, ImageDraw
        out = np.zeros((H, W), bool)
        for ring in region.ring_list:
            if len(ring) < 3:
                continue
            im = Image.new("1", (W, H), 0)
            uv = (ring - [x0, y0]) / res - 0.5
            ImageDraw.Draw(im).polygon([(float(u), float(v)) for u, v in uv], fill=1)
            out ^= np.array(im, bool)
        return out
    if isinstance(region, _Bool):
        A = _raster(region.a, x0, y0, res, W, H)
        if region.op == "or":
            return A | _raster(region.b, x0, y0, res, W, H)
        if not A.any():
            return A
        B = _raster(region.b, x0, y0, res, W, H)
        return (A & B) if region.op == "and" else (A & ~B)
    if isinstance(region, Mask):
        xs = x0 + (np.arange(W) + 0.5) * res
        ys = y0 + (np.arange(H) + 0.5) * res
        j = np.floor((xs - region.x0) / region.res).astype(int)
        i = np.floor((ys - region.y0) / region.res).astype(int)
        mh, mw = region.m.shape
        okj, oki = (j >= 0) & (j < mw), (i >= 0) & (i < mh)
        out = np.zeros((H, W), bool)
        if okj.any() and oki.any():
            out[np.ix_(oki, okj)] = region.m[np.ix_(i[oki], j[okj])]
        return out
    xs = x0 + (np.arange(W) + 0.5) * res
    ys = y0 + (np.arange(H) + 0.5) * res
    X, Y = np.meshgrid(xs, ys)
    return region.contains(np.column_stack([X.ravel(), Y.ravel()])).reshape(H, W)


def _cache_key(kind, m, *params):
    h = _hashlib.sha1(kind.encode())
    h.update(np.asarray(m.shape, np.int64).tobytes())
    h.update(np.packbits(m).tobytes())
    h.update(np.asarray([float(p) for p in params], np.float64).round(9).tobytes())
    return h.hexdigest()


def _sdf(m, r):
    """Signed distance (mm, + inside) of a raster, memoised by its content."""
    key = _cache_key("sdf", m, r)
    sd = _mem_get(_SDF, key)
    if sd is None:
        from scipy.ndimage import distance_transform_edt
        sd = (distance_transform_edt(m) - distance_transform_edt(~m)).astype(np.float32) * np.float32(r)
        _mem_put(_SDF, key, sd, cap=6)
    return sd


def _disk_get(key, rings=False):
    v = _mem_get(_MEM, key)
    if v is not None:
        return [a.copy() for a in v] if rings else v
    if _CACHE_DIR in ("", "0"):
        return None
    path = _os.path.join(_CACHE_DIR, key[:2], key + ".npz")
    try:
        with np.load(path, allow_pickle=False) as z:
            if rings:
                flat, ends = z["flat"], z["ends"]
                v = [flat[a:b].copy() for a, b in zip(np.r_[0, ends[:-1]], ends)] if len(ends) else []
            else:
                v = np.unpackbits(z["bits"], count=int(np.prod(z["shape"]))).reshape(z["shape"]).astype(bool)
    except (OSError, KeyError, ValueError):
        return None
    _mem_put(_MEM, key, v)
    return [a.copy() for a in v] if rings else v


def _disk_put(key, v, rings=False):
    _mem_put(_MEM, key, v)
    if _CACHE_DIR in ("", "0"):
        return
    d = _os.path.join(_CACHE_DIR, key[:2])
    try:
        _os.makedirs(d, exist_ok=True)
        tmp = _os.path.join(d, f".{key}.{_os.getpid()}.tmp.npz")
        if rings:
            flat = np.vstack(v) if v else np.zeros((0, 2))
            ends = np.cumsum([len(a) for a in v]).astype(np.int64) if v else np.zeros(0, np.int64)
            np.savez(tmp, flat=flat, ends=ends)
        else:
            np.savez(tmp, bits=np.packbits(v), shape=np.asarray(v.shape, np.int64))
        _os.replace(tmp, _os.path.join(d, key + ".npz"))
    except OSError:
        pass


# ------------------------------------------------------------------ clipping
def clip_mask_runs(inside: np.ndarray):
    """Index runs [i0, i1) where inside is True."""
    d = np.diff(np.concatenate([[0], inside.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def clip_samples(S: np.ndarray, region: Region | None, refine=8, min_len=0.15):
    """Clip dense samples S[:, (t, x, y, ...)] against a region.

    Returns a list of (piece, cut_start, cut_end): sample arrays whose boundary
    samples are interpolated onto the region edge (bisection), and flags telling
    whether each end was produced by the clip (the pen stops at a mask edge)."""
    if region is None or len(S) < 2:
        return [(S, False, False)]
    inside = region.contains(S[:, 1:3])
    if inside.all():
        return [(S, False, False)]
    if not inside.any():
        return []
    out = []
    for i0, i1 in clip_mask_runs(inside):
        piece = S[i0:i1]
        cut0, cut1 = i0 > 0, i1 < len(S)
        if cut0:
            piece = np.vstack([_bisect(S[i0 - 1], S[i0], region, refine), piece])
        if cut1:
            piece = np.vstack([piece, _bisect(S[i1], S[i1 - 1], region, refine)])
        if len(piece) >= 2 and length(piece[:, 1:3]) >= min_len:
            out.append((piece, cut0, cut1))
    return out


def _bisect(a_out, b_in, region, n):
    lo, hi = 0.0, 1.0          # fraction from b_in toward a_out; b_in inside
    for _ in range(n):
        mid = 0.5 * (lo + hi)
        q = b_in + (a_out - b_in) * mid
        if region.contains(q[None, 1:3])[0]:
            lo = mid
        else:
            hi = mid
    return b_in + (a_out - b_in) * lo


def clip_polyline(p, region: Region | None, step=0.2) -> list[np.ndarray]:
    """Clip a polyline to a region; returns the inside pieces (resampled at `step`)."""
    q = resample(p, step)
    S = np.column_stack([np.zeros(len(q)), q])
    return [piece[:, 1:3] for piece, _, _ in clip_samples(S, region)]
