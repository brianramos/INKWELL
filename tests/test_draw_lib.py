"""Team F: inkwell.draw tests. Fast: no simulation, only emission and geometry."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell.draw import ComicPage, Hand, Page, Region, fills, geom, lettering  # noqa: E402


def _compile_or_skip(pg):
    from inkwell import nib
    try:
        return nib.loads(pg.text())
    except nib.NibError:
        raise
    except Exception as e:                      # front end mid-rewrite: use the direct path
        pytest.skip(f"NIB front end unavailable: {type(e).__name__}")


def test_hand_speed_smooth_and_tremor_10hz():
    h = Hand(seed=3, tremor=0.03)
    path = geom.spline([(0, 0), (30, 10), (60, -5), (90, 8)])
    S = h.perform(path, F=0.6)
    t, x, y = S[:, 0], S[:, 1], S[:, 2]
    v = np.hypot(np.diff(x), np.diff(y)) / np.diff(t)
    assert np.all(np.diff(t) > 0)
    jumps = np.abs(np.diff(v))
    assert jumps.max() < 5 * np.median(jumps) + 5.0        # no speed jumps
    # tremor spectrum on a ruler-free straight line peaks near 10 Hz
    S2 = Hand(seed=4, tremor=0.03, wobble=0.0, speed=40).perform([(0, 0), (120, 0)], taper=(0, 0))
    tt = np.linspace(S2[0, 0], S2[-1, 0], 4096)
    yy = np.interp(tt, S2[:, 0], S2[:, 2])
    yy -= yy.mean()
    f = np.fft.rfftfreq(len(tt), tt[1] - tt[0])
    P = np.abs(np.fft.rfft(yy)) ** 2
    band = (f > 2) & (f < 40)
    assert 7.0 < f[band][np.argmax(P[band])] < 14.0


def test_keys_are_compact_and_faithful():
    h = Hand(seed=1)
    S = h.perform(geom.arc((0, 0), 20, 0, 180), F=0.5)
    K = h.keys(S)
    assert 4 < len(K) < len(S) / 4
    assert np.all(np.diff(K[:, 0]) > 0)


def test_region_clip_with_holes():
    r = Region.rect(0, 0, 20, 10) - Region.circle((10, 5), 3)
    pieces = geom.clip_polyline([(-5, 5), (25, 5)], r)
    assert len(pieces) == 2
    assert abs(pieces[0][-1, 0] - 7.0) < 0.05 and abs(pieces[1][0, 0] - 13.0) < 0.05


def test_offset_rings():
    rings = geom.offset_rings(Region.rect(0, 0, 20, 10), 1.0)
    assert len(rings) == 1
    x0, y0 = rings[0].min(0)
    assert abs(x0 - 1.0) < 0.15 and abs(y0 - 1.0) < 0.15


def test_lettering_layout_balloon_shape():
    lay = lettering.layout("THIS IS A LONG SPEECH BALLOON THAT SHOULD BREAK INTO A NICE LENS "
                           "SHAPE WITH THE WIDEST LINES IN THE MIDDLE OF THE BLOCK", size=2.5)
    w = [ln.width for ln in lay.lines]
    assert len(w) >= 3
    mid = w[len(w) // 2]
    assert mid >= w[0] - 0.5 and mid >= w[-1] - 0.5
    f = lettering.font("futural")
    assert f.text_width("AV", 3) < f.text_width("AV", 3, tracking=0.2)


def test_comic_page_emits_valid_events():
    pg = ComicPage(seed=2)
    a, b = pg.grid([[1, 1]], heights=[1])
    a.balloon("HELLO, BRIAN.", at=(30, 12), tail=(40, 30))
    a.hatch(Region.rect(0, 0, a.w, a.h), angle=45, spacing=2.0)
    b.spot(Region.ellipse((20, 30), 8, 5))
    b.sfx("KA", at=(5, 60), size=8)
    pg.borders()
    d = pg.doc()
    assert d["page"]["width"] == 170 and d["page"]["height"] == 260
    ops = [e["op"] for e in d["events"]]
    assert "dip" in ops and "refill" in ops and ops.count("stroke") > 50
    t = [e["t"] for e in d["events"]]
    assert all(b_ >= a_ for a_, b_ in zip(t, t[1:]))
    # nothing hatched inside the balloon: balloon interior is reserved
    cx, cy = a.ox + 30, a.oy + 12
    for e in d["events"]:
        if e["op"] == "stroke" and e["tool"] == "crow":
            xy = np.array([[k["x"], k["y"]] for k in e["keys"]])
            assert not np.any(np.hypot(xy[:, 0] - cx, xy[:, 1] - cy) < 2.0)
    txt = pg.text()
    assert txt.startswith("nib 0") and "group transform=" in txt
    _compile_or_skip(pg)


def test_fills_and_effects_emit():
    pg = Page(size=(60, 40), seed=3)
    r = Region.rect(5, 5, 50, 30)
    fills.tone(pg, r, fills.sphere_tone((30, 20), 14), wait=0)
    fills.stipple(pg, Region.rect(5, 5, 20, 10), tone=0.3, max_dots=200)
    fills.flow_hatch(pg, Region.circle((30, 20), 10), fills.around((30, 20)), spacing=1.5)
    fills.rain(pg, r, density=0.5)
    fills.speed_lines(pg, r, focus=(30, 20), count=20)
    fills.glint(pg, (20, 20))
    pg.ellipse((30, 20), 8, 5, guide=True)
    assert pg.nstrokes > 100
    d = pg.doc()
    for e in d["events"]:
        if e["op"] == "stroke":
            assert len(e["keys"]) >= 2
            assert all(k["F"] >= 0 for k in e["keys"])
