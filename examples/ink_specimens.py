"""Team C specimen sheets: macro views of the wet physics.  OWNER: Team C.

Drives iw_fluid_apply directly with hand-built footprints (ctypes), so the
specimens show the ink and paper physics independently of any tool model.

    python3 examples/ink_specimens.py [names...]   -> out/specimens/teamC_*.png
"""
from __future__ import annotations

import ctypes as C
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from inkwell import schema  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

OUT = ROOT / "out" / "specimens"


class FP(C.Structure):
    _fields_ = [("x0", C.c_int), ("y0", C.c_int), ("w", C.c_int), ("h", C.c_int), ("cap", C.c_int),
                ("flow", C.POINTER(C.c_float)), ("pressure", C.POINTER(C.c_float)),
                ("pickup", C.POINTER(C.c_float)), ("drag", C.POINTER(C.c_float)),
                ("sx", C.c_double), ("sy", C.c_double), ("ink_id", C.c_int),
                ("pig_scale", C.c_double), ("dye_scale", C.c_double), ("solvent_only", C.c_double)]


def _setup(L):
    if getattr(L, "_teamc", False):
        return
    L.iw_fluid_apply.restype = C.c_double
    L.iw_fluid_apply.argtypes = [C.c_void_p, C.POINTER(FP), C.c_double]
    L.iw_fluid_stats.restype = None
    L.iw_fluid_stats.argtypes = [C.c_void_p, C.POINTER(C.c_double)]
    L._teamc = True


class Bench:
    """A sheet plus a 'virtual nib' that lays down exact amounts of ink."""

    def __init__(self, paper="bristol-vellum", w=30.0, h=20.0, dpi=600, seed=5, **paper_over):
        self.s = Sim(w, h, dpi=dpi, seed=seed)
        _setup(self.s.L)
        self.s.set_paper(schema.resolve(*schema.paper_schema(), paper, paper_over, "paper"))
        self.p = self.s.px_mm
        self.t = 0.0
        self.inks = {}

    def ink(self, preset, name=None, **over):
        name = name or preset + str(len(self.inks))
        self.inks[name] = self.s.define_ink(name, schema.resolve(*schema.ink_schema(), preset, over, "ink"))
        return self.inks[name]

    def stats(self):
        out = (C.c_double * 8)()
        self.s.L.iw_fluid_stats(self.s.h, out)
        return list(out)

    def advance(self, t):
        self.t = max(self.t, t)
        self.s.advance(self.t)

    def wait(self, dt):
        self.advance(self.t + dt)

    def stamp(self, ink, cx, cy, r, flow_um=0.0, pressure=0.0, pickup=0.0, drag=0.0, sx=0.0, sy=0.0,
              dt=0.001, solvent=0.0):
        """One disc footprint at (cx,cy) mm, radius r mm. flow_um = film added at the centre."""
        p = self.p
        rp = r / p
        x0, y0 = int(math.floor(cx / p - rp - 2)), int(math.floor(cy / p - rp - 2))
        n = int(math.ceil(2 * rp + 5))
        yy, xx = np.mgrid[0:n, 0:n]
        d = np.hypot(x0 + xx + 0.5 - cx / p, y0 + yy + 0.5 - cy / p)
        cov = np.clip(rp + 0.5 - d, 0, 1).astype(np.float32)
        prof = np.clip(1 - (d / max(rp, 0.5)) ** 2, 0, 1) ** 0.35      # meniscus-shaped deposit
        flow = (cov * prof * flow_um).astype(np.float32)
        pres = (cov * pressure).astype(np.float32)
        pick = (cov * pickup).astype(np.float32)
        drg = (cov * drag).astype(np.float32)
        fp = FP(x0, y0, n, n, n * n, flow.ctypes.data_as(C.POINTER(C.c_float)),
                pres.ctypes.data_as(C.POINTER(C.c_float)), pick.ctypes.data_as(C.POINTER(C.c_float)),
                drg.ctypes.data_as(C.POINTER(C.c_float)), sx, sy, ink, 1.0, 1.0, solvent)
        return self.s.L.iw_fluid_apply(self.s.h, C.byref(fp), dt)

    def line(self, ink, pts, width, film_um, speed=60.0, pressure=1.0, drag=0.0, pickup=0.0,
             wobble=0.0, seed=0, taper=True):
        """Draw a polyline [(x,y)...] mm at `speed` mm/s laying `film_um` of wet ink."""
        pts = np.asarray(pts, float)
        seg = np.hypot(*np.diff(pts, axis=0).T)
        L = seg.sum()
        step = 0.3 * self.p
        n = max(2, int(L / step))
        u = np.linspace(0, L, n)
        cum = np.concatenate([[0], np.cumsum(seg)])
        xs, ys = np.interp(u, cum, pts[:, 0]), np.interp(u, cum, pts[:, 1])
        rng = self.s.providence.rng(seed, "specimen")
        wob = np.cumsum(rng.normal(0, 1, n)) * 0 if wobble == 0 else \
            np.convolve(rng.normal(0, wobble, n), np.ones(25) / 25, mode="same")
        dt = step / speed
        r = width / 2
        for i in range(n):
            f = 1.0
            if taper:
                f = min(1.0, (u[i] + 0.2) / 0.8, (L - u[i] + 0.2) / 0.8)
            ri = max(0.03, r * (0.55 + 0.45 * f))
            per = film_um * (2 * ri * step) / (math.pi * ri * ri) * 1.6
            dx = xs[min(i + 1, n - 1)] - xs[i]
            dy = ys[min(i + 1, n - 1)] - ys[i]
            self.advance(self.t + dt)
            self.stamp(ink, xs[i], ys[i] + wob[i], ri, per, pressure, pickup, drag, dx, dy, dt)

    def blob(self, ink, cx, cy, r, film_um, dwell=0.3):
        """A drop: the volume of a film_um puddle of radius r lands in a small core
        and spreads by itself over the sheet (the blot's edge is the physics')."""
        k = 12
        core = 0.45 * r
        per = film_um * (r / core) ** 2 / k
        for i in range(k):
            self.advance(self.t + dwell / k)
            self.stamp(ink, cx, cy, core, per, 0.2, dt=dwell / k)

    def render(self, ss=1):
        return self.s.render(supersample=ss)


