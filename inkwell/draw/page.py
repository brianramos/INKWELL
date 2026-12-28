"""Page and Canvas: collect a drawing performance and emit NIB.  OWNER: Team F.

A Canvas is anything you can draw on: the Page itself, or a Panel (a local
coordinate frame plus a clip region). Drawing calls run the hand model at once
but are **clipped and emitted lazily** (at `text()`/`save()`), so balloons and
captions reserved later still knock the art out underneath them.

    pg = Page(size=(170, 260), seed=3, title="demo")
    pg.line((10, 10), (80, 30))                    # nib, flicked ends
    pg.ruler((10, 40), (150, 40), tool="tech")     # ruler + technical pen
    pg.save("out/demo.nib"); pg.render("out/demo.png", dpi=200)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import geom
from .geom import Region
from .hand import AZ, TILT, F, T, X, Y, Hand, style

_FCOL = F                 # force column of dense samples (stroke() shadows the name F)


def _f(v, nd=3):
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# Standard rack: name -> (base preset, params, kind of loading)
RACK = {
    "pen":      ("nikko-g", {}),         # main figure line (G-pen), pressure swell
    "crow":     ("hunt-102", {}),        # crowquill: fine detail and hatching
    "brush":    ("sable-2", {}),         # inking brush: bold lines, spotting blacks
    "bigbrush": ("sable-6", {}),         # big fills
    "tech":     ("rapido-050", {}),      # panel borders, balloons, ruled lines
    "fine":     ("rapido-018", {}),      # fine mechanical lines
    "letter":   ("rapido-035", {}),      # lettering
    "letter_bold": ("rapido-050", {}),   # bold lettering, shouts
    "marker":   ("fineliner-08", {}),
}
DIP_TYPES = {"pointed-nib", "broad-nib", "quill", "brush"}
# how each kind of tool is held (deg from vertical); None = the hand's own tilt
TOOL_TILT = {"technical-pen": 6.0, "brush": 24.0, "felt": 28.0, "rollerball": 30.0,
             "ballpoint": 34.0, "pointed-nib": None, "quill": None, "broad-nib": None}
# a comfortable cruise speed per kind of tool (mm/s); None = the hand's speed
TOOL_SPEED = {"technical-pen": 45.0, "pointed-nib": 60.0, "quill": 55.0, "broad-nib": 45.0,
              "brush": 90.0, "felt": 70.0, "rollerball": 70.0, "ballpoint": 80.0}
DIP_SETTINGS = {"pointed-nib": "depth=3mm dwell=0.35s wipe=0.35",
                "broad-nib": "depth=3mm dwell=0.4s wipe=0.3",
                "quill": "depth=4mm dwell=0.5s wipe=0.3",
                "brush": "depth=7mm dwell=0.9s wipe=0.45"}
# seconds after a dip when the NIB compiler calls a dip tool dry (nib/compiler.py DRY_AFTER);
# the library re-dips a tool idle longer than 85% of it (E01 p12: a crowquill idle through
# a long session drew nothing)
DRY_AFTER = {"pointed-nib": 90.0, "broad-nib": 90.0, "quill": 120.0, "brush": 300.0}
# mm of 'standard' line a full dip lasts (consumption = length * max(0.4, F/0.5); for a
# brush length * max(1.0, F/0.5), since a lightly pressed brush rides high and greys sooner).
# The brush figure is for a sable-2 (No. 2, 40 uL); other brushes scale it by capacity /
# diameter (sable-6: 162 mm). E02: 260 let a No. 2 run dry mid-fill (grey halos).
DIP_BUDGET = {"pointed-nib": 170.0, "broad-nib": 120.0, "quill": 240.0, "brush": 90.0}
_HAIR_SPRING = {"sable": 0.8, "synthetic": 0.9, "squirrel": 0.3, "goat": 0.25, "wolf": 0.85, "mixed": 0.6}


def _preset_types():
    try:
        from .. import schema
        out = {}
        for tname, T_ in schema.tool_types().items():
            out[tname] = (tname, {})
            for pname, pv in T_.presets.items():
                out[pname] = (tname, dict(pv))
        return out
    except Exception:                                   # pragma: no cover
        return {}


_TYPES = None


def tool_type(base: str) -> tuple[str, dict]:
    global _TYPES
    if _TYPES is None:
        _TYPES = _preset_types()
    return _TYPES.get(base, ("pointed-nib", {}))


def nominal_width(ttype: str, preset: dict, F: float) -> float:
    """Rough line width (mm) a tool gives at force F: used to space fills."""
    F = max(F, 0.0)
    if ttype == "technical-pen":
        return float(preset.get("tube_diameter", 0.35))
    if ttype == "felt":
        return float(preset.get("tip_diameter", 0.4)) * (1 + 0.2 * F)
    if ttype in ("rollerball", "ballpoint"):
        return float(preset.get("ball_diameter", 0.7)) * 0.6
    if ttype == "brush":
        # Team E's measured sable-2 widths (docs/tools_e_notes.md), scaled by diameter
        d = float(preset.get("diameter", 2.4)) / 2.4
        Fs = (0.0, 0.02, 0.1, 0.3, 0.6, 1.2, 3.0)
        Ws = (0.15, 0.34, 1.1, 2.8, 3.6, 4.7, 6.0)
        return float(np.interp(F, Fs, Ws)) * d
    if ttype == "quill":
        return float(preset.get("opening_width", 0.6)) * (0.5 + 0.6 * F)
    if ttype == "broad-nib":
        return float(preset.get("width", 2.0)) * 0.7
    stiff = float(preset.get("stiffness", 1.4))
    return 0.07 + min(F / max(stiff, 0.1), float(preset.get("max_splay", 1.0))) * 0.75


def nominal_widths(ttype: str, preset: dict, F) -> np.ndarray:
    """nominal_width for an array of forces (vectorised; same model)."""
    F = np.maximum(np.asarray(F, float), 0.0)
    if ttype == "technical-pen":
        return np.full(F.shape, float(preset.get("tube_diameter", 0.35)))
    if ttype == "felt":
        return float(preset.get("tip_diameter", 0.4)) * (1 + 0.2 * F)
    if ttype in ("rollerball", "ballpoint"):
        return np.full(F.shape, float(preset.get("ball_diameter", 0.7)) * 0.6)
    if ttype == "brush":
        d = float(preset.get("diameter", 2.4)) / 2.4
        return np.interp(F, (0.0, 0.02, 0.1, 0.3, 0.6, 1.2, 3.0), (0.15, 0.34, 1.1, 2.8, 3.6, 4.7, 6.0)) * d
    if ttype == "quill":
        return float(preset.get("opening_width", 0.6)) * (0.5 + 0.6 * F)
    if ttype == "broad-nib":
        return np.full(F.shape, float(preset.get("width", 2.0)) * 0.7)
    stiff = float(preset.get("stiffness", 1.4))
    return 0.07 + np.minimum(F / max(stiff, 0.1), float(preset.get("max_splay", 1.0))) * 0.75


def brush_overshoot(preset: dict, F: float, end: str = "end") -> float:
    """How far (mm) a brush deposits past the end of its path when it stops at a clip edge.

    The engine lays the contact patch along the bend direction, which trails the motion:
    the front runs ~0.38 Lc ahead of the handle (past the end) and the tip trails ~0.62 Lc
    behind (before the start), Lc = the pressed contact length. Calibrated on sable-2 and
    sable-6 renders (E02): end 1.8-3.8 mm, start 2.0-5.4 mm. F = force at that end."""
    L = float(preset.get("length", 14.0))
    D = float(preset.get("diameter", 3.2))
    stiff = float(preset.get("stiffness", 0.5))
    hs = _HAIR_SPRING.get(str(preset.get("hair", "sable")), 0.8)
    f_full = max(0.05, (0.22 + 1.4 * stiff) * (D / 3.0) ** 2 * (14.0 / max(L, 1e-3)) * (0.7 + 0.3 * hs))
    c = 1.0 - math.exp(-1.8 * max(float(F), 0.0) / f_full)
    Lc = L * min(0.95, 0.03 + 0.8 * c)
    return 0.55 * Lc + 0.1 if end == "start" else 0.45 * Lc + 0.2


def force_for_width(ttype: str, preset: dict, width: float, F_max: float = 3.0) -> float | None:
    """The force at which nominal_width reaches `width` (None if the tool cannot be that thin)."""
    if nominal_width(ttype, preset, 0.0) > width:
        return None
    lo, hi = 0.0, F_max
    if nominal_width(ttype, preset, hi) <= width:
        return hi
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if nominal_width(ttype, preset, mid) <= width:
            lo = mid
        else:
            hi = mid
    return lo


@dataclass
class _ToolInfo:
    name: str
    base: str
    ttype: str
    preset: dict
    ink: str = "india"
    left: float = 0.0           # remaining dip budget (mm)
    loaded: bool = False
    load_t: float = 0.0         # estimated clock (s) of the last load
    overrides: dict = field(default_factory=dict)


@dataclass
class _StrokeOp:
    S: np.ndarray               # dense samples in the canvas frame
    tool: str
    canvas: "Canvas"
    clip: object = None         # Region, callable -> Region, or None
    hand: Hand | None = None
    note: str = ""
    extra_gap: float = 0.0


@dataclass
class _RawOp:
    text: str
    canvas: "Canvas" = None
    ev: tuple = None


class _DistField:
    """Signed distance (mm, + inside) to the edge of a Region, built lazily in square tiles
    at a fine resolution (CLIP_RES) only where strokes are tested: clip tests near thin
    reserved whites stay exact without rasterising a whole panel finely. Tiles are kept in
    a small LRU shared by all fields (float16: ~0.002 mm steps at a few mm)."""
    TILE = 256
    _LRU: "OrderedDict" = None
    _MAX_TILES = 360

    def __init__(self, region, bounds, res):
        self.region, self.res = region, float(res)
        self.x0, self.y0, self.x1, self.y1 = bounds

    @classmethod
    def _lru(cls):
        if cls._LRU is None:
            from collections import OrderedDict
            cls._LRU = OrderedDict()
        return cls._LRU

    def _tile(self, ti, tj, need):
        lru = self._lru()
        key = (id(self), ti, tj)
        hit = lru.get(key)
        if hit is not None and hit[0] is self and hit[1] >= need:
            lru.move_to_end(key)
            return hit[2]
        from scipy.ndimage import distance_transform_edt as edt
        r, T = self.res, self.TILE
        pad = int(math.ceil(need / r)) + 3
        wx0 = self.x0 + (tj * T - pad) * r
        wy0 = self.y0 + (ti * T - pad) * r
        n = T + 2 * pad
        m = np.zeros((n + 2, n + 2), bool)              # one ring of 'outside' round the window
        m[1:-1, 1:-1] = geom._raster(self.region, wx0, wy0, r, n, n)
        if m.any():
            sd = (np.maximum(edt(m) - 0.5, 0.0) - np.maximum(edt(~m) - 0.5, 0.0)) * r
        else:
            sd = np.full(m.shape, -need - 1.0)
        core = sd[1 + pad:1 + pad + T, 1 + pad:1 + pad + T].astype(np.float16)
        lru[key] = (self, pad * r - 2 * r, core)
        lru.move_to_end(key)
        while len(lru) > self._MAX_TILES:
            lru.popitem(last=False)
        return core

    def sd(self, P, need):
        """Signed distance at points P (N, 2); exact up to `need` mm (larger is reported >= need)."""
        P = np.asarray(P, float).reshape(-1, 2)
        out = np.full(len(P), -1e9)
        r, T = self.res, self.TILE
        j = np.floor((P[:, 0] - self.x0) / r).astype(np.int64)
        i = np.floor((P[:, 1] - self.y0) / r).astype(np.int64)
        ok = (P[:, 0] >= self.x0) & (P[:, 0] < self.x1) & (P[:, 1] >= self.y0) & (P[:, 1] < self.y1)
        if not ok.any():
            return out
        ti, tj = i // T, j // T
        idx = np.flatnonzero(ok)
        keys = ti[idx] * 1000003 + tj[idx]
        for kk in np.unique(keys):
            sel = idx[keys == kk]
            core = self._tile(int(ti[sel[0]]), int(tj[sel[0]]), need)
            out[sel] = core[i[sel] - ti[sel[0]] * T, j[sel] - tj[sel[0]] * T]
        return out


CLIP_RES = 0.04          # mm: resolution of the stroke clip tests (E01: ~0.12 mm per panel)


class _ClipSpec:
    """A stroke's clip: the canvas clip (panel minus reserved areas) and an optional
    extra Region, intersected and tested per SAMPLE against that sample's own half width
    (from its force): wide tools stop at panel borders, balloons, captions and reserved
    whites with their EDGE, and a stroke whose force swells is no longer chopped along its
    whole length at the half width of its peak. Tests use a 0.04 mm signed-distance field
    built in tiles where strokes run. A clip on Region.everything() is bounded by the canvas.
    Calling the spec with a half width d still returns a Region (the old interface)."""
    __slots__ = ("canvas", "extra")
    _CACHE: dict = {}            # (id(extra), d) -> (extra, shrunk region, combined)
    _FIELDS: dict = {}           # (id(canvas), n reserved, id(extra)) -> (canvas, extra, field)

    def __init__(self, canvas, extra=None):
        self.canvas, self.extra = canvas, extra

    def _combined(self):
        """(region, bounds) of the clip before any width inset; (None, None) = no clip."""
        base, bb = self.canvas._clip_field()
        ex = self.extra
        if ex is None:
            return base, bb
        ebb = _finite_bbox(ex.bbox())
        cb = self.canvas._canvas_bounds()
        if bb is None:
            bb = cb
        bb = (max(bb[0], ebb[0]), max(bb[1], ebb[1]), min(bb[2], ebb[2]), min(bb[3], ebb[3]))
        return (ex if base is None else base & ex), bb

    def field(self):
        nres = len(self.canvas.page._reserved_for(self.canvas))
        key = (id(self.canvas), nres, id(self.extra))
        hit = _ClipSpec._FIELDS.get(key)
        if hit is None or hit[0] is not self.canvas or hit[1] is not self.extra:
            region, bb = self._combined()
            f = None
            if region is not None:
                pad = 0.5
                bb = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
                if bb[2] <= bb[0] or bb[3] <= bb[1]:
                    region, bb = geom.Region.nothing(), (0.0, 0.0, CLIP_RES, CLIP_RES)
                f = _DistField(region, bb, CLIP_RES)
            if len(_ClipSpec._FIELDS) > 256:
                _ClipSpec._FIELDS.clear()
            hit = _ClipSpec._FIELDS[key] = (self.canvas, self.extra, f)
        return hit[2]

    def clip(self, S, info=None, refine=8, min_len=0.15):
        """Clip dense samples S against the clip, each sample held its own half width
        (from its force) inside. Returns [(piece, cut_start, cut_end)] like geom.clip_samples."""
        fld = self.field()
        if fld is None or len(S) < 2:
            return [(S, False, False)]

        def hw_of(Fv):
            if info is None:
                return np.zeros(np.shape(Fv))
            return 0.5 * nominal_widths(info.ttype, info.preset, Fv)

        tol = 0.5 * fld.res                     # the raster's own uncertainty (0.02 mm)
        hw = hw_of(S[:, F]) - tol
        need = float(hw.max()) + 0.2
        inside = fld.sd(S[:, 1:3], need) >= hw
        if inside.all():
            return [(S, False, False)]
        if not inside.any():
            return []

        def ok(q):
            return bool(fld.sd(q[None, 1:3], need)[0] >= hw_of(np.array([q[F]]))[0] - tol)

        def bis(a_out, b_in):
            lo, hi = 0.0, 1.0
            for _ in range(refine):
                mid = 0.5 * (lo + hi)
                if ok(b_in + (a_out - b_in) * mid):
                    lo = mid
                else:
                    hi = mid
            return b_in + (a_out - b_in) * lo

        out = []
        for i0, i1 in geom.clip_mask_runs(inside):
            piece = S[i0:i1]
            cut0, cut1 = i0 > 0, i1 < len(S)
            if cut0:
                piece = np.vstack([bis(S[i0 - 1], S[i0]), piece])
            if cut1:
                piece = np.vstack([piece, bis(S[i1], S[i1 - 1])])
            if len(piece) >= 2 and geom.length(piece[:, 1:3]) >= min_len:
                out.append((piece, cut0, cut1))
        return out

    def __call__(self, d=0.0):
        base = self.canvas.clip_region_d(d)
        if self.extra is None:
            return base
        k = round(max(d, 0.0), 1)
        key = (id(self.extra), id(base), k)
        hit = _ClipSpec._CACHE.get(key)
        if hit is None or hit[0] is not self.extra or hit[1] is not base:
            ex = self.extra
            if _unbounded(ex.bbox()):
                ex = ex & geom.Region.rect(*_xywh(self.canvas._canvas_bounds()))
            ex = ex.inset(k) if k > 0.05 else ex
            if base is not None:
                ex = (base & ex)
                ex = geom.Region.inset(ex, 0.0)       # rasterise the combination once
            if len(_ClipSpec._CACHE) > 512:
                _ClipSpec._CACHE.clear()
            hit = _ClipSpec._CACHE[key] = (self.extra, base, ex)
        return hit[2]


def _unbounded(bb, lim=1e5):
    return not all(np.isfinite(bb)) or max(abs(float(v)) for v in bb) > lim


def _finite_bbox(bb, lim=1e5):
    return tuple(float(np.clip(v, -lim, lim)) for v in bb)


def _xywh(bb):
    return (bb[0], bb[1], max(bb[2] - bb[0], 0.0), max(bb[3] - bb[1], 0.0))


def clear_caches():
    """Opt-in: empty the drawing library's IN-MEMORY raster caches (clip fields, insets,
    distance fields) of this process. It touches no file and leaves the on-disk cache
    ($INKWELL_DRAW_CACHE) alone. Nothing in the library or the page template calls it."""
    _ClipSpec._CACHE.clear()
    _ClipSpec._FIELDS.clear()
    if _DistField._LRU is not None:
        _DistField._LRU.clear()
    geom._MEM.clear()
    geom._SDF.clear()


class Canvas:
    """Drawing surface with a local frame (ox, oy) and an optional clip region.

    All coordinates are mm in the canvas frame (panel-local for panels)."""
    page: "Page"
    ox: float = 0.0
    oy: float = 0.0
    name: str = "page"

    # -- clipping ---------------------------------------------------------
    def clip_region(self) -> Region | None:
        """The region strokes are clipped to (evaluated lazily at emission)."""
        return None

    def clip_region_d(self, d=0.0) -> Region | None:
        """The clip region for a tool of half width d mm (see _ClipSpec)."""
        return self.clip_region()

    def _canvas_bounds(self):
        """A finite box (canvas frame) that holds everything that can print on this canvas."""
        pg, E = self.page, 25.0
        return (-self.ox - E, -self.oy - E, pg.w - self.ox + E, pg.h - self.oy + E)

    def _clip_field(self):
        """(region, bbox) the clip-distance field is built on (None, None: no canvas clip)."""
        r = self.clip_region()
        if r is None:
            return None, None
        return r, _finite_bbox(r.bbox())

    def _clip(self, clip):
        if clip is False:
            return None
        if clip is None:
            return _ClipSpec(self)
        if isinstance(clip, Region):
            return _ClipSpec(self, clip)
        return clip

    # -- core stroke ------------------------------------------------------
    def stroke(self, points, tool=None, F=None, taper=(1, 1), mode="free", speed=None,
               F_profile=None, hand=None, clip=None, tilt=None, az=None, dwell=0.0,
               overshoot=None, hook=None, note="", extra_gap=0.0, F_cap=None):
        """One pen-down stroke along a polyline (mm, canvas frame).

        tool      rack name ('pen', 'crow', 'brush', 'tech', ...) or a tool you defined
        F         peak force in N (nib 0.3-1.2, brush 0.2-1.0, tech pen 0.3-0.6)
        taper     (start, end): 1 = flicked hairline, 0 = blunt; or one number for both
        mode      'free' | 'ruler' | 'guide'
        clip      None = canvas clip, False = no clip, or a Region (intersected). The clip
                  holds each sample its own half width (from its force) inside; a brush
                  end cut by it is stopped short by the brush's overshoot (Page.overshoot)
        F_cap     optional ceiling on the hand's force (an even, controlled pressure: the
                  hand otherwise swells to ~1.2-1.6 x F on pulled and slow passages)
        """
        pg = self.page
        tool = tool or "pen"
        info = pg._need(tool)
        h = style(hand) if hand is not None else pg.hand
        if tilt is None:
            tilt = TOOL_TILT.get(info.ttype)
        if speed is None and hand is None:
            sp = TOOL_SPEED.get(info.ttype)
            speed = sp * h.speed / 85.0 if sp else None
        pg._sid += 1
        p = geom.pts(points)
        if len(p) < 2 or geom.length(p) < 1e-3:
            p = np.vstack([p[:1], p[:1] + [0.03, 0.0]])
        S = h.perform(p, F=F, taper=taper, mode=mode, speed=speed, F_profile=F_profile,
                      t0_session=pg._clock_est, sid=pg._sid, tilt=tilt, az=az, dwell=dwell,
                      overshoot=overshoot, hook=hook)
        if F_cap is not None:
            S[:, _FCOL] = np.minimum(S[:, _FCOL], float(F_cap))
        pg._clock_est += float(S[-1, T]) + 0.2
        pg.ops.append(_StrokeOp(S, tool, self, self._clip(clip), h, note, extra_gap))
        return self

    # -- primitives --------------------------------------------------------
    def line(self, p0, p1, F=None, tool=None, taper=(1, 1), duration=None, tilt=None, az=None, **kw):
        """Freehand straight line. (Old skeleton form F=(a, b, c), duration=... still works.)"""
        p = geom.resample([p0, p1], 0.25)
        if isinstance(F, (tuple, list)):
            pk = max(max(F), 1e-3)
            kw.setdefault("F_profile", [(0, F[0] / pk), (0.5, F[1] / pk), (1, F[2] / pk)])
            F, taper = pk, (0, 0)
        if duration:
            kw.setdefault("speed", geom.length(p) / max(duration, 1e-3))
        return self.stroke(p, tool=tool, F=F, taper=taper, tilt=tilt, az=az, **kw)

    def polyline(self, points, **kw):
        """Straight segments through points in one stroke (the hand slows at corners)."""
        return self.stroke(geom.resample(points, 0.25), **kw)

    def curve(self, points, closed=False, **kw):
        """Smooth spline through points, one stroke."""
        return self.stroke(geom.spline(points, closed=closed), **kw)

    def bezier(self, p0, c1, c2, p3, **kw):
        return self.stroke(geom.bezier(p0, c1, c2, p3), **kw)

    def arc(self, center, r, a0, a1, **kw):
        """Arc from angle a0 to a1 in degrees (clockwise on the page)."""
        return self.stroke(geom.arc(center, r, a0, a1), **kw)

    def ellipse(self, center, rx, ry=None, rot=0.0, guide=False, start=None, strokes=None, **kw):
        """Ellipse. guide=True: drawn on an ellipse template (perfect, one stroke).
        Freehand ellipses are drawn in 2 overlapping strokes like a real hand."""
        ry = rx if ry is None else ry
        a0 = self.page._rand(0, 360) if start is None else start
        if guide:
            kw.setdefault("tool", "tech")
            return self.stroke(geom.ellipse(center, rx, ry, rot, a0, a0 + 365), mode="guide",
                               taper=kw.pop("taper", (0.2, 0.2)), **kw)
        n = strokes or (1 if max(rx, ry) < 4 else 2)
        span = 360.0 / n
        for i in range(n):
            self.stroke(geom.ellipse(center, rx, ry, rot, a0 + i * span - 6, a0 + (i + 1) * span + 6),
                        **kw)
        return self

    def circle(self, center, r, **kw):
        return self.ellipse(center, r, r, **kw)

    def path(self, d, **kw):
        """SVG path data (mm). Each subpath (each M) is its own stroke."""
        for sp in geom.svg_path(d):
            self.stroke(sp, **kw)
        return self

    def ruler(self, p0, p1, tool="tech", F=None, overshoot=0.0, **kw):
        """Straight line along a ruler: constant speed and tilt, no sideways tremor."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        if overshoot:
            d = (p1 - p0) / max(np.hypot(*(p1 - p0)), 1e-9)
            p0, p1 = p0 - d * overshoot, p1 + d * overshoot
        kw.setdefault("taper", (0.05, 0.05))
        kw.setdefault("extra_gap", 0.6)
        return self.stroke(geom.resample([p0, p1], 0.25), tool=tool, F=F, mode="ruler", **kw)

    def dot(self, p, F=0.5, tool="crow", dwell=0.04, size=0.0, **kw):
        """A dot: pen set down, rests, lifts (size > 0 draws a tiny circle)."""
        p = np.asarray(p, float)
        pts = geom.ellipse(p, size, size, 0, 0, 360) if size > 0.05 else np.vstack([p, p + [0.04, 0.02]])
        return self.stroke(pts, tool=tool, F=F, taper=(0, 0.3), dwell=dwell, speed=20,
                           overshoot=0, **kw)

    def wait(self, seconds):
        """Let ink dry (time passes on the clock)."""
        self.page.ops.append(_RawOp(f"wait {_f(seconds)}s", self, ("wait", float(seconds))))
        self.page._clock_est += seconds
        return self

    # -- fills and effects (implemented in fills.py) ------------------------
    def hatch(self, region, angle=45, spacing=1.0, **kw):
        from . import fills
        return fills.hatch(self, region, angle, spacing, **kw)

    def crosshatch(self, region, angles=(45, -45), spacing=1.0, **kw):
        from . import fills
        return fills.crosshatch(self, region, angles, spacing, **kw)

    def contour_hatch(self, region, **kw):
        from . import fills
        return fills.contour_hatch(self, region, **kw)

    def flow_hatch(self, region, field, spacing=1.0, **kw):
        from . import fills
        return fills.flow_hatch(self, region, field, spacing, **kw)

    def stipple(self, region, **kw):
        from . import fills
        return fills.stipple(self, region, **kw)

    def spot(self, region, **kw):
        from . import fills
        return fills.spot(self, region, **kw)

    def tone(self, region, value, **kw):
        from . import fills
        return fills.tone(self, region, value, **kw)

    def rain(self, region, **kw):
        from . import fills
        return fills.rain(self, region, **kw)

    def speed_lines(self, region, **kw):
        from . import fills
        return fills.speed_lines(self, region, **kw)

    def glint(self, center, size=4.0, **kw):
        from . import fills
        return fills.glint(self, center, size, **kw)

    def sparkle(self, center, size=3.0, **kw):
        from . import fills
        return fills.sparkle(self, center, size, **kw)

    # -- lettering ----------------------------------------------------------
    def letter(self, text, at, size=2.6, **kw):
        """Hand-letter text at `at` (top-left of block unless align='center')."""
        from . import lettering
        return lettering.letter(self, text, at, size=size, **kw)

    def balloon(self, text, at, tail=None, **kw):
        from . import balloons
        return balloons.balloon(self, text, at, tail=tail, **kw)

    def thought(self, text, at, tail=None, **kw):
        from . import balloons
        return balloons.thought(self, text, at, tail=tail, **kw)

    def burst(self, text, at, tail=None, **kw):
        from . import balloons
        return balloons.burst(self, text, at, tail=tail, **kw)

    def caption(self, text, at, width=None, **kw):
        from . import balloons
        return balloons.caption(self, text, at, width=width, **kw)

    def sfx(self, text, at, size=14.0, **kw):
        from . import balloons
        return balloons.sfx(self, text, at, size=size, **kw)

    def reserve(self, region: Region):
        """Keep art out of a region (balloons and captions do this automatically)."""
        self.page._reserved_for(self).append(region)
        return self


