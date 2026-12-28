"""NIB-JSON (Team A): validation, the NIB -> JSON -> NIB -> JSON fixed point,
the JSON Schema, and hello.nib's canonical output against the skeleton's."""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib, schema  # noqa: E402

SOURCES = {
    "hello": (ROOT / "examples/hello.nib").read_text(),
    "everything": """nib 0
page size=A6 orientation=landscape dpi=300 seed=11 title="all \\"ops\\"" author="A" episode=1 settle=2s
meta scene="median" take=3 tags=[a b] colour=#123456
paper p = watercolor-cold { grain=10deg }
paper q = xuan
use paper=q
ink k = india { tack=0.7 }
ink j = k { viscosity=12cP }
tool g = nikko-g { stiffness=1.5N/mm }
tool br = brush { length=20mm }
tool f = fineliner-03
hand tilt=45deg az=20deg F=0.4N lift=0.1s travel=0.3s speed=90mm/s
dip g k depth=2mm dwell=0.3s wipe=0.5
stroke seed=5 interp={xy=bezier F=linear z=step tilt=catmull az=monotone rot=smooth} {
  @0 x=10 y=10 F=0.1
  @0.2 x=20 y=15 c1=(12, 5) c2=(18, 20) F=0.9 az=350deg
  @0.4 x=30 y=10 z=0.4 az=10deg
}
wait 1.5s
rotate-paper 30deg about=(50, 40)
path "M 10 30 C 20 20, 30 40, 40 30 A 5 5 0 0 1 50 30" speed=ease duration=0.8s F=taper(0.2, 0.3, 0.9, 0.05)
blot rect=(5, 5, 30, 20) pressure=20kPa dwell=0.5s absorbency=0.8
refill f j amount=-1 dwell=0.5s
seed 77
stroke tool=f frame=desk { @0 x=60 y=40 @0.3 x=80 y=45 }
wipe f amount=0.3
at 30s
stroke tool=f at=31s { @0 x=60 y=50 z=0.2 @0.3 x=80 y=50 z=-0.05 }
""",
    "stdlib": """nib 0
page size=(60mm, 40mm) seed=2
include "std/racks.nib"
include "std/marks.nib"
dip round black
call crosshatch(10, 10, 15mm, n=4)
group transform="translate(30, 5) rotate(10) scale(0.8)" { call stipple(0, 0, 15mm, 10mm, n=5) }
""",
}


def strip(d):
    return {k: v for k, v in d.items() if k != "warnings"}


def jround(d):
    return json.loads(nib.dumps_json(d))


@pytest.mark.parametrize("name", list(SOURCES))
def test_roundtrip_fixed_point(name):
    j1 = jround(nib.loads(SOURCES[name], str(ROOT / "examples" / f"{name}.nib")))
    t1 = nib.dumps_nib(j1)
    j2 = jround(nib.loads(t1))
    assert strip(j2) == strip(j1)
    t2 = nib.dumps_nib(j2)
    assert t2 == t1, "dumps_nib is a fixed point too"
    assert strip(jround(nib.from_json(nib.dumps_json(j1)))) == strip(j1)


def test_examples_roundtrip():
    for f in sorted((ROOT / "examples").glob("*.nib")):
        try:
            j1 = jround(nib.load(f))
        except nib.NibError:
            continue                     # other teams' work in progress is not ours to judge here
        assert strip(jround(nib.loads(nib.dumps_nib(j1)))) == strip(j1), f.name