def label(img, text, xy=(6, 4), size=1):
    im = Image.fromarray(img) if isinstance(img, np.ndarray) else img
    d = ImageDraw.Draw(im)
    d.text(xy, text, fill=(70, 62, 55))
    return np.asarray(im)


def grid(panels, cols, pad=6, bg=(228, 224, 216)):
    h = max(p.shape[0] for p in panels)
    w = max(p.shape[1] for p in panels)
    rows = (len(panels) + cols - 1) // cols
    out = np.zeros((rows * h + (rows + 1) * pad, cols * w + (cols + 1) * pad, 3), np.uint8)
    out[:] = bg
    for k, p in enumerate(panels):
        r, c = divmod(k, cols)
        y, x = pad + r * (h + pad), pad + c * (w + pad)
        out[y:y + p.shape[0], x:x + p.shape[1]] = p
    return out


def save(name, img):
    OUT.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(img)
    if max(im.size) > 1200:
        k = 1200 / max(im.size)
        im = im.resize((int(im.size[0] * k), int(im.size[1] * k)), Image.LANCZOS)
    path = OUT / f"teamC_{name}.png"
    im.save(path)
    print("wrote", path, im.size)


# ------------------------------------------------------------------ sheets
def flat_puddle(b, ink, cx, cy, r, film):
    """A levelled puddle (as left by a loaded brush) of `film` um inside radius r mm."""
    p = b.p
    rp = r / p
    x0, y0 = int(cx / p - rp - 3), int(cy / p - rp - 3)
    n = int(2 * rp + 7)
    yy, xx = np.mgrid[0:n, 0:n]
    d = np.hypot(x0 + xx + 0.5 - cx / p, y0 + yy + 0.5 - cy / p)
    cov = np.clip(rp + 0.5 - d, 0, 1).astype(np.float32)
    flow = (cov * film).astype(np.float32)
    z = np.zeros_like(flow)
    fp = FP(x0, y0, n, n, n * n, flow.ctypes.data_as(C.POINTER(C.c_float)), z.ctypes.data_as(C.POINTER(C.c_float)),
            z.ctypes.data_as(C.POINTER(C.c_float)), z.ctypes.data_as(C.POINTER(C.c_float)), 0, 0, ink, 1.0, 1.0, 0.0)
    b.advance(b.t + 0.001)
    b.s.L.iw_fluid_apply(b.s.h, C.byref(fp), 0.001)


def sheet_blots():
    """Ink blots: every preset on bristol vellum, then the same sumi blot on bristol and on xuan."""
    presets = ["india", "sumi", "iron-gall", "fineliner-pigment", "gel", "ballpoint-paste", "alcohol-marker"]
    panels = []
    for k, pr in enumerate(presets):
        b = Bench("bristol-vellum", 9, 9, dpi=600, seed=11 + k)
        ink = b.ink(pr, **({"age_tau": 30.0} if pr == "iron-gall" else {}))
        b.blob(ink, 4.5, 4.5, 2.0, 40, dwell=0.5)
        b.wait(60.0)
        panels.append(label(b.render(), f"{pr} on bristol, dried"))
    b = Bench("bristol-vellum", 9, 9, dpi=600, seed=40)
    ink = b.ink("india")
    b.blob(ink, 4.5, 4.5, 2.0, 40, dwell=0.5)
    b.wait(0.8)
    panels.append(label(b.render(), "india on bristol, wet 0.8 s"))
    for paper, seed in (("bristol-vellum", 50), ("xuan", 50), ("copy-80", 51), ("newsprint", 52)):
        b = Bench(paper, 9, 9, dpi=600, seed=seed)
        pr = "sumi" if paper in ("bristol-vellum", "xuan") else "iron-gall"
        ink = b.ink(pr)
        b.blob(ink, 4.5, 4.5, 1.6, 40, dwell=0.5)
        b.wait(25.0 if paper == "xuan" else 60.0)
        panels.append(label(b.render(), f"{pr} on {paper}"))
    save("blots", grid(panels, 4))