class Page(Canvas):
    """A sheet: header, tools, inks, and the ordered performance.

    Page(size=(w, h) mm, dpi, paper preset, seed, title, hand style name or Hand)"""

    def __init__(self, size=(210, 297), dpi=400, paper="bristol-vellum", seed=1, title="",
                 hand="crisp", paper_params=None, ink="india", rack=None, *, providence=None):
        from ..providence import resolve
        self.providence = resolve(providence)
        self._render_mode = providence
        self.authored_seed = int(seed)
        seed = self.providence.seed(seed, "drawing")
        if self.providence.mode != "fixed":
            seed &= (1 << 52) - 1  # exact when written through a NIB numeric literal
        self.page = self
        self.w, self.h = float(size[0]), float(size[1])
        self.dpi, self.seed, self.title = dpi, seed, title
        self.paper, self.paper_params = paper, dict(paper_params or {})
        self.hand = style(hand).but(seed=seed, providence="fixed")  # already composed
        self.inks = {}
        self.tools: dict[str, _ToolInfo] = {}
        self.defs: list[str] = []
        self.ops: list = []
        self.rack = dict(RACK, **(rack or {}))
        self.default_ink = ink
        self._sid = 0
        self._clock_est = 0.0
        self._rng = np.random.default_rng(seed)
        self._reserved = {}
        self.dip_budget = dict(DIP_BUDGET)
        self.settle = None          # s of drying before the scan (page `settle=`), e.g. 60
        self.ink(ink, ink)

    # -- definitions --------------------------------------------------------
    def raw(self, text: str):
        """Append literal NIB (escape hatch)."""
        self.ops.append(_RawOp(text, self))
        return self

    def ink(self, name, base, **params):
        if name not in self.inks:
            props = " ".join(f"{k}={v}" for k, v in params.items())
            self.defs.append(f"ink {name} = {base}" + (f" {{ {props} }}" if props else ""))
            self.inks[name] = base
        return self

    def tool(self, name, base, ink=None, **params):
        """Define a tool from a type or preset: pg.tool('g', 'zebra-g', stiffness=1.1)."""
        ttype, preset = tool_type(base)
        preset = dict(preset, **{k: v for k, v in params.items() if isinstance(v, (int, float))})
        props = " ".join(f"{k}={v}" for k, v in params.items())
        self.defs.append(f"tool {name} = {base}" + (f" {{ {props} }}" if props else ""))
        self.tools[name] = _ToolInfo(name, base, ttype, preset, ink or self.default_ink,
                                     overrides=dict(params))
        return self

    def _need(self, name):
        if name in self.tools:
            return self.tools[name]
        if name in self.rack:
            base, params = self.rack[name]
            self.tool(name, base, **params)
            return self.tools[name]
        ttype, _ = tool_type(name)
        if name in (_TYPES or {}):
            self.tool(name, name)
            return self.tools[name]
        raise KeyError(f"unknown tool {name!r}: define it with page.tool(name, preset) "
                       f"or use one of {sorted(self.rack)}")

    def dip(self, tool, ink=None, depth=None, dwell=None, wipe=None):
        """Explicit dip (the library also dips automatically when a tool runs dry).

        depth/dwell/wipe override the tool type's usual dip, e.g. a starved brush for
        dry brush: pg.dip("bigbrush", depth="2.5mm", dwell="0.15s", wipe=0.97)."""
        info = self._need(tool)
        ink = ink or info.ink
        settings = info.ttype
        if depth is not None or dwell is not None or wipe is not None:
            base = dict(kv.split("=") for kv in DIP_SETTINGS.get(info.ttype, "").split())
            if depth is not None:
                base["depth"] = depth if isinstance(depth, str) else f"{float(depth):g}mm"
            if dwell is not None:
                base["dwell"] = dwell if isinstance(dwell, str) else f"{float(dwell):g}s"
            if wipe is not None:
                base["wipe"] = f"{float(wipe):g}"
            settings = " ".join(f"{k}={v}" for k, v in base.items())
        self.ops.append(_RawOp("", self, ("dip", tool, ink, settings)))
        self.ops.append(("_reset_budget", tool))
        return self

    def wipe(self, tool, amount=0.5):
        """Wipe the tool on a rag, removing `amount` (0..1) of its load (NIB `wipe`)."""
        self._need(tool)
        self.ops.append(_RawOp("", self, ("wipe", tool, float(amount))))
        return self

    def width(self, tool, F=None):
        """Estimated line width (mm) of a tool at force F."""
        info = self._need(tool)
        return nominal_width(info.ttype, info.preset, self.hand.pressure if F is None else F)

    def overshoot(self, tool, F=None, end="end"):
        """How far (mm) a brush deposits past the start/end of its path where it stops at a
        clip edge (0 for other tools). The library stops clipped brush ends short by this."""
        info = self._need(tool)
        if info.ttype != "brush":
            return 0.0
        return brush_overshoot(info.preset, self.hand.pressure if F is None else F, end)

    def _budget(self, info):
        """Dip budget (mm of standard line) of one tool: pg.dip_budget per tool type; a brush
        figure is for a sable-2 and scales with capacity / diameter."""
        b = self.dip_budget.get(info.ttype, 200.0)
        if info.ttype == "brush":
            cap = float(info.preset.get("capacity", 80.0))
            dia = float(info.preset.get("diameter", 3.2))
            b *= (cap / 40.0) / max(dia / 2.4, 1e-3)
        return b

    def _rand(self, a=0.0, b=1.0):
        return float(a + (b - a) * self._rng.random())

    def _reserved_for(self, canvas):
        return self._reserved.setdefault(id(canvas), [])

    # -- emission ---------------------------------------------------------------
    def _events(self):
        """Structured performance: ('group', frame, name) ('end',) ('raw', text)
        ('dip', tool, ink, settings) ('refill', tool, ink) ('wait', s) ('use', ink)
        ('stroke', tool, keys(local), gap, frame).

        ('use', ink) keeps the NIB compiler's current ink (set by the last dip, refill or
        use) equal to the ink the next stroke's tool holds, so a dip in another ink no
        longer makes every later stroke warn "stroke says ink=... but ... holds ...".
        It creates no event: the render is unchanged."""
        cur_frame = None
        last_xy = None
        cur_ink, held = None, {}
        clock = 0.0                      # estimated performance clock (as doc() counts it)
        for info in self.tools.values():
            info.loaded, info.left, info.load_t = False, 0.0, 0.0
        for op in self.ops:
            if isinstance(op, tuple) and op[0] == "_reset_budget":
                info = self.tools[op[1]]
                info.left = self._budget(info)
                info.loaded, info.load_t = True, clock
                continue
            cv = op.canvas
            frame = (round(cv.ox, 4), round(cv.oy, 4))
            if frame != cur_frame:
                if cur_frame is not None and cur_frame != (0, 0):
                    yield ("end",)
                if frame != (0, 0):
                    yield ("group", frame, cv.name)
                cur_frame = frame
            if isinstance(op, _RawOp):
                ev = op.ev if op.ev else ("raw", op.text)
                if ev[0] in ("dip", "refill"):
                    held[ev[1]], cur_ink = ev[2], ev[2]
                    clock += 0.6 + _dwell_of(ev)
                elif ev[0] == "raw":
                    cur_ink = _track_raw_ink(ev[1], cur_ink, held)
                elif ev[0] == "wait":
                    clock += float(ev[1])
                yield ev
                continue
            info = self.tools[op.tool]
            if isinstance(op.clip, _ClipSpec):
                pieces = op.clip.clip(op.S, info)
                trim = info.ttype == "brush"
            else:
                region = op.clip() if callable(op.clip) else op.clip
                pieces = geom.clip_samples(op.S, region)
                trim = False
            for piece, c0, c1 in pieces:
                piece = piece.copy()
                if trim and (c0 or c1):
                    # the brush deposits past a stopped end (tip trailing at the start,
                    # belly front at the end): stop it short so the ink ends at the clip
                    a = brush_overshoot(info.preset, 0.7 * piece[0, F], "start") if c0 else 0.0
                    b = brush_overshoot(info.preset, 0.55 * piece[-1, F], "end") if c1 else 0.0
                    piece = _trim_ends(piece, a, b)
                    if piece is None:
                        continue
                if float(piece[-1, T] - piece[0, T]) < 2e-3:      # a sliver left by the clip
                    continue
                if c0 or c1:
                    _blunt_cut(piece, c0, c1)
                L = geom.length(piece[:, 1:3])
                fm = float(np.mean(piece[:, F])) / 0.5
                use = L * (max(1.0, fm) if info.ttype == "brush" else max(0.4, fm))
                for ev in self._load_if_needed(info, use, clock):
                    held[ev[1]], cur_ink = ev[2], ev[2]
                    clock += 0.6 + _dwell_of(ev)
                    info.load_t = clock
                    yield ev
                ink = held.get(op.tool)
                if ink is not None and ink != cur_ink:
                    yield ("use", ink)
                    cur_ink = ink
                pxy = piece[0, 1:3] + frame
                gap = 0.06 + op.extra_gap
                if last_xy is not None:
                    gap += min(0.9, float(np.hypot(*(pxy - last_xy))) / op.hand.travel_speed)
                last_xy = piece[-1, 1:3] + frame
                K = op.hand.keys(piece)
                clock += gap + float(K[-1, T])
                yield ("stroke", op.tool, K, gap, frame)
        if cur_frame is not None and cur_frame != (0, 0):
            yield ("end",)

    def _head(self):
        return ["nib 0",
                f"page size=({_f(self.w)}mm, {_f(self.h)}mm) dpi={_f(self.dpi)} seed={self.authored_seed}"
                + (f' title="{self.title}"' if self.title else "")
                + (f" settle={_f(self.settle)}s" if self.settle else ""),
                f"paper sheet = {self.paper}" + (
                    " { " + " ".join(f"{k}={v}" for k, v in self.paper_params.items()) + " }"
                    if self.paper_params else ""),
                *self.defs,
                f"hand tilt={_f(self.hand.tilt)}deg az={_f(self.hand.az)}deg"]

    def _lines(self):
        """The page as NIB, one line (statement) at a time."""
        yield from self._head()
        for e in self._events():
            k = e[0]
            if k == "group":
                yield f'group transform="translate({_f(e[1][0])}, {_f(e[1][1])})" {{  # {e[2]}'
            elif k == "end":
                yield "}"
            elif k == "raw":
                yield e[1]
            elif k == "dip":
                yield f"dip {e[1]} {e[2]} {DIP_SETTINGS.get(e[3], e[3])}"
            elif k == "wipe":
                yield f"wipe {e[1]} amount={_f(e[2])}"
            elif k == "refill":
                yield f"refill {e[1]} {e[2]}"
            elif k == "wait":
                yield f"wait {_f(e[1])}s"
            elif k == "use":
                yield f"use ink={e[1]}"
            elif k == "stroke":
                yield _stroke_text(e[1], e[2], e[3])

    def text(self) -> str:
        """The page as NIB text."""
        return "\n".join(self._lines()) + "\n"

    def doc(self) -> dict:
        """The page as canonical NIB-JSON, built directly (no NIB parse): the fast path,
        and independent of the language front end. Group frames are applied here."""
        from .. import schema
        P, pr = schema.paper_schema()
        papers = {"sheet": {"base": self.paper,
                            "params": schema.resolve(P, pr, self.paper, dict(self.paper_params), "paper")}}
        IP, ipr = schema.ink_schema()
        inks = {n: {"base": b, "params": schema.resolve(IP, ipr, b, {}, "ink")} for n, b in self.inks.items()}
        types = schema.tool_types()
        tools = {}
        for n, info in self.tools.items():
            TT = types[info.ttype]
            base = info.base if info.base in TT.presets else TT.default_preset
            ov = {k: v for k, v in info.overrides.items()}
            tools[n] = {"type": info.ttype, "base": info.base,
                        "params": schema.resolve(TT.params, TT.presets, base, ov, n)}
        Tm = 0.0
        travel = 0.6
        events = []
        interp = {"xy": "catmull", "F": "monotone", "z": "monotone", "tilt": "smooth",
                  "azimuth": "smooth", "rotation": "smooth"}
        held = {}                                  # the ink each tool was last loaded with
        for e in self._events():
            k = e[0]
            if k in ("dip", "refill"):
                held[e[1]] = e[2]
            if k == "wipe":
                events.append({"op": "wipe", "t": round(Tm, 6), "tool": e[1], "amount": float(e[2])})
                continue
            if k == "dip" or k == "refill":
                ds = DIP_SETTINGS.get(e[3], e[3]) if k == "dip" else ""
                dwell = 1.0 if k == "refill" else float(ds.split("dwell=")[1].split("s")[0])
                depth = 0.0 if k == "refill" else float(ds.split("depth=")[1].split("mm")[0])
                wipe = 0.0 if k == "refill" else float(ds.split("wipe=")[1].split()[0])
                t = Tm + travel
                ev = {"op": k, "t": round(t, 6), "tool": e[1], "ink": e[2], "depth": depth,
                      "dwell": dwell, "wipe": wipe}
                if k == "refill":
                    ev["amount"] = -1
                events.append(ev)
                Tm = t + dwell
            elif k == "wait":
                events.append({"op": "wait", "t": round(Tm, 6), "dt": float(e[1])})
                Tm += float(e[1])
            elif k == "stroke":
                _, tool, K, gap, frame = e
                t0 = Tm + gap
                keys = [{"t": float(r[T]), "x": float(r[X] + frame[0]), "y": float(r[Y] + frame[1]),
                         "z": 0.0, "F": float(max(r[F], 0.0)), "tilt": float(r[TILT]),
                         "azimuth": float(r[AZ]), "rotation": 0.0} for r in K]
                events.append({"op": "stroke", "t": round(t0, 6), "tool": tool,
                               "ink": held.get(tool, self.tools[tool].ink), "interp": dict(interp),
                               "keys": keys})
                Tm = t0 + float(K[-1, T])
            elif k == "raw":
                raise ValueError("Page.doc(): raw NIB statements need the NIB front end; use text()")
        return {"nib": 0, "page": {"width": self.w, "height": self.h, "dpi": float(self.dpi),
                                   "seed": self.authored_seed, "title": self.title},
                "sheet": "sheet", "papers": papers, "inks": inks, "tools": tools,
                "events": events, "duration": Tm, "warnings": [],
                **({"settle": float(self.settle)} if self.settle else {})}

    def _load_if_needed(self, info: _ToolInfo, use: float, clock: float | None = None):
        if info.ttype in DIP_TYPES:
            # a brush re-dips before a stroke it cannot finish (a pen may run on half a load);
            # any dip tool re-dips once its ink has sat long enough to dry
            need = use if info.ttype == "brush" else use * 0.5
            stale = clock is not None and info.loaded and \
                clock - info.load_t > 0.85 * DRY_AFTER.get(info.ttype, 1e9)
            if not info.loaded or info.left < need or stale:
                yield ("dip", info.name, info.ink, info.ttype)
                info.left = self._budget(info)
                info.loaded = True
            info.left -= use
        elif not info.loaded:
            yield ("refill", info.name, info.ink)
            info.loaded = True

    def save(self, path):
        """Write the NIB in place, streaming it line by line (the page text is never held
        whole in memory). Like before, an existing file at `path` is overwritten in place."""
        from pathlib import Path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as fh:
            buf = []
            for ln in self._lines():
                buf.append(ln)
                if len(buf) >= 256:
                    fh.write("\n".join(buf) + "\n")
                    buf = []
            if buf:
                fh.write("\n".join(buf) + "\n")
        return path

    def compile(self, *, providence=None):
        """Canonical NIB-JSON dict (raises NibError with line numbers on problems)."""
        from .. import nib
        return nib.loads(self.text(), file=f"<draw:{self.title or 'page'}>",
                         providence=self.providence if providence is None else providence)

    def render(self, png, dpi=None, supersample=1, nib_path=None, verbose=False, gray=False,
               via="auto", region=None, quality=None, settle=None, lock=True, crop=None, *, providence=None):
        """Save NIB next to the PNG, simulate and write the PNG. Returns render info.

        quality='draft' (150 dpi unless dpi= is given, deposits dry at once: seconds)
        or 'final' (page dpi, full wet physics; the default, or $INKWELL_QUALITY).
        The simulation queues on the shared render lock (/tmp/inkwell_render.lock;
        INKWELL_NO_LOCK=1 or lock=False skips it).
        via='nib' compiles the NIB text (the language front end), 'json' builds the
        canonical JSON directly (fast), 'auto' tries NIB and falls back to JSON."""
        import time as _t
        from pathlib import Path
        from PIL import Image
        from ..render import render_doc
        from ..providence import resolve
        impression = resolve(self._render_mode if providence is None else providence)
        nib_path = nib_path or str(Path(png).with_suffix(".nib"))
        self.save(nib_path)
        doc = None
        if via in ("nib", "auto"):
            try:
                doc = self.compile(providence=impression)
            except Exception as e:                     # front end unavailable or failing
                if via == "nib":
                    raise
                print(f"note: NIB front end failed ({type(e).__name__}: {str(e)[:120]}); "
                      "rendering from direct NIB-JSON")
        if doc is None:
            doc = self.doc()
        return render_doc(doc, png, dpi=dpi, supersample=supersample, settle=settle,
                          verbose=verbose, gray=gray, quality=quality, lock=lock,
                          label=self.title or str(png), crop=crop, providence=impression)

    @property
    def nstrokes(self):
        return sum(1 for o in self.ops if isinstance(o, _StrokeOp))


