"""Canonical stroke (keys + interp) -> dense sample array for the C runner.

OWNER: Team A. Output columns = inkwell._lib.SAMPLE_COLS (angles in RADIANS,
t absolute; vx vy in mm/s, ax ay in mm/s^2, all analytic).

Every interpolation mode except `step` is a cubic Bezier per key segment, in
the segment parameter u = (t - t0) / h:

    linear    handles at 1/3 and 2/3 of the chord      (exactly linear)
    smooth    handles on the end points                 (smoothstep 3u^2 - 2u^3: stops at every key)
    catmull   Hermite with m_i = (v[i+1]-v[i-1]) / (t[i+1]-t[i-1]), one-sided at the ends
    monotone  Fritsch-Carlson/Brodlie PCHIP: never overshoots, flat at local extrema
    bezier    the key's own c1/c2 (xy only); missing handles = the catmull ones
    step      holds the previous key's value until the next key

Sampling guarantee (ARCHITECTURE.md 4): consecutive samples are at most
`max_px` sim pixels and `dt_max` seconds apart. Since |dB/du| <= 3 max|control
edge|, taking n >= 3 max|edge| / (max_px px) and n >= h / dt_max uniform-in-time
samples per segment guarantees it by construction (except across the jumps
of xy=step, which are jumps by definition). 1e5 keys sample in ~0.1 s.
"""
from __future__ import annotations

import itertools
import math
import operator

import numpy as np

from .._lib import SAMPLE_COLS, S_FIRST, S_LAST, S_LIFTED

CHANNELS = ("x", "y", "z", "F", "tilt", "azimuth", "rotation")
MODES = ("linear", "step", "smooth", "catmull", "monotone", "bezier")
DEFAULT_INTERP = {"xy": "catmull", "F": "monotone", "z": "monotone", "tilt": "smooth",
                  "azimuth": "smooth", "rotation": "smooth"}
_DEFAULT_VAL = {"z": 0.0, "F": 0.5, "tilt": 40.0, "azimuth": 30.0, "rotation": 0.0}
_COL = {c: i for i, c in enumerate(SAMPLE_COLS)}
MAX_SAMPLES = 50_000_000
_GET = operator.itemgetter("t", *CHANNELS)


def tangents(mode: str, kt: np.ndarray, kv: np.ndarray) -> np.ndarray:
    """Hermite tangents (value per second) at every key for catmull/monotone."""
    n = len(kt)
    h = np.maximum(np.diff(kt), 1e-12)
    d = np.diff(kv) / h
    m = np.empty(n)
    if n == 2:
        m[:] = d[0]
        return m
    if mode == "monotone":
        dl, dr, hl, hr = d[:-1], d[1:], h[:-1], h[1:]
        w1, w2 = 2 * hr + hl, hr + 2 * hl
        same = dl * dr > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            mi = (w1 + w2) / (w1 / np.where(same, dl, 1.0) + w2 / np.where(same, dr, 1.0))
        m[1:-1] = np.where(same, mi, 0.0)
    else:
        m[1:-1] = (kv[2:] - kv[:-2]) / np.maximum(kt[2:] - kt[:-2], 1e-12)
    m[0], m[-1] = d[0], d[-1]
    return m


def controls(mode: str, kt, kv, c1=None, c2=None):
    """Per-segment Bezier control values (P0, C1, C2, P1), each of length n-1."""
    p0, p1 = kv[:-1], kv[1:]
    h = np.diff(kt)
    if mode == "linear":
        dv = p1 - p0
        return p0, p0 + dv / 3, p1 - dv / 3, p1
    if mode in ("smooth", "step"):
        return p0, p0.copy(), p1.copy(), p1
    if mode == "bezier" and c1 is not None and c2 is not None:
        return p0, c1[1:], c2[1:], p1
    m = tangents("monotone" if mode == "monotone" else "catmull", kt, kv)
    return p0, p0 + m[:-1] * h / 3, p1 - m[1:] * h / 3, p1


def _bez(P0, C1, C2, P1, u, h, deriv=True):
    a = 1 - u
    v = a * a * a * P0 + 3 * u * a * a * C1 + 3 * u * u * a * C2 + u * u * u * P1
    if not deriv:
        return v, None, None
    e0, e1, e2 = C1 - P0, C2 - C1, P1 - C2
    d1 = 3 * (a * a * e0 + 2 * u * a * e1 + u * u * e2) / h
    d2 = 6 * (a * (e1 - e0) + u * (e2 - e1)) / (h * h)
    return v, d1, d2