def sheet_xuan_vs_bristol():
    """The same sumi brush stroke, dot and pooled end on bristol vellum and on xuan."""
    panels = []
    for paper in ("bristol-vellum", "xuan"):
        b = Bench(paper, 18, 9, dpi=600, seed=31)
        ink = b.ink("sumi")
        b.line(ink, [(1.5, 3.0), (8, 2.2), (16.5, 3.4)], 1.4, 26, speed=35, seed=1)
        b.blob(ink, 4.0, 6.4, 1.1, 34, dwell=0.4)
        b.line(ink, [(9, 6.8), (16, 6.2)], 0.7, 16, speed=60, seed=2)
        b.wait(20.0)
        panels.append(label(b.render(), f"sumi on {paper}"))
    save("xuan_vs_bristol", grid(panels, 1))


def sheet_feathering():
    """The same strokes on bristol, copy paper, newsprint and xuan."""
    papers = ["bristol-smooth", "copy-80", "newsprint", "xuan"]
    inks = ["india", "iron-gall", "sumi", "alcohol-marker"]
    panels = []
    for pa in papers:
        b = Bench(pa, 16, 11, dpi=600, seed=3)
        y = 1.8
        for pr in inks:
            ink = b.ink(pr)
            b.line(ink, [(1.2, y), (8, y + 0.4), (14.8, y - 0.1)], 0.5, 14, speed=40, seed=int(y * 10))
            y += 2.5
        b.wait(10)
        panels.append(label(b.render(), f"{pa}: india / iron-gall / sumi / alcohol"))
    save("feathering", grid(panels, 2))


def sheet_edge():
    """Levelled puddles drying with a pinned, ragged contact line: rim, depletion zone, centre."""
    panels = []
    for pa, pr, over in [("bristol-vellum", "india", dict(od_per_um=0.08)), ("bristol-vellum", "sumi", dict(od_per_um=0.06)),
                         ("copy-80", "iron-gall", {}), ("xuan", "sumi", dict(od_per_um=0.06))]:
        b = Bench(pa, 8, 8, dpi=600, seed=21)
        ink = b.ink(pr, **over)
        flat_puddle(b, ink, 4, 4, 2.4, 26)
        b.wait(60 if pa != "xuan" else 20)
        img = b.render()
        od = b.s.field("dep_pig") + b.s.field("film_pig") + b.s.field("film_dye") + b.s.field("stain") * 0.72
        row = od[int(4 / b.p)]
        prof = Image.fromarray(img)
        d = ImageDraw.Draw(prof)
        m = max(row.max(), 1e-3)
        pts = [(int(x), int(img.shape[0] - 6 - 50 * row[x] / m)) for x in range(0, len(row), 1)]
        d.line(pts, fill=(200, 40, 30), width=1)
        panels.append(label(np.asarray(prof), f"{pr} on {pa}: deposit OD along the middle (red)"))
    save("edge_darkening", grid(panels, 2))


def sheet_tideline():
    """Slow, pooled strokes dry with a tide line; a fast stroke beside them does not."""
    panels = []
    for pa, pr, dil in [("bristol-vellum", "india", 0.05), ("bristol-vellum", "sumi", 0.05),
                        ("bristol-smooth", "iron-gall", 0.07), ("bristol-vellum", "india", None)]:
        b = Bench(pa, 16, 8, dpi=600, seed=17)
        ink = b.ink(pr, **({"od_per_um": dil} if dil else {}))
        b.line(ink, [(1.5, 2.6), (8, 2.0), (14.5, 2.8)], 1.6, 40, speed=5, seed=3)     # slow, pooled
        b.line(ink, [(1.5, 5.6), (14.5, 5.9)], 0.6, 10, speed=90, seed=4)              # quick, thin
        b.wait(90)
        what = f"{pr} diluted to {dil:g} OD/um" if dil else f"{pr} full strength"
        panels.append(label(b.render(), f"{what} on {pa}: slow pooled stroke (top), quick stroke"))
    save("tideline", grid(panels, 2))