def _dwell_of(ev):
    """Seconds a dip/refill event takes (its dwell), as doc() and the compiler count it."""
    if ev[0] == "refill":
        return 1.0
    ds = DIP_SETTINGS.get(ev[3], ev[3]) if len(ev) > 3 else ""
    try:
        return float(str(ds).split("dwell=")[1].split("s")[0])
    except (IndexError, ValueError):
        return 0.4


def _trim_ends(piece, a, b, min_len=0.3):
    """Cut arc length a (mm) off the start and b off the end of dense samples
    (all columns interpolated). None if less than min_len would be left."""
    if a <= 0 and b <= 0:
        return piece
    s = geom.cumlen(piece[:, 1:3])
    L = float(s[-1])
    if L - a - b < min_len:
        return None
    lo, hi = max(a, 0.0), L - max(b, 0.0)
    keep = (s > lo) & (s < hi)
    cols = [np.interp([lo, hi], s, piece[:, c]) for c in range(piece.shape[1])]
    first = np.array([c[0] for c in cols])
    last = np.array([c[1] for c in cols])
    return np.vstack([first, piece[keep], last])


def _track_raw_ink(text, cur, held):
    """Follow dip / refill / use statements in literal NIB, as the compiler will, for the
    current-ink bookkeeping (None = unknown: the next stroke re-declares its ink)."""
    for ln in str(text).splitlines():
        tok = ln.split("#", 1)[0].split()
        if not tok:
            continue
        if tok[0] == "use":
            for t in tok[1:]:
                if t.startswith("ink="):
                    cur = t[4:] or None
        elif tok[0] in ("dip", "refill"):
            if len(tok) >= 3 and "=" not in tok[1] and "=" not in tok[2]:
                held[tok[1]], cur = tok[2], tok[2]
            else:
                cur = None
    return cur


