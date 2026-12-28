"""Stroke sampling (Team A): every mode, the spacing guarantee, no overshoot for
monotone, exact bezier and analytic derivatives, and the 1e5-key fast path."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell._lib import SAMPLE_COLS  # noqa: E402
from inkwell.nib.interp import MODES, evaluate, sample_stroke  # noqa: E402

C = {c: i for i, c in enumerate(SAMPLE_COLS)}
PX = 25.4 / 400


def stroke(t, x, y, F=None, interp=None, **ch):
    keys = []
    for i in range(len(t)):
        k = {"t": float(t[i]), "x": float(x[i]), "y": float(y[i]), "z": 0.0,
             "F": float(F[i]) if F is not None else 0.5, "tilt": 40.0, "azimuth": 30.0, "rotation": 0.0}
        for c, v in ch.items():
            k[c] = float(v[i])
        keys.append(k)
    return {"op": "stroke", "t": 2.0, "keys": keys, "interp": interp or {}}


def random_stroke(rng, n, mode):
    t = np.concatenate([[0], np.cumsum(rng.uniform(0.005, 0.15, n - 1))])
    x = rng.uniform(0, 60, n)
    y = rng.uniform(0, 40, n)
    F = rng.uniform(0, 1.5, n) * (rng.uniform(size=n) > 0.2)
    return stroke(t, x, y, F, {"xy": mode, "F": "monotone"})


@pytest.mark.parametrize("mode", [m for m in MODES if m != "step"])
def test_sampling_density_property(mode):
    rng = np.random.default_rng(7)
    for trial in range(6):
        ev = random_stroke(rng, int(rng.integers(2, 12)), mode)
        for px in (PX, 25.4 / 150):
            a = sample_stroke(ev, px)
            step = np.hypot(np.diff(a[:, C["x"]]), np.diff(a[:, C["y"]])) / px
            assert step.max() <= 0.3 + 1e-9, (mode, trial, step.max())
            dt = np.diff(a[:, C["t"]])
            assert dt.min() > 0 and dt.max() <= 0.002 + 1e-12
            assert a[0, C["t"]] == 2.0 and a[-1, C["t"]] == pytest.approx(2.0 + ev["keys"][-1]["t"])
            assert a[0, C["flags"]] == 1 and a[-1, C["flags"]] == 2


def test_monotone_never_overshoots():
    rng = np.random.default_rng(3)
    for _ in range(60):
        n = int(rng.integers(3, 12))
        t = np.concatenate([[0], np.cumsum(rng.uniform(0.01, 0.5, n - 1))])
        F = rng.choice([0.0, 0.02, 0.5, 1.0, 3.0], n) * rng.uniform(0.5, 1, n)
        ev = stroke(t, np.linspace(0, 10, n), np.zeros(n), F, {"F": "monotone"})
        v = evaluate(ev, np.linspace(0, t[-1], 4000))["F"]
        assert v.min() >= F.min() - 1e-12 and v.max() <= F.max() + 1e-12
        for i in range(n - 1):            # within each segment: between its two keys
            m = (np.linspace(0, t[-1], 4000) >= t[i]) & (np.linspace(0, t[-1], 4000) <= t[i + 1])
            lo, hi = sorted((F[i], F[i + 1]))
            assert v[m].min() >= lo - 1e-9 and v[m].max() <= hi + 1e-9


def test_catmull_can_overshoot_but_monotone_cannot():
    t, F = [0, 0.1, 0.2, 0.3], [0, 0, 1, 1]
    cat = evaluate(stroke(t, [0, 1, 2, 3], [0] * 4, F, {"F": "catmull"}), np.linspace(0, 0.3, 301))["F"]
    mon = evaluate(stroke(t, [0, 1, 2, 3], [0] * 4, F, {"F": "monotone"}), np.linspace(0, 0.3, 301))["F"]
    assert cat.min() < -1e-3 and mon.min() >= 0


@pytest.mark.parametrize("mode", MODES)
def test_every_mode_passes_through_keys(mode):
    t, x = [0, 0.2, 0.5, 0.6], [0, 10, 12, 30]
    ev = stroke(t, x, [0, 5, -5, 0], interp={"xy": mode} if mode != "step" else {"xy": "linear", "F": "step"},
                F=[0.1, 0.9, 0.4, 0.0])
    v = evaluate(ev, t)
    if mode != "step":
        assert np.allclose(v["x"], x)
    assert np.allclose(v["F"], [0.1, 0.9, 0.4, 0.0])


def test_mode_shapes():
    t, x = [0, 1], [0, 10]
    lin = evaluate(stroke(t, x, [0, 0], interp={"xy": "linear"}), [0.25])["x"][0]
    smo = evaluate(stroke(t, x, [0, 0], interp={"xy": "smooth"}), [0.25])["x"][0]
    stp = evaluate(stroke(t, x, [0, 0], F=[0, 1], interp={"F": "step"}), [0.5, 0.999, 1.0])["F"]
    assert lin == pytest.approx(2.5) and smo == pytest.approx(10 * (3 * 0.0625 - 2 * 0.015625))
    assert list(stp) == [0, 0, 1]


def test_analytic_velocity_and_acceleration():
    t = np.linspace(0, 1, 9)
    x = 20 * np.sin(np.pi * t)
    ev = stroke(t, x, 3 * t, interp={"xy": "catmull"})
    a = sample_stroke(ev, PX)
    ts = a[:, C["t"]]
    fd = np.gradient(a[:, C["x"]], ts)
    inner = slice(5, -5)
    assert np.allclose(a[inner, C["vx"]], fd[inner], atol=0.05 * np.abs(fd).max())
    assert np.allclose(a[:, C["vy"]], 3, atol=0.2)
    fa = np.gradient(a[:, C["vx"]], ts)
    assert np.median(np.abs(a[inner, C["ax"]] - fa[inner])) < 0.05 * np.abs(fa).max()


def test_bezier_exact_cubic():
    ev = {"t": 0, "interp": {"xy": "bezier"}, "keys": [
        {"t": 0, "x": 0, "y": 0, "z": 0, "F": 0.5, "tilt": 40, "azimuth": 30, "rotation": 0},
        {"t": 1, "x": 30, "y": 0, "z": 0, "F": 0.5, "tilt": 40, "azimuth": 30, "rotation": 0,
         "c1": [0, 20], "c2": [30, 20]}]}
    v = evaluate(ev, [0.5])
    assert (v["x"][0], v["y"][0]) == pytest.approx((15, 15))


def test_angles_wrap_the_short_way():
    ev = stroke([0, 1], [0, 10], [0, 0], azimuth=[350, 10], interp={"azimuth": "linear"})
    a = sample_stroke(ev, PX)
    az = np.degrees(a[:, C["azimuth"]])
    assert az[len(az) // 2] == pytest.approx(360, abs=0.5) and np.all(np.abs(np.diff(az)) < 1)


def test_lifted_flag():
    ev = stroke([0, 0.1, 0.2], [0, 5, 10], [0, 0, 0], F=[0.5, -1, -1], z=[0, 0.5, 0.5])
    a = sample_stroke(ev, PX)
    assert (a[-1, C["flags"]].astype(int) & 4) and not (a[0, C["flags"]].astype(int) & 4)


def test_fast_path_1e5_keys():
    rng = np.random.default_rng(1)
    n = 100_000
    t = np.concatenate([[0], np.cumsum(rng.uniform(0.001, 0.004, n - 1))])
    x = np.cumsum(rng.normal(0, 0.05, n)) + 50
    y = np.cumsum(rng.normal(0, 0.05, n)) + 50
    ev = stroke(t, x, y)
    best = 1e9
    for _ in range(1):
        t0 = time.perf_counter()
        a = sample_stroke(ev, PX)
        best = min(best, time.perf_counter() - t0)
    step = np.hypot(np.diff(a[:, 1]), np.diff(a[:, 2])) / PX
    assert step.max() <= 0.3
    assert best < 1.5, f"{best:.2f}s (target 0.5s on an idle core; the CI CPU is shared)"
