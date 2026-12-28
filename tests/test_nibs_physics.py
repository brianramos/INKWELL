"""Team D acceptance tests: pointed, broad, quill and technical pens.

All sims are tiny (a few tiles) so the suite stays fast on shared CPUs.
Widths are measured on the deposited colorant, not just on what the tool
reports, wherever the resolution allows it.
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import schema  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

COLORANT = ("film_pig", "film_dye", "dep_pig", "stain", "abs_pig", "abs_dye")


def make_sim(w, h, dpi=400, paper="bristol-vellum", seed=1):
    s = Sim(w, h, dpi=dpi, seed=seed)
    s.set_paper(schema.resolve(*schema.paper_schema(), paper, {}))
    return s


def ink(s, preset, **over):
    return s.define_ink(preset + str(len(s.inks)), schema.resolve(*schema.ink_schema(), preset, over))


def tool(s, ttype, preset, **over):
    T = schema.tool_types()[ttype]
    return s.tool(ttype, schema.resolve(T.params, T.presets, preset, over, ttype))


def line(s, x0, y0, x1, y1, speed=50.0, F=0.5, tilt=45.0, az=90.0, rot=0.0, t0=None):
    """Straight stroke samples: <= 0.3 px and <= 2 ms apart, with velocities."""
    px = s.px_mm
    L = math.hypot(x1 - x0, y1 - y0)
    dur = max(L / speed, 1e-3)
    n = int(math.ceil(max(L / (0.3 * px), dur / 0.002))) + 1
    u = np.linspace(0.0, 1.0, n)
    a = np.zeros((n, 13))
    a[:, 0] = (s.time + 0.05 if t0 is None else t0) + u * dur
    a[:, 1] = x0 + u * (x1 - x0)
    a[:, 2] = y0 + u * (y1 - y0)
    a[:, 4] = F(u) if callable(F) else F
    a[:, 5] = math.radians(tilt)
    a[:, 6] = math.radians(az)
    a[:, 7] = math.radians(rot)
    a[:, 8] = (x1 - x0) / dur
    a[:, 9] = (y1 - y0) / dur
    a[0, 12] = 1
    a[-1, 12] = 2
    return a


def colorant(s):
    return sum(s.field(f) for f in COLORANT)


def row_widths(c, rows, frac=0.2):
    """Ink width (px) on each row: outer extent of pixels above frac of the row's max."""
    out = []
    for r in rows:
        v = c[r]
        idx = np.flatnonzero(v > frac * v.max()) if v.max() > 0 else []
        out.append(int(idx[-1] - idx[0] + 1) if len(idx) else 0)
    return np.array(out)


# ---------------------------------------------------------------- pointed nib
def test_pointed_width_monotone_in_force():
    forces = [0.02, 0.3, 0.8, 1.6, 3.0]
    with make_sim(4 + 2.6 * len(forces), 6, dpi=600) as s:
        k = ink(s, "india")
        g = tool(s, "pointed-nib", "nikko-g")
        reported, measured = [], []
        for i, F in enumerate(forces):
            s.load(g, k, 4, 0.4, 0.4)
            x = 2 + 2.6 * i
            s.stroke(g, line(s, x, 1, x, 5, speed=40, F=F))
            reported.append(s.query(g, "width"))
        c = colorant(s)
        for i in range(len(forces)):
            x = 2 + 2.6 * i
            x0, x1 = int((x - 1.2) / s.px_mm), int((x + 1.2) / s.px_mm)
            rows = range(int(3 / s.px_mm), int(5 / s.px_mm))
            measured.append(np.median(row_widths(c[:, x0:x1], rows)) * s.px_mm)
    rep = np.array(reported)
    assert np.all(np.diff(rep) >= -1e-9), rep
    assert np.all(np.diff(measured) >= -1.5 * 25.4 / 600), measured   # 1.5 px slack
    assert measured[0] < 0.2, "zero force should give a hairline"
    assert measured[-1] > 0.85, "full flex should give a ~1 mm swell"
    # saturation at max_splay: width per newton falls off at high force
    slope_lo = (rep[2] - rep[1]) / (forces[2] - forces[1])
    slope_hi = (rep[-1] - rep[-2]) / (forces[-1] - forces[-2])
    assert slope_hi < 0.4 * slope_lo, (slope_lo, slope_hi)


