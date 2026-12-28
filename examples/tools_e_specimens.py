"""Team E specimen sheets: brush, felt, rollerball, ballpoint.

    python3 examples/tools_e_specimens.py [name ...]      -> out/specimens/teamE_*.png

Drives the simulator directly (canonical stroke dicts -> interp.sample_stroke),
so it does not depend on the NIB front end. Each sheet is <= 50 mm at 600 dpi.
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from inkwell import schema  # noqa: E402
from inkwell.nib.interp import sample_stroke  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

OUT = ROOT / "out" / "specimens"


class Sheet:
    def __init__(self, w, h, paper, dpi=600, seed=7, **pover):
        self.s = Sim(w, h, dpi=dpi, seed=seed)
        self.s.set_paper(schema.resolve(*schema.paper_schema(), paper, pover, "paper"))
        self.T = 0.2
        self.inks = {}

    def ink(self, preset, **ov):
        return self.s.define_ink(preset, schema.resolve(*schema.ink_schema(), preset, ov, "ink"))

    def tool(self, preset, **ov):
        ttype, _ = schema.tool_presets()[preset]
        T = schema.tool_types()[ttype]
        return self.s.tool(ttype, schema.resolve(T.params, T.presets, preset, ov, ttype))

    def load(self, tool, ink, depth=3.0, dwell=0.5, wipe=0.3):
        self.T += 0.6
        self.s.advance(self.T)
        self.s.load(tool, ink, depth, dwell, wipe)
        self.T += dwell

    def wait(self, dt):
        self.T += dt
        self.s.advance(self.T)

    def keys(self, tool, keys, gap=0.15, tilt=40, az=30, rot=0, interp=None):
        """keys: (t, x, y, F[, tilt, az, rot]) tuples, t relative to the stroke start."""
        ks = []
        for k in keys:
            t, x, y, F = k[:4]
            ks.append({"t": float(t), "x": float(x), "y": float(y), "z": 0.0, "F": float(F),
                       "tilt": float(k[4] if len(k) > 4 else tilt),
                       "azimuth": float(k[5] if len(k) > 5 else az),
                       "rotation": float(k[6] if len(k) > 6 else rot)})
        ev = {"t": self.T + gap, "keys": ks,
              "interp": interp or {"xy": "catmull", "F": "monotone", "z": "monotone",
                                   "tilt": "smooth", "azimuth": "smooth", "rotation": "smooth"}}
        smp = sample_stroke(ev, self.s.px_mm)
        st = self.s.stroke(tool, smp)
        self.T = ev["t"] + ks[-1]["t"]
        return st

    def poly(self, tool, pts, speed, F, gap=0.15, **kw):
        """A polyline traced at `speed` mm/s (number or function of u), force F(u) or number."""
        pts = np.asarray(pts, float)
        dense = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            n = max(1, int(math.ceil(np.hypot(*(b - a)) / 0.4)))
            dense += [a + (b - a) * (i / n) for i in range(1, n + 1)]
        pts = np.array(dense)
        seg = np.hypot(*np.diff(pts, axis=0).T)
        s = np.concatenate([[0], np.cumsum(seg)])
        u = s / max(s[-1], 1e-9)
        sp = np.array([speed(x) if callable(speed) else speed for x in u])
        dt = np.concatenate([[0], seg / np.maximum(0.5 * (sp[1:] + sp[:-1]), 1e-6)])
        t = np.cumsum(dt)
        f = [F(x) if callable(F) else F for x in u]
        return self.keys(tool, [(t[i], pts[i, 0], pts[i, 1], f[i]) for i in range(len(pts))], gap=gap, **kw)

    def save(self, name, settle=6.0, ss=1):
        self.wait(settle)
        img = self.s.render(supersample=ss)
        OUT.mkdir(parents=True, exist_ok=True)
        p = OUT / f"teamE_{name}.png"
        Image.fromarray(img).save(p, dpi=(self.s.dpi / ss,) * 2)
        self.s.close()
        return p


def bez(p0, p1, p2, p3, n=60):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * t * (1 - t) ** 2 * p1 + 3 * t * t * (1 - t) * p2 + t ** 3 * p3


def bump(a, b, peak=1.0, base=0.0):
    """force profile: ramp in over a, out over b."""
    def f(u):
        if u < a:
            return base + (peak - base) * math.sin(0.5 * math.pi * u / a) ** 2
        if u > 1 - b:
            return base + (peak - base) * math.sin(0.5 * math.pi * (1 - u) / b) ** 2
        return peak
    return f


# ----------------------------------------------------------------- sheets
def brush_pressure():
    sh = Sheet(50, 50, "bristol-vellum", seed=11)
    k = sh.ink("india")
    b = sh.tool("sable-6")
    sh.load(b, k, depth=12, dwell=1.0, wipe=0.2)
    # 1. constant-force strokes, light to heavy
    for i, F in enumerate([0.02, 0.06, 0.15, 0.3, 0.6, 1.0, 1.6]):
        x = 4 + i * 6.3
        sh.poly(b, [(x, 4), (x + 0.4, 15)], 40, bump(0.12, 0.25, F, 0.01), az=40)
    # 2. pressure sweep: hairline -> full belly -> hairline
    xs = np.linspace(4, 46, 80)
    sh.poly(b, np.c_[xs, 21 + 1.2 * np.sin(xs / 7)], 45, lambda u: 0.01 + 1.7 * math.sin(math.pi * u) ** 2.5)
    sh.load(b, k, depth=12, dwell=1.0, wipe=0.2)
    # 3. press-and-lift swells in an S curve
    pts = np.vstack([bez(np.r_[5, 36], np.r_[15, 26], np.r_[22, 44], np.r_[30, 33]),
                     bez(np.r_[30, 33], np.r_[36, 26], np.r_[42, 40], np.r_[46, 30])[1:]])
    sh.poly(b, pts, 55, lambda u: 0.02 + 1.1 * abs(math.sin(2.2 * math.pi * u)) ** 1.5 * (1 - 0.8 * u))
    # 4. flicks with tapered exits: land moving, press, then lift fast
    for i in range(7):
        x = 4 + i * 6.2
        sh.poly(b, bez(np.r_[x, 48], np.r_[x + 0.5, 45], np.r_[x + 2, 42], np.r_[x + 5.5, 39.5], 30),
                lambda u: 90 + 600 * u * u, lambda u: (0.08 + 0.1 * i) * math.sin(math.pi * min(1, u * 2.2)) ** 0.7 * (1 - u) ** 0.8 + 0.003, az=35)
    return sh.save("brush_pressure")


def drybrush():
    sh = Sheet(50, 40, "watercolor-cold", seed=5)
    k = sh.ink("india")
    b = sh.tool("sable-6")
    # a lightly charged, wiped brush dragged repeatedly: wet -> split -> dry brush
    sh.load(b, k, depth=8, dwell=0.4, wipe=0.6)
    for i in range(6):
        y = 4 + i * 4.6
        sh.poly(b, [(4, y), (25, y + 0.6), (46, y - 0.3)], 110, bump(0.06, 0.12, 0.45, 0.05), az=20, tilt=55)
    # flying white: a goat brush swept fast
    g = sh.tool("goat-large")
    sh.load(g, k, depth=13, dwell=0.3, wipe=0.75)
    pts = bez(np.r_[4, 36], np.r_[18, 31], np.r_[30, 39], np.r_[47, 34], 80)
    sh.poly(g, pts, lambda u: 350 + 350 * u, bump(0.08, 0.4, 0.32, 0.02), az=25, tilt=50)
    return sh.save("drybrush")


def split_tracks():
    sh = Sheet(50, 30, "bristol-vellum", seed=8)
    k = sh.ink("india")
    b = sh.tool("wolf-medium", split=0.9)
    sh.load(b, k, depth=8, dwell=0.3, wipe=0.95)
    for i in range(4):
        y = 4.5 + i * 7.0
        sh.poly(b, [(4, y), (25, y + 1.0), (46, y)], 90, bump(0.05, 0.12, 0.55, 0.05), az=15, tilt=50)
    return sh.save("split")


def marker():
    sh = Sheet(50, 50, "marker-layout", seed=3)
    k = sh.ink("alcohol-marker")
    kp = sh.ink("fineliner-pigment")
    m = sh.tool("marker-bullet")
    sh.load(m, k, dwell=1.0)
    # pause blots: stroke, hold still, continue
    for i, hold in enumerate([0.0, 0.4, 1.2, 2.5]):
        y = 4 + i * 4.5
        x1 = 4 + 6
        ks = [(0, 4, y, 0.6), (0.05, x1, y, 0.6), (0.05 + hold + 1e-3, x1, y, 0.6),
              (0.10 + hold, 18, y, 0.6), (0.16 + hold, 24, y, 0.5)]
        sh.keys(m, ks, interp={"xy": "linear", "F": "linear", "z": "linear", "tilt": "linear",
                                "azimuth": "linear", "rotation": "linear"})
    # long fast strokes drain the felt; then a wait recovers it
    for i in range(4):
        sh.poly(m, [(28, 4 + i * 1.9), (47, 4 + i * 1.9)], 420, 0.6, gap=0.02)
    sh.wait(2.0)
    sh.poly(m, [(28, 12.5), (47, 12.5)], 420, 0.6)
    # dried-out marker: streaky
    d = sh.tool("marker-bullet", dryness=0.75)
    sh.load(d, k)
    for i in range(3):
        sh.poly(d, [(28, 15.5 + i * 1.8), (47, 15.5 + i * 1.8)], 150, 0.8, gap=0.02)
    # fineliner hatching
    f = sh.tool("fineliner-03")
    sh.load(f, kp)
    for i in range(16):
        x = 4 + i * 1.1
        sh.poly(f, [(x, 24), (x + 4, 33)], 90, bump(0.05, 0.1, 0.5, 0.2), gap=0.08)
    for i in range(12):
        x = 4 + i * 1.5
        sh.poly(f, [(x + 4, 24), (x, 33)], 110, bump(0.05, 0.1, 0.45, 0.2), gap=0.08)
    # chisel lettering: "INK" with the chisel edge held at 30deg
    c = sh.tool("marker-chisel", chisel_width=3.5, chisel_thickness=1.0)
    sh.load(c, k, dwell=1.0)
    rot = -30 - 120          # edge direction = az + 90 + rot  -> -30deg
    def L(pts, sp=70):
        sh.poly(c, pts, sp, 0.9, az=30, rot=rot, gap=0.25)
    y0, y1 = 37, 47
    L([(25, y0), (25, y1)])                                       # I
    L([(30, y1), (30, y0)]); L([(30, y0), (37, y1)]); L([(37, y1), (37, y0)])   # N
    L([(41, y0), (41, y1)]); L([(46.5, y0), (41.5, 42.5)]); L([(42.5, 41.5), (47, y1)])   # K
    # bullet marker letters "a" swash on the left
    pts = np.vstack([bez(np.r_[14, 39], np.r_[8, 36], np.r_[4, 46], np.r_[11, 46], 50),
                     bez(np.r_[11, 46], np.r_[14, 46], np.r_[15, 40], np.r_[14.5, 38.5], 30)[1:],
                     bez(np.r_[14.5, 38.5], np.r_[14, 42], np.r_[14, 46], np.r_[19, 46.5], 30)[1:]])
    sh.poly(m, pts, 60, 0.6, gap=0.2)
    return sh.save("marker")


def rollerball():
    sh = Sheet(50, 40, "copy-80", seed=4)
    k = sh.ink("gel")
    r = sh.tool("roller-05")
    sh.load(r, k)
    # zigzags at increasing speed: skipping grows
    for row, v in enumerate([40, 150, 350, 700, 1100]):
        y = 4 + row * 6.5
        xs = np.linspace(4, 46, 15)
        pts = np.c_[xs, y + 2.5 * (np.arange(15) % 2)]
        sh.poly(r, pts, v, 0.9, gap=0.25)
    # light pressure: hesitant line
    sh.poly(r, [(4, 37.5), (46, 37.5)], 120, 0.05, gap=0.3)
    return sh.save("rollerball")


def ballpoint():
    sh = Sheet(50, 50, "copy-80", seed=9)
    k = sh.ink("ballpoint-paste")
    p = sh.tool("bic-medium")
    sh.load(p, k)
    rng = sh.s.providence.rng(3, "ballpoint")
    # start blobs: short ticks after pauses
    for i in range(12):
        sh.wait(1.5)
        x = 4 + i * 3.6
        sh.poly(p, [(x, 4), (x + 1.2, 10)], 60, 1.0, gap=0.1)
    # back-and-forth shading scribble: reversals => goop
    pts = []
    for j in range(46):
        x = 5 + j * 0.42 + rng.normal(0, 0.05)
        pts.append((x, 14 + rng.normal(0, 0.3)) if j % 2 == 0 else (x + 0.8, 26 + rng.normal(0, 0.3)))
    sh.poly(p, pts, 260, 1.4, gap=0.2)
    # a looping scribble, varying pressure and speed
    t = np.linspace(0, 1, 700)
    xx = 26 + 20 * t + 3.2 * np.cos(2 * math.pi * 9 * t)
    yy = 20 + 5 * np.sin(2 * math.pi * 1.3 * t) + 3.2 * np.sin(2 * math.pi * 9 * t)
    sh.poly(p, np.c_[xx, yy], lambda u: 120 + 180 * abs(math.sin(5 * u)), lambda u: 0.4 + 1.2 * abs(math.sin(3 * u)), gap=0.2)
    # a light quick sketch line and a pressed signature line
    sh.poly(p, bez(np.r_[4, 34], np.r_[18, 29], np.r_[30, 40], np.r_[46, 33], 80), 350, 0.25, gap=0.2)
    sh.poly(p, bez(np.r_[4, 40], np.r_[16, 36], np.r_[32, 46], np.r_[46, 39], 80), 90, 2.2, gap=0.2)
    # fine point pen spiral
    q = sh.tool("ballpoint-fine")
    sh.load(q, k)
    t = np.linspace(0, 1, 500)
    r = 0.5 + 4.0 * t
    sh.poly(q, np.c_[10 + r * np.cos(6 * math.pi * t), 45 + r * np.sin(6 * math.pi * t) * 0.8], 150, 0.9, gap=0.2)
    return sh.save("ballpoint")


SHEETS = {"brush_pressure": brush_pressure, "drybrush": drybrush, "split": split_tracks,
          "marker": marker, "rollerball": rollerball, "ballpoint": ballpoint}

if __name__ == "__main__":
    names = sys.argv[1:] or list(SHEETS)
    for n in names:
        t0 = time.time()
        p = SHEETS[n]()
        print(f"{p}  {time.time() - t0:.1f}s")
