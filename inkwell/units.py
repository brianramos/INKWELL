"""Quantities with units.  OWNER: Team A (NIB language).

Every physical parameter has a *kind*. NIB literals may carry any unit of
that kind; canonical NIB-JSON stores the BASE unit; the C ABI receives the
base unit too, except angles (radians in C) and colours (linear RGB).

    kind        base      accepted suffixes
    length      mm        mm cm m in pt px* um µm nm          (*px is not a unit: use mm)
    time        s         s ms min h
    force       N         N mN cN gf kgf
    angle       deg       deg ° rad mrad turn grad
    viscosity   mPa*s     mPa*s mPa·s mPas cP Pa*s Pa·s P
    tension     mN/m      mN/m dyn/cm N/m
    volume      uL        uL µL nL pL mL ml mm3
    speed       mm/s      mm/s cm/s m/s in/s
    accel       mm/s2     mm/s2 m/s2 g
    pressure    MPa       MPa kPa Pa N/mm2 bar
    stiffness   N/mm      N/mm N/m gf/mm
    rate        um/s      um/s µm/s nm/s mm/s
    sorptivity  um/s^0.5  um/s^0.5 µm/s^0.5 mm/s^0.5
    weight      gsm       gsm g/m2
    density     g/cm3     g/cm3 kg/m3 g/mL
    ratio       1         bare number or %
    number      1         bare number
    count       1         integer

API (stable; other teams use convert/base_unit/to_c/parse_color/_TABLE):
    convert(value, kind) -> float in base unit     value: number or "12.5mm"
    kinds_of(unit) -> tuple of kinds that accept the unit
    suggest(unit, kind=None) -> list of close unit spellings
"""
from __future__ import annotations

import difflib
import math
import re

_TABLE = {
    "length": ("mm", {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "pt": 25.4 / 72,
                      "um": 1e-3, "µm": 1e-3, "μm": 1e-3, "nm": 1e-6}),
    "time": ("s", {"s": 1.0, "ms": 1e-3, "min": 60.0, "h": 3600.0}),
    "force": ("N", {"N": 1.0, "mN": 1e-3, "cN": 1e-2, "gf": 9.80665e-3, "kgf": 9.80665}),
    "angle": ("deg", {"deg": 1.0, "°": 1.0, "rad": 180 / math.pi, "mrad": 0.18 / math.pi,
                      "turn": 360.0, "grad": 0.9}),
    "viscosity": ("mPa*s", {"mPa*s": 1.0, "mPa·s": 1.0, "mPas": 1.0, "cP": 1.0, "cp": 1.0,
                            "Pa*s": 1000.0, "Pa·s": 1000.0, "P": 100.0}),
    "tension": ("mN/m", {"mN/m": 1.0, "dyn/cm": 1.0, "N/m": 1000.0}),
    "volume": ("uL", {"uL": 1.0, "µL": 1.0, "μL": 1.0, "ul": 1.0, "nL": 1e-3, "pL": 1e-6,
                      "mL": 1000.0, "ml": 1000.0, "mm3": 1.0}),
    "speed": ("mm/s", {"mm/s": 1.0, "cm/s": 10.0, "m/s": 1000.0, "in/s": 25.4}),
    "accel": ("mm/s2", {"mm/s2": 1.0, "m/s2": 1000.0, "g": 9806.65}),
    "pressure": ("MPa", {"MPa": 1.0, "kPa": 1e-3, "Pa": 1e-6, "N/mm2": 1.0, "bar": 0.1}),
    "stiffness": ("N/mm", {"N/mm": 1.0, "N/m": 1e-3, "gf/mm": 9.80665e-3}),
    "rate": ("um/s", {"um/s": 1.0, "µm/s": 1.0, "nm/s": 1e-3, "mm/s": 1000.0}),
    "sorptivity": ("um/s^0.5", {"um/s^0.5": 1.0, "µm/s^0.5": 1.0, "mm/s^0.5": 1000.0}),
    "weight": ("gsm", {"gsm": 1.0, "g/m2": 1.0}),
    "density": ("g/cm3", {"g/cm3": 1.0, "kg/m3": 1e-3, "g/mL": 1.0}),
    "ratio": ("", {"%": 0.01}),
    "number": ("", {}),
    "count": ("", {}),
}

