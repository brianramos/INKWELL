"""NIB language semantics (Team A): expressions and units, macros and hygiene,
includes, repeat, groups, paths and arcs, the timeline, and validator warnings."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib, units  # noqa: E402
from inkwell.nib import svgpath  # noqa: E402

HEAD = "nib 0\npage size=(100mm, 60mm) seed=3\nink k = india\ntool g = nikko-g\ndip g k\n"


def strokes(doc):
    return [e for e in doc["events"] if e["op"] == "stroke"]


def first_key(src):
    return strokes(nib.loads(HEAD + src))[0]["keys"][0]


# ------------------------------------------------------------- units and expressions
@pytest.mark.parametrize("expr,x", [
    ("10", 10), ("1cm", 10), ("1in", 25.4), ("72pt", 25.4), ("500um", 0.5), ("500µm", 0.5),
    ("(1cm + 4mm)", 14), ("(4mm + 1cm)", 14), ("(2 * 3mm)", 6), ("(3mm * 2)", 6), ("(9mm / 3)", 3),
    ("(10mm - 2.5mm)", 7.5), ("-(-3mm)", 3), ("(1in / 1mm)", 25.4), ("(2 + 3 * 4)", 14),
    ("((2 + 3) * 4)", 20), ("(10 * cos(60deg))", 5), ("(10 * sin(30))", 5), ("(10 * cos(1turn))", 10),
    ("hypot(3mm, 4mm)", 5), ("max(1mm, 0.5cm)", 5), ("min(3, 4)", 3), ("abs(-7mm)", 7),
    ("round(7.4mm, 2mm)", 8), ("clamp(15mm, 0, 12mm)", 12), ("lerp(10mm, 20mm, 25%)", 12.5),
    ("(atan2(1, 1) / 1deg)", 45), ("sqrt(16)", 4), ("floor(2.7)", 2), ("ceil(2.1)", 3), ("mod(7, 3)", 1),
])
def test_expressions_and_units(expr, x):
    k = first_key(f"stroke {{ @0 x={expr} y=5  @0.2 x=50 y=5 }}")
    assert k["x"] == pytest.approx(x)


@pytest.mark.parametrize("q,kind,base", [
    ("2N", "force", 2), ("200gf", "force", 1.96133), ("500mN", "force", 0.5),
    ("1rad", "angle", 57.29578), ("0.25turn", "angle", 90), ("2Pa*s", "viscosity", 2000), ("3cP", "viscosity", 3),
    ("72dyn/cm", "tension", 72), ("1mL", "volume", 1000), ("2nL", "volume", 0.002), ("1m/s", "speed", 1000),
    ("50kPa", "pressure", 0.05), ("1bar", "pressure", 0.1), ("1N/m", "stiffness", 0.001), ("2mm/s", "rate", 2000),
    ("80g/m2", "weight", 80), ("1000kg/m3", "density", 1), ("50%", "ratio", 0.5), ("90min", "time", 5400),
    ("8um/s^0.5", "sorptivity", 8),
])
def test_unit_table(q, kind, base):
    assert units.convert(q, kind) == pytest.approx(base, rel=1e-5)


def test_units_reject_wrong_kind_with_alternatives():
    with pytest.raises(units.UnitError, match="is a length unit, not a viscosity unit"):
        units.convert("3mm", "viscosity")
    assert units.suggest("Mpa") == ["MPa"] and "s" in units.suggest("sec")


def test_parameter_units_convert_to_base():
    doc = nib.loads("nib 0\nink k = india { viscosity=0.02Pa*s surface_tension=0.05N/m }\n"
                    "tool g = nikko-g { stiffness=1200N/m tine_length=0.5cm }\n")
    assert doc["inks"]["k"]["params"]["viscosity"] == pytest.approx(20)
    assert doc["inks"]["k"]["params"]["surface_tension"] == pytest.approx(50)
    assert doc["tools"]["g"]["params"]["stiffness"] == pytest.approx(1.2)
    assert doc["tools"]["g"]["params"]["tine_length"] == pytest.approx(5)


def test_sign_rule_lists_vs_subtraction():
    doc = nib.loads(HEAD + "stroke cols=(t, x, y) rows=[0 10 -5  0.2 20 -6] { }\nlet a = 5mm\n"
                    "stroke { @0 x=($a-2mm) y=(10 - 4) @0.2 x=($a - 2mm) y=(10-4) }")
    s0, s1 = strokes(doc)
    assert [k["y"] for k in s0["keys"]] == [-5, -6]
    assert s1["keys"][0]["x"] == 3 and s1["keys"][0]["y"] == 6 and s1["keys"][1]["y"] == 6


def test_builtin_variables_and_rand_is_deterministic():
    src = HEAD + "wait 2s\nlet t = $now\nstroke { @0 x=($page_w / 2) y=rand(0mm, 10mm) @0.2 x=(10 * $pi) y=5 }"
    a, b = nib.loads(src), nib.loads(src)
    k = strokes(a)[0]["keys"]
    assert k[0]["x"] == 50 and k[1]["x"] == pytest.approx(10 * math.pi, abs=1e-6)
    assert 0 <= k[0]["y"] <= 10 and k[0]["y"] == strokes(b)[0]["keys"][0]["y"]
    other = nib.loads(src.replace("seed=3", "seed=4"))
    assert strokes(other)[0]["keys"][0]["y"] != k[0]["y"]


# ------------------------------------------------------------- macros, scopes, repeat
def test_macro_hygiene_locals_do_not_leak():
    src = HEAD + """