def sheet_smears():
    """Crossing a line at different ages with a dry finger/nib (drag), and wet-on-wet."""
    panels = []
    for pr in ["india", "gel", "ballpoint-paste", "sumi"]:
        b = Bench("bristol-vellum", 30, 14, dpi=500, seed=8)
        ink = b.ink(pr)
        ages = [0.5, 5.0, 60.0]
        lines = []
        for k, age in enumerate(ages):
            x = 4 + 9 * k
            b.line(ink, [(x, 2), (x + 0.4, 12)], 0.7, 14, speed=80, seed=k)
            lines.append((x, b.t))
        for k, age in enumerate(ages):
            x, t0 = lines[k]
            b.advance(t0 + age)
            # a dry smudging stroke across the line, left to right
            b.line(ink, [(x - 2.5, 7), (x + 4.0, 7.6)], 1.2, 0.0, speed=40, pressure=0.3, drag=0.9,
                   taper=False)
        b.wait(60)
        panels.append(label(b.render(), f"{pr}: smudged at 0.5 s / 5 s / 60 s"))
    b = Bench("watercolor-hot", 30, 14, dpi=500, seed=9)
    ink = b.ink("sumi")
    b.line(ink, [(3, 4), (27, 4.5)], 2.0, 22, speed=30)
    b.line(ink, [(15, 1), (15.5, 13)], 1.2, 22, speed=30)            # wet-on-wet cross
    b.wait(4)
    b.line(ink, [(3, 10), (27, 10.5)], 2.0, 22, speed=30)
    b.wait(30)
    b.line(ink, [(22, 7), (22.5, 13)], 1.2, 22, speed=30)            # wet over dry
    b.wait(60)
    panels.append(label(b.render(), "sumi: wet-on-wet cross (top), wet over dry (bottom right)"))
    b = Bench("marker-layout", 30, 14, dpi=500, seed=10)
    ink = b.ink("alcohol-marker")
    for k in range(3):
        b.line(ink, [(3, 3 + 3.5 * k), (27, 3 + 3.5 * k)], 3.0, 10, speed=70, taper=False)
    b.wait(1.0)
    b.line(ink, [(6, 1), (6, 13)], 3.0, 10, speed=70, taper=False)
    b.wait(20)
    b.line(ink, [(20, 1), (20, 13)], 3.0, 10, speed=70, taper=False)
    b.wait(30)
    panels.append(label(b.render(), "alcohol marker overlaps: wet (left) vs dry (right)"))
    save("smears", grid(panels, 2))


def sheet_drying():
    """Time-lapse of the same stroke: wet sheen, absorption, dry-down."""
    times = [0.3, 2.0, 8.0, 30.0, 120.0]
    rows = []
    for pa, pr in [("bristol-vellum", "india"), ("copy-80", "iron-gall"), ("bristol-vellum", "gel"),
                   ("newsprint", "fineliner-pigment")]:
        b = Bench(pa, 12, 7, dpi=600, seed=4)
        ink = b.ink(pr, **({"age_tau": 40.0, "age_darken": 0.9} if pr == "iron-gall" else {}))
        b.line(ink, [(1.5, 3.5), (6, 2.6), (10.5, 3.8)], 1.1, 20, speed=40)
        b.blob(ink, 6, 5.4, 0.9, 30, dwell=0.3)
        t0 = b.t
        row = []
        for tt in times:
            b.advance(t0 + tt)
            row.append(label(b.render(), f"{pr}/{pa} t={tt:g}s"))
        rows.extend(row)
    save("drying", grid(rows, len(times)))


def sheet_blot():
    """Blotting at different moments: lighter, flatter, mottled."""
    panels = []
    for when in [None, 0.3, 3.0, 20.0]:
        b = Bench("bristol-vellum", 14, 10, dpi=600, seed=12)
        ink = b.ink("iron-gall")
        b.line(ink, [(1.5, 3), (12.5, 3.3)], 1.2, 20, speed=40)
        b.blob(ink, 7, 7, 2.0, 30, dwell=0.4)
        t0 = b.t
        if when is not None:
            b.advance(t0 + when)
            b.s.blot(0, 0, 14, 10, 0.03, 1.0, 1.0)
        b.wait(60)
        panels.append(label(b.render(), "not blotted" if when is None else f"blotted at {when:g} s"))
    save("blotting", grid(panels, 2))


SHEETS = {"blots": sheet_blots, "xuan": sheet_xuan_vs_bristol, "feathering": sheet_feathering,
          "edge": sheet_edge, "tideline": sheet_tideline, "smears": sheet_smears, "drying": sheet_drying,
          "blot": sheet_blot}

if __name__ == "__main__":
    import time
    names = sys.argv[1:] or list(SHEETS)
    for n in names:
        t0 = time.time()
        SHEETS[n]()
        print(f"  {n}: {time.time() - t0:.1f}s")