def _keys(ev):
    keys = ev["keys"]
    n = len(keys)
    if n < 2:
        raise ValueError("a stroke needs at least two keys")
    try:                                   # canonical keys: every channel present (fast path)
        arr = np.fromiter(itertools.chain.from_iterable(map(_GET, keys)), dtype=np.float64,
                          count=n * 8).reshape(n, 8)
    except (KeyError, TypeError):
        arr = np.array([[k["t"]] + [k.get(c, _DEFAULT_VAL.get(c, 0.0)) for c in CHANNELS] for k in keys],
                       dtype=np.float64)
    kt = arr[:, 0].copy()
    if np.any(np.diff(kt) <= 0):
        raise ValueError("key times must strictly increase")
    chan = {c: arr[:, j + 1].copy() for j, c in enumerate(CHANNELS)}
    for c in ("azimuth", "rotation"):        # shortest way round: 350 -> 10 passes 0
        if np.any(np.abs(np.diff(chan[c])) > 180.0):
            chan[c] = np.unwrap(chan[c], period=360.0)
    it = dict(DEFAULT_INTERP)
    it.update(ev.get("interp") or {})
    bez = None
    if it["xy"] == "bezier":
        m = {c: tangents("catmull", kt, chan[c]) for c in "xy"}
        h = np.diff(kt)
        c1 = np.zeros((n, 2))
        c2 = np.zeros((n, 2))
        for j, c in enumerate("xy"):
            c1[1:, j] = chan[c][:-1] + m[c][:-1] * h / 3
            c2[1:, j] = chan[c][1:] - m[c][1:] * h / 3
        for i, k in enumerate(keys):
            if i and "c1" in k:
                c1[i] = k["c1"][:2]
            if i and "c2" in k:
                c2[i] = k["c2"][:2]
        bez = (c1, c2)
    return kt, chan, it, bez


def _plan(kt, chan, it, bez, px_mm, max_px, dt_max):
    """Samples per segment so both bounds hold."""
    h = np.diff(kt)
    mode = it["xy"]
    if mode == "step":
        edge = np.zeros(len(h))
    else:
        cx = controls(mode, kt, chan["x"], *(bez[0][:, 0], bez[1][:, 0]) if bez else (None, None))
        cy = controls(mode, kt, chan["y"], *(bez[0][:, 1], bez[1][:, 1]) if bez else (None, None))
        edge = np.maximum.reduce([np.hypot(cx[1] - cx[0], cy[1] - cy[0]),
                                  np.hypot(cx[2] - cx[1], cy[2] - cy[1]),
                                  np.hypot(cx[3] - cx[2], cy[3] - cy[2])])
    need = np.maximum(3.0 * edge / (max_px * px_mm), h / dt_max) / 0.98
    n = np.maximum(1, np.ceil(need)).astype(np.int64)
    if n.sum() > MAX_SAMPLES:
        raise ValueError(f"stroke needs {int(n.sum())} samples (limit {MAX_SAMPLES}): split it")
    return n


def _times(kt, n):
    S = len(n)
    tot = int(n.sum())
    seg = np.repeat(np.arange(S), n)
    start = np.repeat(np.cumsum(n) - n, n)
    u = (np.arange(tot) - start) / n[seg]
    seg = np.append(seg, S - 1)
    u = np.append(u, 1.0)
    return seg, u


def _coef(mode, kt, kv, cc=None):
    """Per-segment power-basis coefficients: v(u) = a0 + a1 u + a2 u^2 + a3 u^3."""
    P0, C1, C2, P1 = controls(mode, kt, kv, *(cc if cc else (None, None)))
    e0, e1, e2 = C1 - P0, C2 - C1, P1 - C2
    return P0, 3 * e0, 3 * (e1 - e0), e2 - 2 * e1 + e0