def _blunt_cut(piece, c0, c1, lift_mm=0.35):
    """At a clip edge the inker stops at the mask line: force eases off over the last
    fraction of a mm, the line stays nearly full width (a 'cut' end, not a taper)."""
    s = geom.cumlen(piece[:, 1:3])
    L = s[-1]
    if L <= 0:
        return
    if c1:
        w = np.clip((L - s) / lift_mm, 0, 1)
        piece[:, F] *= 0.55 + 0.45 * w
    if c0:
        w = np.clip(s / lift_mm, 0, 1)
        piece[:, F] *= 0.7 + 0.3 * w
    piece[:, T] -= piece[0, T]


def _stroke_text(tool, K, gap):
    parts = [f"stroke tool={tool} gap={_f(gap)}s {{"]
    lt = la = None
    for k in K:
        s = f"@{_f(k[T], 4)} x={_f(k[X])} y={_f(k[Y])} F={_f(max(k[F], 0.0))}"
        if lt is None or abs(k[TILT] - lt) > 0.4:
            s += f" tilt={_f(k[TILT], 1)}"
            lt = k[TILT]
        if la is None or abs(k[AZ] - la) > 0.4:
            s += f" az={_f(k[AZ], 1)}"
            la = k[AZ]
        parts.append(s)
    parts.append("}")
    return " ".join(parts)
