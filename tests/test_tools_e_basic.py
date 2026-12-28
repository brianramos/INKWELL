"""Team E: brush, felt, rollerball and ballpoint mechanisms. Fast (< 10 s total)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import schema  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

DPI = 300


def make(paper="bristol-smooth", w=40, h=24, dpi=DPI, seed=3):
    s = Sim(w, h, dpi=dpi, seed=seed)
    s.set_paper(schema.resolve(*schema.paper_schema(), paper, {}, "paper"))
    return s


def ink(s, preset="india"):
    return s.define_ink(preset, schema.resolve(*schema.ink_schema(), preset, {}, "ink"))


def tool(s, preset, **ov):
    ttype, _ = schema.tool_presets()[preset]
    T = schema.tool_types()[ttype]
    return s.tool(ttype, schema.resolve(T.params, T.presets, preset, ov, ttype))


def line(s, t, p0, p1, F, speed=60.0, tilt=40, az=30, t0=None, rot=0):
    """Straight stroke sampled densely (<= 0.3 px), F a number or function of u."""
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    n = max(3, int(L / (0.3 * s.px_mm)) + 2)
    u = np.linspace(0, 1, n)
    smp = np.zeros((n, 13))
    start = (s.time if t0 is None else t0) + 0.05
    smp[:, 0] = start + u * L / speed
    smp[:, 1] = p0[0] + (p1[0] - p0[0]) * u
    smp[:, 2] = p0[1] + (p1[1] - p0[1]) * u
    smp[:, 4] = [F(x) for x in u] if callable(F) else F
    smp[:, 5] = math.radians(tilt)
    smp[:, 6] = math.radians(az)
    smp[:, 7] = math.radians(rot)
    smp[:, 8] = (p1[0] - p0[0]) / L * speed
    smp[:, 9] = (p1[1] - p0[1]) / L * speed
    smp[0, 12] = 1
    smp[-1, 12] = 2
    return s.stroke(t, smp)


def wet(s, region=None):
    return s.field("film", region) + s.field("abs", region)


def inked(s, x0, y0, w, h, level=150):
    """Boolean mask of pixels that scan dark (sRGB < level) in a mm rect: what a reader sees."""
    i0, j0 = int(x0 / s.px_mm), int(y0 / s.px_mm)
    img = s.render(gray=True, region=(i0, j0, int(w / s.px_mm), int(h / s.px_mm)))
    return img < level


def width_at(s, x_mm, y0_mm, y1_mm, thr=0.3):
    i = int(x_mm / s.px_mm)
    j0, j1 = int(y0_mm / s.px_mm), int(y1_mm / s.px_mm)
    col = wet(s, (i, j0, 1, j1 - j0))[:, 0]
    return (col > thr).sum() * s.px_mm


def runs(mask):
    m = np.concatenate([[0], mask.astype(int), [0]])
    return int((np.diff(m) == 1).sum())


# ------------------------------------------------------------------ brush
def test_brush_width_monotone_in_force():
    with make(w=30, h=36) as s:
        k = ink(s)
        b = tool(s, "sable-2")
        widths = []
        for i, F in enumerate([0.02, 0.1, 0.3, 0.6, 1.2]):
            s.load(b, k, 10, 1.0, 0.2)
            y = 4 + i * 7.0
            line(s, b, (4, y), (26, y), F, speed=50, az=90)
            widths.append(width_at(s, 18, y - 3.4, y + 3.4))
        assert all(b2 > a for a, b2 in zip(widths, widths[1:])), widths
        assert widths[0] < 0.4 and widths[-1] > 2.0, widths      # hairline .. belly


def test_brush_taper_follows_press_and_lift():
    with make(w=50, h=12) as s:
        k = ink(s)
        b = tool(s, "sable-2")
        s.load(b, k, 10, 1.0, 0.2)
        line(s, b, (5, 6), (45, 6), lambda u: 0.02 + 0.8 * math.sin(math.pi * u) ** 2, speed=50, az=90)
        w = [width_at(s, x, 2, 10) for x in (8, 15, 25, 35, 42)]
        assert w[2] > w[1] > w[0] and w[2] > w[3] > w[4], w


def test_brush_conserves_volume():
    with make(w=40, h=12) as s:
        k = ink(s)
        b = tool(s, "sable-2")
        s.load(b, k, 10, 1.0, 0.2)
        r0 = s.query(b, "reservoir")
        st = line(s, b, (5, 6), (35, 6), 0.5, speed=60)
        r1 = s.query(b, "reservoir")
        assert st.deposited_ul > 0.05
        assert abs((r0 - r1) - (st.deposited_ul - st.picked_ul)) < 0.01 * st.deposited_ul + 1e-6


def test_brush_splits_into_tracks_when_low():
    with make(w=40, h=12) as s:
        k = ink(s)
        b = tool(s, "wolf-medium", split=0.9)
        s.load(b, k, 4, 0.2, 0.95)                    # a starved charge
        line(s, b, (4, 6), (36, 6), 0.9, speed=90, az=90, tilt=50)
        col = inked(s, 24, 0.5, 0.2, 11.0)[:, 0]
        assert runs(col) >= 3, col.astype(int)


@pytest.mark.parametrize("paper,load,lo,hi", [("watercolor-cold", "low", 0.0, 0.70),
                                              ("bristol-smooth", "full", 0.95, 1.01)])
def test_dry_brush_coverage(paper, load, lo, hi):
    with make(paper, w=34, h=24) as s:
        k = ink(s)
        b = tool(s, "sable-6")
        y = 6.0
        if load == "low":
            s.load(b, k, 3, 0.2, 0.95)
            for yy in (4.0, 11.0):                    # drying strokes on their own rows
                line(s, b, (4, yy), (30, yy), 0.45, speed=100, az=90, tilt=55)
            y = 18.0
        else:
            s.load(b, k, 14, 1.0, 0.1)
        line(s, b, (4, y), (30, y), 0.45, speed=100, az=90, tilt=55)
        cov = inked(s, 10, y - 0.8, 14, 1.6).mean()
        assert lo <= cov <= hi, cov


# ------------------------------------------------------------------- felt
def test_felt_drains_on_long_fast_stroke_and_recovers():
    with make("marker-layout", w=50, h=40) as s:
        k = ink(s, "fineliner-pigment")
        f = tool(s, "fineliner-03")
        s.load(f, k, 0, 1.0, 0)
        sat0 = s.query(f, "saturation")
        for i in range(8):                           # ~300 mm at 300 mm/s, short pen lifts
            y = 3 + i * 4.5
            line(s, f, (3, y), (47, y), 0.5, speed=300, t0=s.time - 0.045)
        sat1 = s.query(f, "saturation")
        assert sat1 < 0.85 * sat0, (sat0, sat1)
        s.wait(2.0)
        assert s.query(f, "saturation") > 0.95 * sat0


def test_felt_pause_makes_a_blot():
    with make("marker-layout", w=30, h=12) as s:
        k = ink(s, "alcohol-marker")
        m = tool(s, "marker-bullet")
        s.load(m, k, 0, 1.0, 0)
        n = 400
        smp = np.zeros((n, 13))
        smp[:, 0] = s.time + 0.05 + np.linspace(0, 1.2, n)
        smp[:, 1] = np.interp(np.linspace(0, 1.2, n), [0, 0.1, 1.1, 1.2], [5, 12, 12, 19])
        smp[:, 2] = 6
        smp[:, 4] = 0.6
        smp[:, 5] = math.radians(40)
        s.stroke(m, smp)
        w_pause = width_at(s, 12, 1, 11, thr=0.5)
        w_line = width_at(s, 17, 1, 11, thr=0.5)
        assert w_pause > 1.3 * w_line, (w_pause, w_line)


def test_chisel_thick_thin():
    with make("marker-layout", w=40, h=30) as s:
        k = ink(s, "alcohol-marker")
        c = tool(s, "marker-chisel", chisel_width=4.0, chisel_thickness=1.0)
        s.load(c, k, 0, 1.0, 0)
        # edge direction = az + 90 + rot = 0deg (horizontal) for az=30, rot=-120
        line(s, c, (8, 4), (8, 26), 0.8, speed=60, az=30, rot=-120)      # across the edge: thick
        line(s, c, (14, 15), (36, 15), 0.8, speed=60, az=30, rot=-120)   # along the edge: thin
        i0, j = int(3 / s.px_mm), int(15 / s.px_mm)
        row = wet(s, (i0, j, int(10 / s.px_mm), 1))[0]
        thick = (row > 0.5).sum() * s.px_mm
        thin = width_at(s, 25, 9, 21, thr=0.5)
        assert thick > 2.5 * thin, (thick, thin)
        # `thick` is the extent of liquid (film + absorbed): a 4 mm chisel plus the alcohol
        # ink's wicking halo on layout paper, which grew with the fluid model (integrator)
        assert 3.5 < thick < 6.0 and thin < 1.8, (thick, thin)


# ------------------------------------------------------------------- balls
def test_ballpoint_start_blobs():
    with make("copy-80", w=40, h=12) as s:
        k = ink(s, "ballpoint-paste")
        p = tool(s, "bic-medium", blob=1.0)
        s.load(p, k, 0, 0.5, 0)
        for i in range(12):
            s.wait(1.0)
            x = 2 + i * 3.0
            line(s, p, (x, 3), (x + 0.5, 7), 1.0, speed=60)
        assert s.query(p, "start_blobs") >= 6


def test_ballpoint_skips_rise_with_speed_and_tooth():
    rates = {}
    for paper in ("bristol-smooth", "watercolor-cold"):
        for v in (40, 600):
            with make(paper, w=50, h=6, dpi=200) as s:
                k = ink(s, "ballpoint-paste")
                p = tool(s, "bic-medium")
                s.load(p, k, 0, 0.5, 0)
                for i in range(2):
                    line(s, p, (3, 2 + 2 * i), (47, 2 + 2 * i), 0.8, speed=v)
                rates[paper, v] = s.query(p, "skips") / (2 * 44.0)
    assert rates["bristol-smooth", 600] > rates["bristol-smooth", 40]
    assert rates["watercolor-cold", 600] > rates["bristol-smooth", 600]


def test_ball_flow_follows_rotation():
    with make("bristol-smooth", w=50, h=10) as s:
        k = ink(s, "gel")
        r = tool(s, "roller-05", skip=0.0, blob=0.0)
        s.load(r, k, 0, 0.5, 0)
        r0 = s.query(r, "reservoir")
        line(s, r, (5, 5), (45, 5), 0.8, speed=50)
        revs = s.query(r, "revolutions")
        assert abs(revs - 40 / (math.pi * 0.5) * (1 - math.exp(-0.8 / (0.03 + 0.25 * 0.15)))) < 0.5
        used = r0 - s.query(r, "reservoir")
        assert 0.3 * revs * 0.003 < used <= 1.01 * revs * 0.003 + 1e-6