def _eval(mode, kt, kv, seg, u, cc=None, deriv=False):
    if kv[0] == kv[-1] and np.all(kv == kv[0]) and (mode != "bezier" or cc is None):
        v = np.full(len(u), kv[0])
        z = np.zeros(len(u)) if deriv else None
        return v, z, z
    if mode == "step":
        v = np.where(u < 1.0, kv[:-1][seg], kv[1:][seg])
        z = np.zeros_like(v)
        return v, z, z
    a0, a1, a2, a3 = (c[seg] for c in _coef(mode, kt, kv, cc))
    v = ((a3 * u + a2) * u + a1) * u + a0
    if not deriv:
        return v, None, None
    hs = np.diff(kt)[seg]
    d1 = ((3 * a3 * u + 2 * a2) * u + a1) / hs
    d2 = (6 * a3 * u + 2 * a2) / (hs * hs)
    return v, d1, d2


def evaluate(ev: dict, t_rel) -> dict:
    """Channel values at times t_rel (seconds from the stroke start), base units."""
    kt, chan, it, bez = _keys(ev)
    t = np.clip(np.asarray(t_rel, dtype=np.float64), kt[0], kt[-1])
    seg = np.clip(np.searchsorted(kt, t, side="right") - 1, 0, len(kt) - 2)
    u = np.clip((t - kt[seg]) / np.diff(kt)[seg], 0.0, 1.0)
    out = {}
    for j, c in enumerate(CHANNELS):
        mode = it["xy"] if c in "xy" else it.get(c, "smooth")
        cc = (bez[0][:, j], bez[1][:, j]) if (bez is not None and c in "xy") else None
        out[c] = _eval(mode, kt, chan[c], seg, u, cc)[0]
    return out


def sample_stroke(ev: dict, px_mm: float, max_px: float = 0.3, dt_max: float = 0.002) -> np.ndarray:
    """Canonical stroke event -> (n, 13) float64 samples (see module doc)."""
    kt, chan, it, bez = _keys(ev)
    n = _plan(kt, chan, it, bez, px_mm, max_px, dt_max)
    seg, u = _times(kt, n)
    N = len(u)
    out = np.zeros((N, len(SAMPLE_COLS)))
    h = np.diff(kt)
    out[:, _COL["t"]] = kt[seg] + u * h[seg] + float(ev.get("t", 0.0))
    for j, c in enumerate("xy"):
        cc = (bez[0][:, j], bez[1][:, j]) if bez is not None else None
        v, d1, d2 = _eval(it["xy"], kt, chan[c], seg, u, cc, deriv=True)
        out[:, _COL[c]] = v
        out[:, _COL["v" + c]] = d1
        out[:, _COL["a" + c]] = d2
    for c in ("z", "F", "tilt", "azimuth", "rotation"):
        mode = it.get(c, "smooth")
        if mode == "bezier":
            mode = "catmull"
        v = _eval(mode, kt, chan[c], seg, u)[0]
        out[:, _COL[c]] = np.radians(v) if c in ("tilt", "azimuth", "rotation") else v
    flags = np.zeros(N)
    flags[0] += S_FIRST
    flags[-1] += S_LAST
    flags += np.where((out[:, _COL["F"]] < 0) & (out[:, _COL["z"]] > 0), S_LIFTED, 0)
    out[:, _COL["flags"]] = flags
    return out


def _seg_eval(mode, t, kt, kv, c1=None, c2=None):
    """Compatibility helper: evaluate one scalar channel at absolute key-relative times t."""
    kt = np.asarray(kt, dtype=np.float64)
    kv = np.asarray(kv, dtype=np.float64)
    t = np.asarray(t, dtype=np.float64)
    seg = np.clip(np.searchsorted(kt, t, side="right") - 1, 0, len(kt) - 2)
    u = np.clip((t - kt[seg]) / np.maximum(np.diff(kt)[seg], 1e-12), 0, 1)
    cc = (np.asarray(c1, float), np.asarray(c2, float)) if (mode == "bezier" and c1 is not None) else None
    return _eval(mode, kt, kv, seg, u, cc)[0]


def stroke_length(ev: dict, px_mm: float = 0.0635) -> float:
    """Arc length of the stroke path in mm (from a dense sampling)."""
    a = sample_stroke(ev, px_mm, max_px=1.0, dt_max=0.01)
    return float(np.hypot(np.diff(a[:, 1]), np.diff(a[:, 2])).sum())
