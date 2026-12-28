"""Fuzzing the NIB front end (Team A): 1000 mutated files must never crash
Python, never hit the internal-error safety net, and every success must pass
from_json. Deterministic (seeded)."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib  # noqa: E402

CORPUS = [
    """nib 0
page size=(90mm, 50mm) dpi=400 seed=7 title="hello, ink"
paper sheet = bristol-vellum { tone=#f5f1e6 tooth=0.4 grain=90deg }
ink black = india
tool g = nikko-g { stiffness=1.4N/mm }
tool fl = fineliner-03
hand tilt=40deg az=30deg lift=0.2s
dip g black depth=3mm dwell=0.4s wipe=0.3
stroke interp={xy=catmull F=monotone} { @0.00 x=10 y=14 F=0.02N  @0.10 x=22 y=10 F=0.60N  @0.30 x=45 y=16 F=1.20N }
path "M 10 26 C 15 18, 20 34, 25 26" duration=0.3s F=[0:0.05 0.3:1.0 1:0.02]
wait 1.5s
refill fl black
path "M 10 36 h 8" speed=80mm/s F=0.8N
""",
    """nib 0
page size=(60mm, 40mm) seed=4 title="f"
ink k = india { tack=0.5 }
tool g = nikko-g { stiffness=1.2N/mm }
let w = 4mm
macro m(x, y=5mm) { stroke interp={xy=bezier F=linear} { @0 x=$x y=$y F=0.1 @0.2 x=($x + $w) y=$y c1=(1, 2) F=0.8 } }
dip g k
repeat 3 as i { call m(($i * 10mm)) }
group transform="translate(10, 5) rotate(15)" { path "M 0 0 A 5 3 20 0 1 10 0 q 5 5 10 0" speed=ease duration=0.4s F=taper(0.2, 0.2, 0.9, 0.1) }
stroke cols=(t, x, y, F) rows=[0 1 1 0.1  0.1 5 -2 0.6] { }
rotate-paper 20deg about=(30, 20)
blot rect=(0, 0, 20, 10)
at 9s
wait 1s
""",
]
TOKENS = ["nib", "page", "stroke", "path", "@", "{", "}", "(", ")", "[", "]", "=", ":", ",", ";", "$", "#",
          '"', "-", "+", "*", "/", "@0", "x=", "F=", "1e308", "-1e308", "1e-320", "0", "-0", "9999999",
          "nan", "inf", "mm", "deg", "N", "%", "macro", "call", "repeat", "include", "group", "let",
          "$x", "$now", "rand(", "taper(", "A 1 1 0 1 1", "M", "Z", "\n", "\u2212", "\u00b5", "é", "\\", "#fff"]


def mutate(rng, s):
    for _ in range(rng.randint(1, 4)):
        if not s:
            s = "nib 0\n"
        op = rng.random()
        i = rng.randrange(len(s))
        if op < 0.25:
            s = s[:i] + s[i + rng.randint(1, 6):]
        elif op < 0.5:
            s = s[:i] + rng.choice(TOKENS) + s[i:]
        elif op < 0.65:
            s = s[:i] + chr(rng.randrange(32, 127)) + s[i + 1:]
        elif op < 0.75:
            lines = s.split("\n")
            a, b = rng.randrange(len(lines)), rng.randrange(len(lines))
            lines[a], lines[b] = lines[b], lines[a]
            s = "\n".join(lines)
        elif op < 0.85:
            lines = s.split("\n")
            a = rng.randrange(len(lines))
            lines.insert(a, lines[rng.randrange(len(lines))])
            s = "\n".join(lines)
        elif op < 0.92:
            s = s[:i]
        else:                               # perturb a number
            import re
            nums = list(re.finditer(r"\d+(\.\d+)?", s))
            if nums:
                m = rng.choice(nums)
                s = s[:m.start()] + rng.choice(["0", "1e9", "123456789", "0.0000001", "-7", "3e3"]) + s[m.end():]
    return s


def test_fuzz_1000_mutations_never_crash():
    rng = random.Random(20261227)
    ok = errs = 0
    for n in range(1000):
        src = mutate(rng, rng.choice(CORPUS))
        try:
            doc = nib.loads(src, str(ROOT / "examples" / f"fuzz{n}.nib"))
        except nib.NibError as e:
            errs += 1
            text = str(e)
            assert "internal compiler error" not in text, f"case {n}:\n{src}\n---\n{text}"
            assert 1 <= len(e.errors) <= 20
            assert all(d.line >= 1 and d.col >= 1 for d in e.errors), f"case {n}: unlocated error\n{text}"
            continue
        ok += 1
        nib.from_json(doc)                  # every compiled document is valid canonical JSON
    assert ok > 50 and errs > 300, (ok, errs)