let x0 = 5mm
macro m(a, b=2mm) { let tmp = ($a + $b)  stroke { @0 x=$tmp y=$x0  @0.2 x=($tmp + 10mm) y=$x0 } }
call m(10)
stroke { @0 x=$tmp y=1 @0.2 x=2 y=2 }
"""
    with pytest.raises(nib.NibError, match=r"undefined variable \$tmp"):
        nib.loads(src)
    with pytest.raises(nib.NibError, match=r"undefined variable \$a"):
        nib.loads(HEAD + "macro m(a) { wait 1s }\ncall m(1)\nwait $a")


def test_macro_lexical_scope_and_args():
    doc = nib.loads(HEAD + """
let y = 7mm
macro line(x, len=10mm) { stroke { @0 x=$x y=$y @0.2 x=($x + $len) y=$y } }
group { let y = 99mm  call line(1) }
call line(x=2, len=5mm)
""")
    a, b = strokes(doc)
    assert a["keys"][0]["y"] == 7, "macro bodies see the variables of their definition, not the caller's"
    assert b["keys"][0]["x"] == 2 and b["keys"][1]["x"] == 7


def test_macro_defaults_and_recursion_limit():
    with pytest.raises(nib.NibError, match="recursion deeper"):
        nib.loads(HEAD + "macro r(n) { call r($n) }\ncall r(1)")


def test_repeat_and_nested_scopes():
    doc = nib.loads(HEAD + "repeat 4 as i { let yy = (10mm + $i * 2mm)  stroke { @0 x=5 y=$yy @0.2 x=20 y=$yy } }")
    assert [s["keys"][0]["y"] for s in strokes(doc)] == [10, 12, 14, 16]
    doc = nib.loads(HEAD + "repeat 2 as i { repeat 3 as j { stroke { @0 x=($i * 10) y=$j @0.1 x=1 y=1 } } }")
    assert [(s["keys"][0]["x"], s["keys"][0]["y"]) for s in strokes(doc)] == \
        [(0, 0), (0, 1), (0, 2), (10, 0), (10, 1), (10, 2)]
    with pytest.raises(nib.NibError, match="outside 0..100000"):
        nib.loads(HEAD + "repeat 1e9 { wait 1s }")


def test_group_transform_order_and_tilt_preserved():
    doc = nib.loads(HEAD + 'group transform="translate(40, 10) rotate(90) scale(2)" '
                           '{ stroke { @0 x=1 y=0 tilt=50deg @0.2 x=2 y=0 } }\n'
                           'group transform=[translate(1cm, 0)] { group transform="rotate(90, 5, 5)" '
                           '{ stroke { @0 x=5 y=0 @0.2 x=5 y=5 } } }')
    a, b = strokes(doc)
    assert (a["keys"][0]["x"], a["keys"][0]["y"]) == pytest.approx((40, 12))
    assert a["keys"][0]["tilt"] == 50 and a["keys"][0]["azimuth"] == 30
    assert (b["keys"][0]["x"], b["keys"][0]["y"]) == pytest.approx((20, 5))


# ------------------------------------------------------------- includes
def test_include_search_path_and_cycles(tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "shared.nib").write_text("let w = 3mm\nmacro dash(x) { stroke { @0 x=$x y=1 @0.2 x=($x + $w) y=1 } }\n")
    (tmp_path / "a" / "local.nib").write_text('include "shared.nib"\n')
    main = tmp_path / "a" / "main.nib"
    main.write_text(HEAD + 'include "local.nib"\ncall dash(10)\n')
    monkeypatch.setenv("INKWELL_PATH", str(tmp_path / "lib"))
    doc = nib.load(main)
    assert strokes(doc)[0]["keys"][1]["x"] == 13
    (tmp_path / "a" / "x.nib").write_text('include "y.nib"\n')
    (tmp_path / "a" / "y.nib").write_text('include "x.nib"\n')
    main.write_text(HEAD + 'include "x.nib"\n')
    with pytest.raises(nib.NibError, match=r"recursive include: main.nib -> x.nib -> y.nib -> x.nib"):
        nib.load(main)


def test_stdlib_includes():
    doc = nib.loads("nib 0\npage size=(60mm, 40mm)\ninclude \"std/racks.nib\"\ninclude \"std/marks.nib\"\n"
                    "dip maru-pen black\ncall hatch(5, 5, 20mm, n=5)\ncall crosshatch(30, 5, 10mm, n=3)\n"
                    "call stipple(5, 25, 20mm, 10mm, n=6)\ncall dot(50, 30)\ncall tick(40, 30)\n")
    assert len(strokes(doc)) == 5 + 6 + 6 + 1 + 1
    assert "warnings" not in doc
    for name in ("g-pen", "maru-pen", "round", "liner", "tech"):
        assert name in doc["tools"]


def test_same_definition_twice_is_idempotent_but_conflict_is_error():
    nib.loads("nib 0\ntool g = nikko-g\ntool g = nikko-g\n")
    with pytest.raises(nib.NibError, match="already defined"):
        nib.loads("nib 0\ntool g = nikko-g\ntool g = zebra-g\n")


def test_definitions_derive_from_earlier_objects():
    doc = nib.loads("nib 0\nink a = india { viscosity=20 }\nink b = a { tack=0.9 }\ntool t = nikko-g { stiffness=2 }\n"
                    "tool u = t { catch=0.1 }\ntool v { type=brush length=20 }\n")
    assert doc["inks"]["b"]["base"] == "india" and doc["inks"]["b"]["params"]["viscosity"] == 20
    assert doc["tools"]["u"]["params"]["stiffness"] == 2 and doc["tools"]["u"]["type"] == "pointed-nib"
    assert doc["tools"]["v"]["type"] == "brush" and doc["tools"]["v"]["params"]["length"] == 20


# ------------------------------------------------------------- strokes and paths
def test_channel_defaults_and_holding():
    doc = nib.loads(HEAD + "hand tilt=50deg az=20deg F=0.3N\nstroke rot=5deg { @0 x=1 y=1  @0.1 x=2 y=2 F=0.6 tilt=30  "
                           "@0.2 x=3 y=3 z=0.5 }")
    k = strokes(doc)[0]["keys"]
    assert (k[0]["tilt"], k[0]["azimuth"], k[0]["F"], k[0]["rotation"]) == (50, 20, 0.3, 5)
    assert (k[1]["F"], k[1]["tilt"]) == (0.6, 30)
    assert (k[2]["tilt"], k[2]["z"], k[2]["F"]) == (30, 0.5, -1.0), "z without F means 'use z' (F=-1)"


def test_table_form_equals_keyframe_form():
    a = nib.loads(HEAD + "stroke cols=(t, x, y, F) rows=[0 10 10 0.1  0.2 30 12 0.8  0.4 50 10 0.05] { }")
    b = nib.loads(HEAD + "stroke { @0 x=10 y=10 F=0.1  @0.2 x=30 y=12 F=0.8  @0.4 x=50 y=10 F=0.05 }")
    assert a["events"] == b["events"]


def test_bezier_handles_are_explicit_and_exact():
    doc = nib.loads(HEAD + "stroke interp=bezier { @0 x=0 y=0  @0.5 x=10 y=0 c1=(0, 10) c2=(10, 10)  @1 x=20 y=0 }")
    k = strokes(doc)[0]["keys"]
    assert "c1" not in k[0] and k[1]["c1"] == [0, 10] and k[1]["c2"] == [10, 10]
    assert "c1" in k[2] and "c2" in k[2], "missing handles are filled with the catmull equivalents"
    from inkwell.nib.interp import evaluate
    v = evaluate(strokes(doc)[0], [0.25])
    assert v["x"][0] == pytest.approx(5) and v["y"][0] == pytest.approx(7.5)   # cubic midpoint


def test_path_timing_speed_and_duration():
    doc = nib.loads(HEAD + 'path "M 10 10 L 70 10" speed=60mm/s\npath "M 10 20 L 70 20" duration=0.5s\n'
                           'path "M 10 30 L 70 30" speed=ease duration=2s\nhand speed=120mm/s\npath "M 10 40 h 60"')
    s = strokes(doc)
    assert s[0]["keys"][-1]["t"] == pytest.approx(1.0, abs=1e-3)
    assert s[1]["keys"][-1]["t"] == pytest.approx(0.5, abs=1e-3)
    assert s[2]["keys"][-1]["t"] == pytest.approx(2.0, abs=1e-3)
    assert s[3]["keys"][-1]["t"] == pytest.approx(0.5, abs=1e-3)
    kk = s[2]["keys"]                     # ease: slow ends, fast middle
    mid = len(kk) // 2
    assert (kk[mid + 1]["t"] - kk[mid]["t"]) < (kk[1]["t"] - kk[0]["t"])


def test_path_profiles():
    doc = nib.loads(HEAD + 'path "M 10 10 L 50 10" duration=1s F=[0:0 0.5:1 1:0] tilt=linear(30deg, 60deg) '
                           'rot=const(5deg)\npath "M 10 20 L 50 20" duration=1s F=taper(0.25, 0.25, 0.8, 0.1)')
    a, b = strokes(doc)
    F = [k["F"] for k in a["keys"]]
    assert F[0] == 0 and max(F) == pytest.approx(1, abs=0.02) and F[-1] == 0
    assert a["keys"][0]["tilt"] == 30 and a["keys"][-1]["tilt"] == 60 and a["keys"][5]["rotation"] == 5
    Fb = [k["F"] for k in b["keys"]]
    assert Fb[0] == pytest.approx(0.1) and max(Fb) == pytest.approx(0.8) and Fb[-1] == pytest.approx(0.1)


def test_true_elliptical_arcs():
    pts = np.array(svgpath.sample("M 10 0 A 10 10 0 0 1 -10 0"))
    r = np.hypot(pts[:, 0], pts[:, 1])
    assert np.allclose(r, 10, atol=1e-9) and pts[:, 1].max() == pytest.approx(10, abs=0.01)
    pts = np.array(svgpath.sample("M 10 0 A 10 10 0 1 0 -10 0"))       # large arc, other side
    assert pts[:, 1].min() == pytest.approx(-10, abs=0.01)
    pts = np.array(svgpath.sample("M 0 0 A 1 1 0 0 1 20 0"))            # radius scaled up (F.6.6)
    assert np.hypot(pts[:, 0] - 10, pts[:, 1]).max() == pytest.approx(10, abs=1e-6)
    pts = np.array(svgpath.sample("M 20 10 A 20 10 30 0 1 0 20"))       # rotated ellipse lands on its end
    assert tuple(pts[-1]) == (0, 20)
    a = svgpath.sample("M0,0a5,5 0 0110,0")                             # packed flags
    assert a[-1] == (10, 0) and min(p[1] for p in a) == pytest.approx(-5, abs=0.01)


def test_path_corners_become_keys():
    doc = nib.loads(HEAD + 'path "M 10 10 L 30.2 10 L 30.2 30.3" duration=1s')
    xs = [(k["x"], k["y"]) for k in strokes(doc)[0]["keys"]]
    assert (30.2, 10) in xs, "the corner is a keyframe so catmull does not round it off"


def test_desk_frame_and_paper_rotation():
    doc = nib.loads(HEAD + "rotate-paper 90deg about=(50, 30)\n"
                           "stroke frame=desk { @0 x=60 y=30 az=30deg @0.2 x=70 y=30 }\n"
                           "stroke { @0 x=60 y=30 @0.2 x=70 y=30 }")
    a, b = strokes(doc)
    assert (a["keys"][0]["x"], a["keys"][0]["y"]) == pytest.approx((50, 20))
    assert a["keys"][0]["azimuth"] == pytest.approx(-60), "azimuth is a desk quantity: paper az = desk az - rotation"
    assert (b["keys"][0]["x"], b["keys"][0]["y"]) == (60, 30)
    rot = [e for e in doc["events"] if e["op"] == "rotate-paper"][0]
    assert rot["total"] == 90 and rot["about"] == [50, 30]


# ------------------------------------------------------------- timeline
def test_timeline_semantics():
    doc = nib.loads("nib 0\nink k = india\ntool g = nikko-g\ntool f = fineliner-03\nhand lift=0.2s travel=0.5s\n"
                    "dip g k dwell=0.4s\nstroke { @0 x=1 y=1 @0.3 x=5 y=1 }\nwait 2s\nat 10s\n"
                    "blot rect=(0, 0, 10, 10) dwell=1s\nrefill f k at=20s\nwipe f amount=0.2\nseed 9\n"
                    "rotate-paper 15deg\nstroke tool=f gap=1s { @0 x=1 y=1 @0.3 x=5 y=1 }\n"
                    "stroke tool=f at=40s { @0 x=1 y=1 @0.3 x=5 y=1 }\nwait 1s at=50s\n")
    ev = [(e["op"], e["t"]) for e in doc["events"]]
    assert ev == [("dip", 0.5), ("stroke", 1.1), ("wait", 1.4), ("wait", 3.4), ("blot", 10.5),
                  ("refill", 20.0), ("wipe", 21.0), ("seed", 21.0), ("rotate-paper", 21.0), ("stroke", 23.0),
                  ("stroke", 40.0), ("wait", 50.0)]
    assert doc["duration"] == 51.0
    assert [e["dt"] for e in doc["events"] if e["op"] == "wait"] == [2.0, pytest.approx(6.6), 1.0]


# ------------------------------------------------------------- validator warnings
@pytest.mark.parametrize("src,needle", [
    ("stroke { @0 x=1 y=1 F=7N @0.2 x=2 y=2 }", "very heavy"),
    ("stroke { @0 x=1 y=1 @0.01 x=40 y=2 }", "faster than a hand"),
    ("stroke { @0 x=1 y=1 tilt=87deg @0.2 x=2 y=2 }", "almost lying"),
    ("stroke { @0 x=-5 y=1 @0.2 x=2 y=2 }", "outside the sheet"),
    ("tool h = nikko-g\nstroke tool=h { @0 x=1 y=1 @0.2 x=2 y=2 }", "never dipped or refilled"),
    ("ink p = ballpoint-paste\ndip g p", "too thick"),
    ("tool b = bic-medium\nrefill b k", "needs a paste ink"),
    ("tool f = fineliner-03\ndip f k", "is not dipped: use 'refill f k'"),
    ("wait 200s\nstroke { @0 x=1 y=1 @0.2 x=2 y=2 }", "probably dry"),
    ("wipe g amount=1\nstroke { @0 x=1 y=1 @0.2 x=2 y=2 }", "wiped clean"),
    ("ink j = sumi\nstroke ink=j { @0 x=1 y=1 @0.2 x=2 y=2 }", "holds k"),
    ("stroke interp=bezier { @0 x=1 y=1 c1=(3, 3) @0.2 x=2 y=2 }", None),
    ("stroke { @0 x=1 y=1 @0.2 x=2 y=2 c1=(1, 1) }", "ignored unless interp=bezier"),
])
def test_warnings(src, needle):
    doc = nib.loads(HEAD + src, "w.nib")
    ws = doc.get("warnings", [])
    if needle is None:
        assert not ws
    else:
        assert any(needle in w for w in ws), ws
        assert all(w.startswith("w.nib:") for w in ws), "warnings carry file:line:col"


def test_clean_file_has_no_warnings():
    doc = nib.loads(HEAD + "stroke { @0 x=10 y=10 F=0.1 @0.2 x=30 y=12 F=0.8 @0.4 x=50 y=10 F=0.05 }")
    assert "warnings" not in doc
