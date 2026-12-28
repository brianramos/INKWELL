"""Core end-to-end tests. OWNER: core. These must never break."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib, schema  # noqa: E402
from inkwell.render import build  # noqa: E402
from inkwell.sim import Sim  # noqa: E402
from inkwell.nib.interp import sample_stroke  # noqa: E402

MINI = """nib 0
page size=(30mm, 20mm) dpi=300 seed=3
paper p = copy-80
ink k = india
tool t = rapido-035
dip t k
stroke { @0 x=5 y=10 F=0.5  @0.3 x=25 y=10 F=0.5 }
"""


def test_cli_hello(tmp_path):
    out = tmp_path / "hello.png"
    r = subprocess.run([sys.executable, "-m", "inkwell", "render", str(ROOT / "examples/hello.nib"),
                        "-o", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    from PIL import Image
    im = np.asarray(Image.open(out).convert("L"))
    assert im.shape == (788, 1418)
    assert im.min() < 90, "strokes should be dark"
    assert np.median(im) > 200, "paper should be light"


def test_mini_ink_lands_where_drawn():
    doc = nib.loads(MINI)
    s = build(doc)
    img = s.render(gray=True)
    y = int(10 / s.px_mm)
    assert img[y, int(15 / s.px_mm)] < 120          # on the line
    assert img[int(3 / s.px_mm), int(15 / s.px_mm)] > 200   # off the line
    assert s.field("film").sum() >= 0
    assert (s.field("dep_pig") + s.field("stain") + s.field("film_pig")).max() > 0.1


def test_canonical_json_roundtrip():
    doc = nib.loads(MINI)
    doc2 = nib.from_json(nib.dumps_json(doc))
    assert json.loads(nib.dumps_json(doc2)) == json.loads(nib.dumps_json(doc))
    st = [e for e in doc["events"] if e["op"] == "stroke"][0]
    assert set(st["keys"][0]) >= {"t", "x", "y", "z", "F", "tilt", "azimuth", "rotation"}


def test_sampling_density():
    doc = nib.loads(MINI)
    st = [e for e in doc["events"] if e["op"] == "stroke"][0]
    px = 25.4 / 300
    a = sample_stroke(st, px)
    step = np.hypot(np.diff(a[:, 1]), np.diff(a[:, 2])) / px
    assert step.max() <= 0.31
    assert np.all(np.diff(a[:, 0]) > 0)


def test_all_tool_types_registered_and_draw():
    types = schema.tool_types()
    with Sim(20, 10, dpi=200) as s:
        s.set_paper(schema.resolve(*schema.paper_schema(), "copy-80", {}))
        k = s.define_ink("k", schema.resolve(*schema.ink_schema(), "india", {}))
        for name, T in types.items():
            vals = schema.resolve(T.params, T.presets, T.default_preset, {}, name)
            t = s.tool(name, vals)
            s.load(t, k)
            smp = np.zeros((50, 13))
            smp[:, 0] = s.time + np.linspace(0.01, 0.2, 50)
            smp[:, 1] = np.linspace(3, 17, 50)
            smp[:, 2] = 5
            smp[:, 4] = 0.5
            smp[:, 5] = np.radians(40)
            st = s.stroke(t, smp)
            assert st.nsamples == 50, name


def test_presets_resolve():
    P, pr = schema.paper_schema()
    assert len(pr) >= 8
    for name in pr:
        schema.resolve(P, pr, name, {}, "paper")
    P, pr = schema.ink_schema()
    for name in ("india", "sumi", "iron-gall", "ballpoint-paste", "gel", "fineliner-pigment", "alcohol-marker"):
        schema.resolve(P, pr, name, {}, "ink")


@pytest.mark.parametrize("bad,needle", [
    ("page size=A4", "header"),
    ("nib 0\nstroke { @0 x=1 y=1 }", "two keyframes"),
    ("nib 0\ntool t = nikko-g { stifness=1 }", "did you mean stiffness"),
    ("nib 0\nink k = india { viscosity=3mm }", "not a viscosity unit"),
])
def test_errors_are_helpful(bad, needle):
    with pytest.raises(nib.NibError) as e:
        nib.loads(bad)
    assert needle in str(e.value)