#: plain-language names used in messages
KIND_NAMES = {"length": "length", "time": "time", "force": "force", "angle": "angle",
              "viscosity": "viscosity", "tension": "surface tension", "volume": "volume",
              "speed": "speed", "accel": "acceleration", "pressure": "pressure",
              "stiffness": "stiffness", "rate": "rate", "sorptivity": "sorptivity",
              "weight": "paper weight", "density": "density", "ratio": "ratio",
              "number": "plain number", "count": "count"}

_NUM = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\s\d].*)?$")

# unit -> kinds (a unit such as mm/s or N/m can belong to two kinds)
_UNIT_KINDS: dict[str, tuple] = {}
for _k, (_b, _t) in _TABLE.items():
    for _u in ([_b] if _b else []) + list(_t):
        _UNIT_KINDS[_u] = _UNIT_KINDS.get(_u, ()) + ((_k,) if _k not in _UNIT_KINDS.get(_u, ()) else ())
ALL_UNITS = tuple(sorted(_UNIT_KINDS))


class UnitError(ValueError):
    pass


def kinds_of(unit: str) -> tuple:
    """Kinds that accept `unit` ('' -> every kind accepts a bare number)."""
    return _UNIT_KINDS.get(unit, ())


def is_unit(unit: str) -> bool:
    return unit in _UNIT_KINDS


def units_of(kind: str) -> list:
    base, table = _TABLE[kind]
    return ([base] if base else []) + [u for u in table if u != base]


def suggest(unit: str, kind: str | None = None, n: int = 3) -> list:
    """Close spellings of an unknown unit (restricted to `kind` if given)."""
    pool = units_of(kind) if kind in _TABLE else list(ALL_UNITS)
    low = {u.lower(): u for u in pool}
    if unit.lower() in low:
        return [low[unit.lower()]]
    rep = unit.replace("u", "µ") if "u" in unit else unit.replace("µ", "u")
    if rep in pool:
        return [rep]
    return difflib.get_close_matches(unit, pool, n=n, cutoff=0.5)


def split(text: str):
    """'12.5mm' -> (12.5, 'mm');  '3' -> (3.0, '')."""
    m = _NUM.match(str(text))
    if not m:
        raise UnitError(f"not a number with unit: {text!r}")
    return float(m.group(1)), (m.group(2) or "").strip()


def factor(unit: str, kind: str) -> float:
    """Multiplier taking `unit` to the base unit of `kind` (UnitError if wrong kind)."""
    if kind not in _TABLE:
        raise UnitError(f"unknown quantity kind {kind!r}")
    base, table = _TABLE[kind]
    if not unit or unit == base:
        return 1.0
    if unit in table:
        return table[unit]
    ok = ", ".join(units_of(kind)) or "none: give a plain number"
    other = kinds_of(unit)
    if other:
        what = " or ".join(KIND_NAMES.get(k, k) for k in other)
        art = "an" if what[0] in "aeiou" else "a"
        raise UnitError(f"unit {unit!r} is {art} {what} unit, not a {KIND_NAMES.get(kind, kind)} unit "
                        f"(use one of: {ok})")
    near = suggest(unit, kind)
    dym = f"; did you mean {' or '.join(near)}?" if near else ""
    raise UnitError(f"unknown unit {unit!r}: not a {KIND_NAMES.get(kind, kind)} unit "
                    f"(use one of: {ok}){dym}")


def convert(value, kind: str) -> float:
    """Convert a number or 'number+unit' string to the base unit of kind."""
    if kind not in _TABLE:
        raise UnitError(f"unknown quantity kind {kind!r}")
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    num, unit = split(value)
    return num * factor(unit, kind)


def convert_unit(num: float, unit: str, to_unit: str) -> float:
    """Convert num from `unit` to `to_unit` if they share a kind (for arithmetic)."""
    if unit == to_unit:
        return num
    for k in kinds_of(unit):
        if k in kinds_of(to_unit):
            return num * factor(unit, k) / factor(to_unit, k)
    raise UnitError(f"units {unit!r} and {to_unit!r} are not compatible")


def base_unit(kind: str) -> str:
    return _TABLE[kind][0]


def to_c(value: float, kind: str) -> float:
    """Base unit -> C ABI unit (only angles differ: deg -> rad)."""
    return math.radians(value) if kind == "angle" else float(value)


def parse_color(text: str):
    """'#rrggbb' (sRGB) -> linear RGB tuple."""
    s = str(text).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
        raise UnitError(f"colour must be #rgb or #rrggbb, got {text!r}")
    out = []
    for k in range(3):
        v = int(s[2 * k:2 * k + 2], 16) / 255.0
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return tuple(out)
