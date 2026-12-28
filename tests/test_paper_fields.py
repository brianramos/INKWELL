"""Team B (paper) acceptance tests: seams, determinism, purity, statistics."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import schema  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

P, PR = schema.paper_schema()
REQUIRED = ["bristol-smooth", "bristol-vellum", "watercolor-hot", "watercolor-cold",
            "xuan", "newsprint", "copy-80", "marker-layout"]


def paper(name, **ov):
    return schema.resolve(P, PR, name, ov, "paper")


def test_required_presets_exist():
    for n in REQUIRED:
        assert n in PR


@pytest.mark.parametrize("name", ["copy-80", "watercolor-cold", "newsprint"])
def test_no_seams_in_fields(name):
    """Differences across tile edges look like differences inside tiles."""
    with Sim(3 * 64 * 25.4 / 400, 3 * 64 * 25.4 / 400, dpi=400, seed=5) as s:
        s.set_paper(paper(name))
        for f in ("height", "fiber", "absorb", "albedo", "orient_c"):
            a = s.field(f)
            dx = np.abs(np.diff(a, axis=1))
            dy = np.abs(np.diff(a, axis=0))
            edge = np.concatenate([dx[:, 63], dx[:, 127], dy[63, :], dy[127, :]])
            inner = np.concatenate([dx[:, 30], dx[:, 95], dy[30, :], dy[95, :]])
            assert edge.mean() < 1.3 * inner.mean() + 1e-6, (f, edge.mean(), inner.mean())


def test_no_seams_in_render():
    with Sim(3 * 64 * 25.4 / 600, 2 * 64 * 25.4 / 600, dpi=600, seed=2) as s:
        s.set_paper(paper("watercolor-cold"))
        img = s.render(gray=True, noise=0).astype(float)
    d = np.abs(np.diff(img, axis=1)).mean(axis=0)
    edge = d[[63, 127]].mean()
    inner = np.delete(d, [63, 127]).mean()
    assert edge < 1.25 * inner, (edge, inner)


def test_deterministic_across_threads_and_sheets():
    imgs = []
    for th, w in ((1, 9.0), (2, 9.0), (2, 14.0)):
        with Sim(w, 7.0, dpi=400, seed=9, threads=th) as s:
            s.set_paper(paper("xuan"))
            imgs.append((s.render(noise=0), s.field("height", region=(0, 0, 128, 100))))
    assert np.array_equal(imgs[0][0], imgs[1][0])
    # a tile is a pure function of (params, seed, tile coords): sheet size does not matter
    assert np.array_equal(imgs[1][1], imgs[2][1])


@pytest.mark.parametrize("name", list(PR))
def test_preset_statistics(name):
    v = paper(name)
    with Sim(12, 12, dpi=400, seed=3) as s:
        s.set_paper(v)
        h = s.field("height")
        rms = h.std()
        want = v["tooth_height"] * 1000
        assert abs(rms - want) < 0.15 * want, (rms, want)
        assert abs(h.mean()) < 0.25 * want
        for f in ("absorb", "capacity", "aux0", "fiber", "albedo"):
            assert np.isfinite(s.field(f)).all() and s.field(f).min() >= 0, f
        oc, os_ = s.field("orient_c"), s.field("orient_s")
        assert np.hypot(oc, os_).max() <= 0.921


@pytest.mark.parametrize("grain", [0.0, 30.0, 90.0])
def test_orientation_follows_grain(grain):
    with Sim(10, 10, dpi=300, seed=4) as s:
        s.set_paper(paper("newsprint", grain=grain))
        oc, os_ = s.field("orient_c").mean(), s.field("orient_s").mean()
    ang = 0.5 * np.degrees(np.arctan2(os_, oc))
    err = (ang - grain + 90) % 180 - 90
    assert abs(err) < 6, (ang, grain)
    assert 0.35 < np.hypot(oc, os_) < 0.8


def test_physics_ordering():
    """Xuan wicks far more than bristol; newsprint is darker than copy; cold press is rougher."""
    def stat(name, f):
        with Sim(6, 6, dpi=300, seed=1) as s:
            s.set_paper(paper(name))
            return s.field(f)
    assert stat("xuan", "absorb").mean() > 10 * stat("bristol-smooth", "absorb").mean()
    assert stat("newsprint", "albedo").mean() < stat("copy-80", "albedo").mean()
    assert stat("watercolor-cold", "height").std() > 4 * stat("watercolor-hot", "height").std()
    # thin papers show their formation (Kubelka-Munk over the backing)
    assert stat("xuan", "albedo").std() > 2 * stat("watercolor-hot", "albedo").std()


@pytest.mark.slow
def test_a4_blank_sheet_speed():
    with Sim(210, 297, dpi=400, seed=1) as s:
        s.set_paper(paper("copy-80"))
        t0 = time.time()
        s.render()
        assert time.time() - t0 < 10.0