def test_sideways_stroke_stays_thin():
    """Splay is across the nib axis: pressure moving sideways barely widens."""
    with make_sim(14, 8, dpi=600) as s:
        k = ink(s, "india")
        g = tool(s, "pointed-nib", "nikko-g")
        s.load(g, k, 4, 0.4, 0.4)
        s.stroke(g, line(s, 2, 2, 2, 7, F=1.2))            # pull, along the nib axis
        pull = s.query(g, "width")
        s.stroke(g, line(s, 4, 4, 12, 4, F=1.2))           # sideways
        c = colorant(s)
        cols = range(int(7 / s.px_mm), int(10 / s.px_mm))
        side = np.median(row_widths(c.T[:, int(3 / s.px_mm):int(5 / s.px_mm)], cols)) * s.px_mm
    assert pull > 0.6
    assert side < 0.35 * pull


def _railroad(preset, F, speed, viscosity=None):
    with make_sim(8, 10, dpi=600) as s:
        over = {"viscosity": viscosity} if viscosity else {}
        k = ink(s, preset, **over)
        g = tool(s, "pointed-nib", "zebra-g")
        s.load(g, k, 4, 0.4, 0.3)
        rr = []
        smp = line(s, 4, 1, 4, 9, speed=speed, F=F)
        s.stroke(g, smp)
        rr = s.query(g, "railroad")
        c = colorant(s)
        rows = range(int(4 / s.px_mm), int(7 / s.px_mm))
        x0, x1 = int(2.5 / s.px_mm), int(5.5 / s.px_mm)
        gaps = 0
        for r in rows:
            v = c[r, x0:x1]
            on = v > 0.25 * v.max()
            idx = np.flatnonzero(on)
            if len(idx) and (idx[-1] - idx[0] + 1 - len(idx)) >= 2:
                gaps += 1                                   # an empty channel between rails
        return rr, gaps / len(rows)


def test_railroading_high_splay_thin_ink_fast():
    rr, gaps = _railroad("iron-gall", F=2.0, speed=220)
    assert rr > 0.6 and gaps > 0.5, (rr, gaps)


def test_no_railroading_at_low_splay():
    rr, gaps = _railroad("iron-gall", F=0.3, speed=220)
    assert rr < 0.05 and gaps < 0.05, (rr, gaps)


def test_viscous_ink_bridges_wider():
    thin, _ = _railroad("india", F=2.0, speed=150, viscosity=3)
    thick, _ = _railroad("india", F=2.0, speed=150, viscosity=40)
    assert thick < thin


@pytest.mark.slow
def test_line_fades_after_n_mm_set_by_reservoir():
    def fade_length(reservoir):
        with make_sim(40, 22, dpi=100) as s:
            k = ink(s, "india")
            g = tool(s, "pointed-nib", "nikko-g", reservoir=reservoir)
            s.load(g, k, 6, 0.5, 0.0)
            first, run = None, 0.0
            for i in range(19):
                x = 1 + 2 * i
                st = s.stroke(g, line(s, x, 1, x, 21, speed=120, F=0.6))
                per_mm = st.deposited_ul / st.length_mm
                first = first or per_mm
                run += st.length_mm
                if per_mm < 0.3 * first:
                    return run
            return run
    short, longer = fade_length(0.5), fade_length(1.0)
    assert short < 200, short
    assert longer > 1.4 * short, (short, longer)


def test_volume_conserved_by_tool():
    with make_sim(12, 8, dpi=400) as s:
        k = ink(s, "india")
        for ttype, preset in [("pointed-nib", "hunt-102"), ("broad-nib", "speedball-c4"),
                              ("quill", "goose"), ("technical-pen", "rapido-050")]:
            t = tool(s, ttype, preset)
            s.load(t, k, 4, 0.4, 0.2)
            smp = line(s, 2, 2, 10, 6, speed=60, F=0.5, tilt=8 if ttype == "technical-pen" else 40)
            s.advance(smp[0, 0])
            r0 = s.query(t, "reservoir")
            st = s.stroke(t, smp)
            r1 = s.query(t, "reservoir")
            assert st.deposited_ul > 0, ttype
            assert abs((r0 - r1) - (st.deposited_ul - st.picked_ul)) < 1e-6 + 1e-4 * st.deposited_ul, ttype


