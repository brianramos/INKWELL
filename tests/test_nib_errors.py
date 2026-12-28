"""NIB error-message quality (Team A): every error has file:line:col, an excerpt
with a caret, and a hint an LLM can act on; all errors of a file are reported."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib  # noqa: E402

HEAD = "nib 0\npage size=(60mm, 40mm)\nink k = india\ntool g = nikko-g\ndip g k\n"


def err(src, file="t.nib"):
    with pytest.raises(nib.NibError) as e:
        nib.loads(src, file)
    return e.value


@pytest.mark.parametrize("src,line,col,needles", [
    # keywords, names, parameters, presets: did-you-mean
    (HEAD + "strok { @0 x=1 y=1 @1 x=2 y=2 }", 6, 1, ["unknown statement 'strok'", "did you mean stroke"]),
    ("nib 0\ntool t = nikko-g { stifness=1 }", 2, 20, ["did you mean stiffness", "pointed-nib"]),
    ("nib 0\ntool t = nikko-gg", 2, 10, ["unknown base 'nikko-gg'", "did you mean nikko-g"]),
    ("nib 0\npaper p = bristol-velum", 2, 11, ["did you mean bristol-vellum"]),
    ("nib 0\nink k = indya", 2, 9, ["did you mean india"]),
    (HEAD + "stroke tool=gg { @0 x=1 y=1 @1 x=2 y=2 }", 6, 8, ["undefined tool 'gg'", "did you mean g"]),
    (HEAD + "dip g kk", 6, 7, ["undefined ink 'kk'", "did you mean k"]),
    (HEAD + "dip k g", 6, 5, ["'k' is an ink, not a tool", "TOOL first"]),
    # units
    ("nib 0\nink k = india { viscosity=3mm }", 2, 27, ["not a viscosity unit", "mPa*s"]),
    (HEAD + "wait 2sec", 6, 6, ["unknown unit 'sec'", "did you mean s"]),
    (HEAD + "let a = 3mm*2", 6, 9, ["unknown unit 'mm*2'", "3mm * 2"]),
    (HEAD + "let a = 3mm + 2s", 6, 9, ["cannot add 3mm and 2s"]),
    # values and ranges
    ("nib 0\ntool t = nikko-g { stiffness=500 }", 2, 30, ["outside", "0.05..20"]),
    ("nib 0\nink k = india { binder=shelac }", 2, 24, ["not one of", "did you mean shellac"]),
    (HEAD + "stroke { @0 x=1 y=1 F=-2  @1 x=2 y=2 }", 6, 21, ["negative", "F=-1 means"]),
    (HEAD + "stroke { @0 x=1 y=1 tilt=95deg  @1 x=2 y=2 }", 6, 21, ["tilt=95", "outside 0..90"]),
    (HEAD + "stroke { @0 x=1 y=1  @0.5 x=2 y=2  @0.4 x=3 y=3 }", 6, 36, ["must increase", "@0.4 comes after @0.5"]),
    (HEAD + "stroke { @0 x=1 y=1 pres=2 @1 x=2 y=2 }", 6, 21, ["unknown keyframe channel 'pres'"]),
    (HEAD + "stroke { @0 x=1 y=1 }", 6, 1, ["two keyframes"]),
    # syntax
    (HEAD + "wait 1s 2s", 6, 9, ["at most 1 value", "wait DURATION"]),
    (HEAD + "tool h nikko-g", 6, 8, ["expected '='", "tool h = nikko-g"]),
    (HEAD + "x=3", 6, 1, ["unknown dip property 'x'", "continues the 'dip' statement of line 5"]),
    ("nib 0\nx=3", 2, 1, ["unknown nib property 'x'", "continues the 'nib' statement"]),
    ("nib 0\nwait 1s;\nx=3", 3, 1, ["property 'x=' outside a statement"]),
    (HEAD + "stroke { 0.5 x=1 y=2 }", 6, 10, ["key times need '@'", "@0.5"]),
    (HEAD + "let v = (3 -2)", 6, 12, ["put a space after the minus"]),
    (HEAD + "path 'M 0 0 L 1 1'", 6, 6, ["unexpected character", "double quotes"]),
    (HEAD + 'path "M 0 0 L 10 10 M 20 20 L 30 30"', 6, 21, ["only one M", "one continuous pen-down"]),
    (HEAD + 'path "M 0 0 X 10 10"', 6, 13, ["unexpected 'X' in path data"]),
    (HEAD + "macro m($a) { }", 6, 9, ["macro parameters are plain names"]),
    (HEAD + "call nope(1)", 6, 6, ["undefined macro 'nope'"]),
    (HEAD + "macro m(a) { }\ncall m(1, 2)", 7, 11, ["takes 1 argument"]),
    (HEAD + "stroke { @0 x=$w y=1 @1 x=2 y=2 }", 6, 15, ["undefined variable $w"]),
    (HEAD + "let width = 3\nstroke { @0 x=$widht y=1 @1 x=2 y=2 }", 7, 15, ["did you mean width"]),
    (HEAD + 'include "missing.nib"', 6, 9, ["cannot find 'missing.nib'", "searched"]),
    (HEAD + "at 0.1s", 6, 4, ["before the current clock"]),
    (HEAD + "stroke at=0.2 { @0 x=1 y=1 @1 x=2 y=2 }", 6, 8, ["before the current clock"]),
    ("page size=A4", 1, 1, ["header 'nib 0'"]),
    ("nib 1", 1, 5, ["unsupported NIB version 1"]),
    ("nib 0\npage size=A9", 2, 11, ["unknown page size 'A9'", "(w, h)"]),
    (HEAD + "page size=A4", 6, 1, ["page must come before the first event"]),
    (HEAD + "stroke interp=catmul { @0 x=1 y=1 @1 x=2 y=2 }", 6, 15, ["did you mean catmull"]),
    (HEAD + "stroke interp={F=bezier} { @0 x=1 y=1 @1 x=2 y=2 }", 6, 18, ["bezier interpolation is for xy only"]),
    (HEAD + "tool stroke = nikko-g", 6, 6, ["reserved keyword"]),
])
def test_error_location_and_message(src, line, col, needles):
    e = err(src)
    d = e.errors[0]
    text = str(e)
    for n in needles:
        assert n in text, f"{n!r} not in:\n{text}"
    assert (d.line, d.col) == (line, col), f"got {d.line}:{d.col}, want {line}:{col}\n{text}"
    assert f"t.nib:{line}:{col}: error:" in text
    assert "^" in text, "every located error shows a caret under the source line"


def test_every_error_has_hint_or_suggestion():
    cases = [HEAD + "strok { }", "nib 0\ntool t = nikko-g { stifness=1 }", HEAD + "wait 2sec",
             HEAD + "dip k g", HEAD + "call nope(1)", HEAD + "stroke { @0 x=1 y=1 }"]
    for src in cases:
        e = err(src)
        assert "hint:" in str(e) or "did you mean" in str(e), str(e)


def test_reports_all_errors_not_just_first():
    src = HEAD + "\n".join([
        "tool a = nikko-g { stifness=1 }",       # 6
        "ink b = india { viscosity=3mm }",       # 7
        "strok { }",                             # 8  (syntax: reported in the parse pass)
    ])
    e = err(src)
    assert len(e.errors) == 1 and e.errors[0].line == 8   # syntax errors first, then the rest
    src = HEAD + "\n".join([
        "tool a = nikko-g { stifness=1 }",       # 6
        "ink b = india { viscosity=3mm }",       # 7
        "dip zz k",                              # 8
        "wait -3s",                              # 9
        "stroke tool=nope { @0 x=1 y=1 @1 x=2 y=2 }",  # 10
    ])
    e = err(src)
    assert [d.line for d in e.errors] == [6, 7, 8, 9, 10], str(e)
    assert f"{len(e.errors)} errors" in str(e)


def test_many_syntax_errors_capped_at_20():
    src = "nib 0\n" + "\n".join(f"strok{i} {{ }}" for i in range(40))
    e = err(src)
    assert len(e.errors) == 20


def test_no_cascade_from_failed_definition():
    # the broken tool must not produce a second 'undefined tool' error at the dip and stroke
    src = "nib 0\nink k = india\ntool g = nikko-g { stifness=1 }\ndip g k\nstroke tool=g { @0 x=1 y=1 @1 x=2 y=2 }"
    e = err(src)
    assert len(e.errors) == 1 and "stifness" in e.msg


def test_error_inside_macro_names_the_call_site():
    src = HEAD + "macro m(a) {\n  stroke { @0 x=$a y=1 F=99 @1 x=2 y=2 }\n}\ncall m(3)\n"
    e = err(src, "page.nib")
    d = e.errors[0]
    assert d.line == 7 and "beyond any hand" in d.msg
    assert any("in macro m, called at page.nib:9:1" in n for n in d.notes), d.notes


def test_error_inside_include_names_the_file(tmp_path):
    (tmp_path / "lib.nib").write_text("nib 0\ntool t = nikko-g { stifness=2 }\n")
    main = tmp_path / "main.nib"
    main.write_text('nib 0\ninclude "lib.nib"\n')
    with pytest.raises(nib.NibError) as e:
        nib.load(main)
    d = e.value.errors[0]
    assert d.file.endswith("lib.nib") and d.line == 2
    assert any("included from" in n and "main.nib:2" in n for n in d.notes)


def test_lexical_errors_collected():
    e = err("nib 0\nwait 2s ! \nwait 3s ?\n")
    assert [(d.line, d.col) for d in e.errors] == [(2, 9), (3, 9)]


def test_unicode_minus_hint():
    e = err("nib 0\nlet a = \u22123mm\n")
    assert "ASCII '-'" in str(e)


def test_unterminated_blocks_point_at_opening_brace():
    e = err(HEAD + "group {\n  wait 1s\n")
    assert e.errors[0].line == 6 and "never closes" in str(e)
    e = err(HEAD + "stroke {\n @0 x=1 y=1\n @1 x=2 y=2\nwait 1s\n")
    assert e.errors[0].line == 6 and "missing '}'" in str(e)


def test_check_never_raises():
    doc, errors, warnings = nib.check("nib 0\nstrok\n")
    assert doc is None and errors and errors[0].line == 2
    doc, errors, warnings = nib.check(HEAD + "stroke { @0 x=1 y=1 F=7 @1 x=2 y=2 }")
    assert doc is not None and not errors and any("very heavy" in w for w in warnings)