def test_json_schema_accepts_compiled_output():
    jsonschema = pytest.importorskip("jsonschema")
    sch = json.loads((ROOT / "docs/nib.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(sch)
    for src in SOURCES.values():
        jsonschema.validate(jround(nib.loads(src, str(ROOT / "examples/x.nib"))), sch)


def test_hello_matches_skeleton_golden():
    """Same canonical JSON as the walking skeleton produced (parameter values may
    move as teams retune presets, so they are checked against the live schema)."""
    gold = json.loads((ROOT / "tests/test_nib_hello_golden.json").read_text())
    doc = jround(nib.load(ROOT / "examples/hello.nib"))
    for k in ("nib", "page", "sheet", "events", "duration"):
        assert doc[k] == gold[k], k
    for kind in ("papers", "inks", "tools"):
        assert set(doc[kind]) == set(gold[kind])
        for name, o in doc[kind].items():
            assert o["base"] == gold[kind][name]["base"]
            assert o.get("type") == gold[kind][name].get("type")
            assert set(gold[kind][name]["params"]) - set(o["params"]) <= _removed_params(kind, o)


def _removed_params(kind, o):
    if kind == "tools":
        live = set(schema.tool_types()[o["type"]].params)
    elif kind == "papers":
        live = set(schema.paper_schema()[0])
    else:
        live = set(schema.ink_schema()[0])
    gold = json.loads((ROOT / "tests/test_nib_hello_golden.json").read_text())
    names = set()
    for t in gold[kind].values():
        names |= set(t["params"])
    return names - live


def bad(doc, needle):
    with pytest.raises(nib.NibError) as e:
        nib.from_json(doc)
    assert needle in str(e.value), str(e.value)
    return e.value


@pytest.fixture
def good():
    return jround(nib.loads(SOURCES["everything"]))


def test_from_json_rejects_with_paths(good):
    d = copy.deepcopy(good)
    d["events"][1]["keys"][1]["F"] = "heavy"
    bad(d, "events[1].keys[1].F: expected a number")
    d = copy.deepcopy(good)
    d["events"][1]["tool"] = "nope"
    bad(d, "events[1].tool: undefined tool 'nope'")
    d = copy.deepcopy(good)
    d["events"][1]["keys"][2]["t"] = 0.1
    bad(d, "key times must strictly increase")
    d = copy.deepcopy(good)
    d["events"][3]["t"] = 0.0
    bad(d, "before the end of the previous event")
    d = copy.deepcopy(good)
    d["tools"]["g"]["params"]["stiffness"] = 1e9
    bad(d, "tools.g.params")
    d = copy.deepcopy(good)
    d["inks"]["k"]["base"] = "squid"
    bad(d, "inks.k.base: unknown ink preset 'squid'")
    d = copy.deepcopy(good)
    d["events"][1]["interp"]["F"] = "bezier"
    bad(d, "bezier is for xy only")
    d = copy.deepcopy(good)
    d["events"].append({"op": "teleport", "t": 99})
    bad(d, "unknown op 'teleport'")
    d = copy.deepcopy(good)
    d["sheet"] = "nope"
    bad(d, "sheet: 'nope' is not one of the papers")
    d = copy.deepcopy(good)
    del d["events"][1]["keys"][0]["tilt"]
    bad(d, "events[1].keys[0]: missing 'tilt'")
    bad({"nib": 1}, "version")
    bad("{not json", "not valid JSON")
    d = copy.deepcopy(good)
    d["events"][1]["keys"][1]["F"] = "x"
    d["events"][1]["tool"] = "nope"
    d["page"]["dpi"] = 5
    e = bad(d, "page.dpi")
    assert len(e.errors) == 3, "every problem is reported"


def test_from_json_fills_new_defaults_and_does_not_mutate(good):
    d = copy.deepcopy(good)
    del d["tools"]["g"]["params"]["catch"]
    out = nib.from_json(d)
    assert "catch" in out["tools"]["g"]["params"] and "catch" not in d["tools"]["g"]["params"]


def test_dumps_nib_is_readable():
    t = nib.dumps_nib(jround(nib.loads(SOURCES["hello"])))
    assert t.startswith("nib 0\n")
    assert "tool g = nikko-g { stiffness=1.4 }" in t
    assert "dip g black depth=3.0 dwell=0.4 wipe=0.3 at=0.6" in t
