"""Comic page layout: page, live area, gutters, panels, borders, bleeds.  OWNER: Team F.

    pg = ComicPage(seed=4, title="E01 p1")             # 170 x 260 mm, bristol-smooth
    a, b, c, d, e, f = pg.grid([2, 2, 2])              # six-panel grid
    top, mid, bot = pg.tiers([1.3, 1, 1], bleed_top=True)
    sp = pg.splash()                                   # one full-bleed panel
    p = pg.panel(10, 10, 60, 40)                       # free placement (page mm)
    p.border()                                         # ruler + technical pen
    p.line((5, 5), (40, 30))                           # panel-local mm, clipped to the panel

Panels are Canvases: every drawing call (line, hatch, spot, balloon, ...) works in
panel-local millimetres with (0, 0) at the panel's top-left, and art is clipped
to the panel and kept out from under balloons and captions.
"""
from __future__ import annotations

import numpy as np

from . import geom
from .geom import Region
from .page import Canvas, Page


class Panel(Canvas):
    def __init__(self, page, x, y, w, h, name="panel", bleed=(False, False, False, False), poly=None):
        self.page = page
        self.ox, self.oy, self.w, self.h = float(x), float(y), float(w), float(h)
        self.name = name
        self.bleed = tuple(bleed)              # (left, top, right, bottom)
        self.poly = geom.pts(poly) if poly is not None else None
        self.shape = Region.poly(self.poly) if poly is not None else Region.rect(0, 0, w, h)

    # frame ---------------------------------------------------------------
    @property
    def center(self):
        return (self.w / 2, self.h / 2)

    def to_page(self, p):
        return geom.pts(p) + [self.ox, self.oy]

    def from_page(self, p):
        return geom.pts(p) - [self.ox, self.oy]

    def clip_region(self):
        res = self.page._reserved_for(self)
        r = self.shape
        for q in res:
            r = r - q
        return r

    def clip_region_d(self, d=0.0):
        """Panel minus reserved areas, for a tool of half width d: the panel shrunk
        by d and every reserved area grown by d (cached per 0.1 mm)."""
        if d <= 0.05:
            return self.clip_region()
        res = self.page._reserved_for(self)
        k = round(d, 1)
        cache = self.__dict__.setdefault("_clip_cache", {})
        key = (len(res), k)
        r = cache.get(key)
        if r is None:
            if self.poly is None:
                L, T, R, B = self.bleed
                x0, y0 = (0.0 if L else k), (0.0 if T else k)
                x1, y1 = self.w - (0.0 if R else k), self.h - (0.0 if B else k)
                r = Region.rect(x0, y0, max(x1 - x0, 0.0), max(y1 - y0, 0.0))
            else:
                r = self.shape.inset(k)
            for q in res:
                r = r - q.inset(-k)
            cache[key] = r
        return r

    def _clip_field(self):
        """Panel minus reserved areas for the per-sample clip field. Bleed sides are pushed
        25 mm out (off the sheet), so brushes run off a bleed edge instead of stopping at it."""
        res = self.page._reserved_for(self)
        if self.poly is None:
            L, T, R, B = self.bleed
            E = 25.0
            x0, y0 = (-E if L else 0.0), (-E if T else 0.0)
            x1, y1 = self.w + (E if R else 0.0), self.h + (E if B else 0.0)
            r = Region.rect(x0, y0, x1 - x0, y1 - y0)
            bb = (x0, y0, x1, y1)
        else:
            r = self.shape
            bb = r.bbox()
        for q in res:
            r = r - q
        return r, bb

    def frame_region(self):
        return self.shape

    def __repr__(self):
        return f"<Panel {self.name} at ({self.ox:.1f},{self.oy:.1f}) {self.w:.1f}x{self.h:.1f} mm>"

    # border ----------------------------------------------------------------
    def border(self, tool="tech", F=0.5, overshoot=0.25, wait=0.0):
        """Rule the panel border (sides that bleed are skipped)."""
        if self.poly is not None:
            P = self.poly
            for i in range(len(P)):
                self.ruler(P[i], P[(i + 1) % len(P)], tool=tool, F=F, overshoot=overshoot, clip=False)
            return self
        w, h = self.w, self.h
        L, T, R, B = self.bleed
        rng = np.random.default_rng(self.page.seed * 41 + self.page._sid)
        edges = []
        if not T:
            edges.append(((0, 0), (w, 0)))
        if not R:
            edges.append(((w, 0), (w, h)))
        if not B:
            edges.append(((w, h), (0, h)))
        if not L:
            edges.append(((0, h), (0, 0)))
        for p0, p1 in edges:
            o = overshoot * rng.uniform(0.2, 1.0)
            self.ruler(p0, p1, tool=tool, F=F, overshoot=o, clip=False)
        if wait:
            self.wait(wait)
        return self


class ComicPage(Page):
    """A comic page: 170 x 260 mm by default with margins (left, top, right, bottom)
    and gutters (horizontal, vertical) in mm."""

    def __init__(self, size=(170, 260), margin=(11, 11, 11, 13), gutter=(4.0, 4.5), dpi=400,
                 paper="bristol-smooth", seed=1, title="", hand="crisp", **kw):
        super().__init__(size=size, dpi=dpi, paper=paper, seed=seed, title=title, hand=hand, **kw)
        self.margin = margin
        self.gutter = gutter
        ml, mt, mr, mb = margin
        self.live = (ml, mt, self.w - ml - mr, self.h - mt - mb)
        self.panels: list[Panel] = []

    def panel(self, x, y, w, h, bleed=(False, False, False, False), name=None, poly=None):
        """Panel at page mm (x, y, w, h); bleed sides extend to the sheet edge."""
        L, T, R, B = bleed
        if L:
            w, x = w + x, 0.0
        if T:
            h, y = h + y, 0.0
        if R:
            w = self.w - x
        if B:
            h = self.h - y
        p = Panel(self, x, y, w, h, name or f"panel {len(self.panels) + 1}", bleed, poly)
        self.panels.append(p)
        return p

    def grid(self, rows, heights=None, bleed_top=False, bleed_bottom=False, bleed_sides=False):
        """rows: list of ints (equal panels per row) or lists of relative widths.
        heights: relative row heights. Returns panels left-to-right, top-to-bottom."""
        x0, y0, W, H = self.live
        gx, gy = self.gutter
        heights = heights or [1.0] * len(rows)
        hs = np.array(heights, float)
        hs = hs / hs.sum() * (H - gy * (len(rows) - 1))
        out = []
        y = y0
        for ri, row in enumerate(rows):
            ws = [1.0] * row if isinstance(row, int) else list(row)
            wa = np.array(ws, float)
            wa = wa / wa.sum() * (W - gx * (len(ws) - 1))
            x = x0
            for ci, w in enumerate(wa):
                bl = (bleed_sides and ci == 0, bleed_top and ri == 0,
                      bleed_sides and ci == len(wa) - 1, bleed_bottom and ri == len(rows) - 1)
                out.append(self.panel(x, y, w, hs[ri], bl))
                x += w + gx
            y += hs[ri] + gy
        return out

    def tiers(self, heights, **kw):
        """Full-width horizontal tiers."""
        return self.grid([1] * len(heights), heights, **kw)

    def six(self, **kw):
        return self.grid([2, 2, 2], **kw)

    def splash(self, bleed=True):
        x0, y0, W, H = self.live
        return self.panel(x0, y0, W, H, (bleed,) * 4, name="splash")

    def borders(self, tool="tech", F=0.5, **kw):
        for p in self.panels:
            p.border(tool=tool, F=F, **kw)
        return self