@pytest.mark.slow
def test_upstroke_catch_only_against_tines():
    with make_sim(16, 14, dpi=200, paper="watercolor-cold", seed=4) as s:
        k = ink(s, "india")
        g = tool(s, "pointed-nib", "hunt-102", catch=1.0, spatter=1.0)
        s.load(g, k, 6, 0.4, 0.0)
        for i in range(8):                                    # pulls toward the hand (+y)
            s.stroke(g, line(s, 1.5 + i, 1, 1.5 + i, 12, speed=90, F=0.6))
        pulls = s.query(g, "snags")
        for i in range(8):                                    # pushes against the tines
            s.load(g, k, 6, 0.4, 0.0)
            s.stroke(g, line(s, 9.5 + 0.8 * i, 12, 9.5 + 0.8 * i, 1, speed=90, F=0.6))
        pushes = s.query(g, "snags") - pulls
    assert pulls == 0
    assert pushes >= 2


def test_start_dwell_puddles():
    with make_sim(8, 6, dpi=600) as s:
        k = ink(s, "india")
        g = tool(s, "pointed-nib", "nikko-g")
        s.load(g, k, 4, 0.4, 0.2)
        a = line(s, 3, 3, 3.0001, 3, speed=0.0005, F=0.3)     # held still for ~0.2 s
        s.stroke(g, a)
        c = colorant(s)
        on = c > 0.2 * c.max()
    width_px = on.any(axis=0).sum()
    assert width_px * s.px_mm > 0.3, "a dwelling nib should leave a puddle wider than its hairline"


def test_idle_nib_dries_and_skips_at_start():
    with make_sim(10, 6, dpi=300) as s:
        k = ink(s, "india")
        g = tool(s, "pointed-nib", "nikko-g")
        h = tool(s, "pointed-nib", "nikko-g")
        s.load(g, k, 4, 0.4, 0.2)
        s.wait(90.0)                                          # nothing on the sheet yet: cheap
        assert s.query(g, "crust") > 0.5
        s.load(h, k, 4, 0.4, 0.2)
        fresh = s.stroke(h, line(s, 2, 1, 2, 3, speed=60, F=0.4)).deposited_ul
        dried = s.stroke(g, line(s, 5, 1, 5, 3, speed=60, F=0.4)).deposited_ul
        s.stroke(g, line(s, 7, 0.5, 7, 5.5, speed=60, F=0.4))  # writing re-dissolves the skin
        assert s.query(g, "crust") < 0.2
    assert dried < 0.8 * fresh


# ---------------------------------------------------------------- broad nib
@pytest.mark.slow
def test_broad_width_max_perpendicular_min_parallel():
    with make_sim(30, 30, dpi=100) as s:                     # geometry only: coarse is fine
        k = ink(s, "india")
        b = tool(s, "broad-nib", "speedball-c2")              # 2.6 mm edge
        s.load(b, k, 5, 0.5, 0.2)
        az = 60.0                                             # edge direction 150 deg
        res = {}
        for ang in range(0, 180, 15):
            th = math.radians(ang)
            x0, y0 = 15 - 4 * math.cos(th), 15 - 4 * math.sin(th)
            s.stroke(b, line(s, x0, y0, 15 + 4 * math.cos(th), 15 + 4 * math.sin(th), speed=40, F=0.5, az=az))
            res[ang] = s.query(b, "width")
    widths = np.array([res[a] for a in sorted(res)])
    angles = np.array(sorted(res))
    edge = (az + 90) % 180                                    # 150
    amax, amin = angles[widths.argmax()], angles[widths.argmin()]
    d = lambda a, b: min(abs(a - b), 180 - abs(a - b))      # noqa: E731
    assert d(amax, (edge + 90) % 180) <= 15
    assert d(amin, edge) <= 15
    assert abs(widths.max() - 2.6) / 2.6 < 0.10


def test_broad_measured_width_perpendicular():
    with make_sim(12, 10, dpi=600) as s:
        k = ink(s, "india")
        b = tool(s, "broad-nib", "speedball-c4")              # 1.5 mm, edge horizontal at az=90
        s.load(b, k, 5, 0.5, 0.2)
        s.stroke(b, line(s, 6, 1, 6, 9, speed=30, F=0.5, az=90))
        c = colorant(s)
        rows = range(int(4 / s.px_mm), int(6 / s.px_mm))
        w = np.median(row_widths(c, rows)) * s.px_mm
    assert abs(w - 1.5) / 1.5 < 0.12, w


