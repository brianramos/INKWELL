"""Team C: ink and fluid physics tests (fast).  OWNER: Team C."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from examples.ink_specimens import Bench  # noqa: E402


def od(b):
    return b.s.field("dep_pig") + b.s.field("film_pig") + b.s.field("film_dye") + 0.72 * b.s.field("stain")


def test_volume_conservation():
    b = Bench("copy-80", 6, 4, dpi=400, seed=1)
    ink = b.ink("india")
    b.line(ink, [(1, 2), (5, 2.2)], 0.6, 14, speed=60)
    b.wait(0.5)
    dep, gone, blot, pick = b.stats()[:4]
    film, ab = b.s.field("film").sum(), b.s.field("abs").sum()
    assert dep > 0
    assert abs(dep - (film + ab + gone + blot + pick)) / dep < 0.01


def test_absorbs_faster_on_unsized_paper():
    def absorbed(paper):
        b = Bench(paper, 4, 4, dpi=300, seed=2)
        ink = b.ink("iron-gall")
        b.stamp(ink, 2, 2, 0.6, 12)
        b.wait(0.2)
        return b.s.field("abs").sum()
    assert absorbed("newsprint") > 3 * absorbed("bristol-smooth")


def test_iron_gall_darkens_and_blot_lightens():
    b = Bench("bristol-vellum", 4, 4, dpi=300, seed=3)
    ink = b.ink("iron-gall", age_tau=2.0, age_darken=0.9)
    b.stamp(ink, 2, 2, 0.8, 10)
    b.wait(0.05)
    a = b.render().astype(float).mean()
    b.wait(10)
    c = b.render().astype(float).mean()
    assert c < a                                   # aged darker
    b2 = Bench("bristol-vellum", 4, 4, dpi=300, seed=3)
    k2 = b2.ink("india")
    b2.stamp(k2, 2, 2, 0.8, 14)
    b2.wait(0.05)
    b2.s.blot(0, 0, 4, 4, 0.03, 1.0, 1.0)
    b2.wait(10)
    b3 = Bench("bristol-vellum", 4, 4, dpi=300, seed=3)
    k3 = b3.ink("india")
    b3.stamp(k3, 2, 2, 0.8, 14)
    b3.wait(10.05)
    assert od(b2).sum() < 0.8 * od(b3).sum()


def test_fresh_line_smears_old_india_does_not():
    def smeared(age):
        b = Bench("bristol-vellum", 8, 6, dpi=300, seed=4)
        ink = b.ink("india")
        b.line(ink, [(4, 0.5), (4, 5.5)], 0.6, 12, speed=100)
        b.wait(age)
        b.line(ink, [(1.5, 3), (6.5, 3)], 1.0, 0.0, speed=40, pressure=0.3, drag=0.9, taper=False)
        b.wait(0.2)
        f = od(b)
        p = b.p
        return f[:, int(5.0 / p):].sum()           # colorant dragged right of the line
    assert smeared(0.5) > 4 * smeared(60.0) + 1e-6


def _flat_puddle(b, ink, cx, cy, r, film):
    from examples.ink_specimens import flat_puddle
    flat_puddle(b, ink, cx, cy, r, film)


def test_edge_darkening_rim_vs_centre():
    """A levelled puddle dries with a pinned contact line: the rim OD is >= 1.15x the centre."""
    b = Bench("bristol-vellum", 4, 4, dpi=400, seed=21)
    ink = b.ink("sumi", od_per_um=0.06)
    _flat_puddle(b, ink, 2, 2, 1.2, 26)
    b.wait(45)
    b.render()
    od = od_field = b.s.field("dep_pig") + b.s.field("film_pig") + 0.72 * b.s.field("stain")
    yy, xx = np.mgrid[0:od.shape[0], 0:od.shape[1]]
    r = np.hypot(yy + 0.5 - 2 / b.p, xx + 0.5 - 2 / b.p) * b.p
    centre = od[r < 0.6].mean()
    rim = max(od[(r > a) & (r < a + 0.1)].mean() for a in np.arange(0.9, 1.35, 0.05))
    assert rim >= 1.15 * centre, (rim, centre)


def test_feathering_on_absorbent_paper_not_on_bristol():
    """The same iron-gall line spreads into the sheet on newsprint and stays put on bristol."""
    def wetted(paper):
        b = Bench(paper, 6, 3, dpi=400, seed=7)
        ink = b.ink("iron-gall")
        b.line(ink, [(1, 1.5), (5, 1.5)], 0.45, 14, speed=40, taper=False)
        b.wait(4)
        b.render()
        col = (b.s.field("stain") + b.s.field("dep_pig"))[:, int(3 / b.p)]
        return (col > 0.02).sum() * b.p
    assert wetted("newsprint") > 1.25 * wetted("bristol-smooth")


def test_draft_quality_resolves_at_once():
    from inkwell.schema.ink import set_quality, fluid_timing
    b = Bench("copy-80", 6, 3, dpi=300, seed=2)
    set_quality(b.s, "draft")
    ink = b.ink("india")
    b.line(ink, [(1, 1.5), (5, 1.5)], 0.5, 12, speed=60)
    b.wait(1.0)
    ft = fluid_timing(b.s)
    assert ft["quality"] == "draft" and ft["tile_steps"] == 0
    assert b.s.field("film").max() == 0 and b.s.field("dep_pig").max() > 1.0
    assert b.render(ss=1).min() < 60


def test_lazy_and_stepped_paths_conserve_volume():
    """Thin films go lazy (closed form); thick ones step: both keep the books exact."""
    b = Bench("bristol-vellum", 6, 4, dpi=400, seed=1)
    ink = b.ink("india")
    b.line(ink, [(0.8, 1.0), (5.2, 1.2)], 0.4, 4, speed=80)        # thin: lazy
    b.blob(ink, 3, 2.8, 0.8, 40, dwell=0.2)                          # thick: stepped
    b.wait(2.0)
    b.render()                                                       # lazy tiles catch up here
    dep, gone, blot, pick = b.stats()[:4]
    film, ab = b.s.field("film").sum(), b.s.field("abs").sum()
    assert abs(dep - (film + ab + gone + blot + pick)) / dep < 0.01


@pytest.mark.slow
def test_bench_200_active_tiles_step_time():
    """ARCHITECTURE 10 / TEAMS C: 200 active tiles step in under 15 ms (2 cores, unloaded)."""
    import time
    from inkwell.schema.ink import fluid_timing
    b = Bench("bristol-vellum", 60, 60, dpi=400, seed=3)          # 15 x 15 tiles
    ink = b.ink("india")
    for k in range(14):                                            # wet lines through ~200 tiles
        y = 2 + 4.0 * k
        b.line(ink, [(1, y), (59, y + 1.5)], 0.5, 9, speed=600, taper=False)
    f0 = fluid_timing(b.s)
    t0 = time.time()
    b.wait(1.0)
    f1 = fluid_timing(b.s)
    steps = f1["tile_steps"] - f0["tile_steps"]
    per_tile = (f1["fluid_s"] - f0["fluid_s"]) / max(steps, 1)
    print(f"{steps} tile-steps, {1e6 * per_tile:.0f} us/tile-step, wall {time.time() - t0:.2f}s")
    assert per_tile * 200 < 0.015