def test_broad_corner_lift_narrows_contact():
    with make_sim(12, 8, dpi=400) as s:
        k = ink(s, "india")
        b = tool(s, "broad-nib", "speedball-c2")
        s.load(b, k, 5, 0.5, 0.2)
        s.stroke(b, line(s, 3, 1, 3, 7, speed=30, F=0.3, az=90, rot=0))
        flat = s.query(b, "width")
        s.stroke(b, line(s, 8, 1, 8, 7, speed=30, F=0.3, az=90, rot=25))
        rolled = s.query(b, "width")
    assert rolled < 0.6 * flat


# ---------------------------------------------------------------- quill
@pytest.mark.slow
def test_quill_wears_and_softens():
    with make_sim(30, 30, dpi=100) as s:
        k = ink(s, "iron-gall")
        q = tool(s, "quill", "crow", wear_rate=1.0)
        s.load(q, k, 5, 0.4, 0.2)
        s.stroke(q, line(s, 2, 2, 2, 6, speed=60, F=0.02))
        w0 = s.query(q, "width")
        for i in range(32):                                   # ~0.8 m of line
            if i % 6 == 0:
                s.load(q, k, 5, 0.4, 0.2)
            x = 3 + (i % 26)
            s.stroke(q, line(s, x, 1, x, 27, speed=300, F=0.3))
        s.stroke(q, line(s, 2, 22, 2, 27, speed=60, F=0.02))
        w1 = s.query(q, "width")
        wear = s.query(q, "wear")
    assert wear > 0.5
    assert w1 > 1.5 * w0, (w0, w1)


@pytest.mark.slow
def test_quill_drains_faster_than_steel():
    """No breather: a quill's flow tails off while much of its load is left."""
    def density_after(ttype, preset, used=0.45):
        with make_sim(44, 24, dpi=100) as s:
            k = ink(s, "india")
            t = tool(s, ttype, preset)
            s.load(t, k, 5, 0.4, 0.2)
            r0 = s.query(t, "reservoir")
            first = last = None
            for i in range(40):
                st = s.stroke(t, line(s, 1 + 2 * (i % 21), 1, 1 + 2 * (i % 21), 23, speed=80, F=0.4))
                last = st.deposited_ul / st.length_mm
                first = first or last
                if r0 - s.query(t, "reservoir") > used * r0:
                    break
            return last / first
    assert density_after("quill", "goose") < 0.9 * density_after("broad-nib", "speedball-c4")


# ---------------------------------------------------------------- technical pen
def test_techpen_constant_width_within_tolerance():
    with make_sim(14, 9, dpi=600) as s:
        k = ink(s, "india")
        r = tool(s, "technical-pen", "rapido-100")
        s.load(r, k, 0, 1, 0)
        widths = []
        for i, (tilt, az) in enumerate([(0, 0), (6, 60), (11, 150), (11, 250)]):
            x = 2 + 3.2 * i
            s.stroke(r, line(s, x, 1, x, 8, speed=40, F=0.3, tilt=tilt, az=az))
        c = colorant(s)
        for i in range(4):
            x = 2 + 3.2 * i
            x0, x1 = int((x - 1.3) / s.px_mm), int((x + 1.3) / s.px_mm)
            rows = range(int(3 / s.px_mm), int(6 / s.px_mm))
            widths.append(np.median(row_widths(c[:, x0:x1], rows, frac=0.5)) * s.px_mm)
    w = np.array(widths)
    assert np.all(np.abs(w / w.mean() - 1) < 0.05), w
    assert abs(w.mean() - 1.0) < 0.15


def test_techpen_skips_beyond_tolerance_and_needs_contact():
    with make_sim(20, 10, dpi=300) as s:
        k = ink(s, "india")
        r = tool(s, "technical-pen", "rapido-050")
        s.load(r, k, 0, 1, 0)
        ok = s.stroke(r, line(s, 2, 2, 18, 2, speed=40, F=0.3, tilt=5)).deposited_ul
        bad = s.stroke(r, line(s, 2, 5, 18, 5, speed=40, F=0.3, tilt=35)).deposited_ul
        lifted = line(s, 2, 8, 18, 8, speed=40, F=-1.0)
        lifted[:, 3] = 0.3                                    # z above the paper, no force
        none = s.stroke(r, lifted).deposited_ul
        c = colorant(s)
        y = int(5 / s.px_mm)
        cover = (c[y - 3:y + 4, int(3 / s.px_mm):int(17 / s.px_mm)].max(axis=0) > 0.05).mean()
    assert none == 0.0
    assert bad < 0.6 * ok
    assert cover < 0.85
