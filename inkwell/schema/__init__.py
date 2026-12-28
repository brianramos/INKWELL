"""Parameter schemas: the single source of truth for every NIB parameter.

OWNER: core (this file). Each team owns its schema module:
    paper.py        Team B     PAPER_PARAMS, PAPER_PRESETS
    ink.py          Team C     INK_PARAMS, INK_PRESETS, INK_ENUMS
    tools_nib.py    Team D     TOOL_TYPES (pointed-nib, broad-nib, quill, technical-pen) + presets
    tools_other.py  Team E     TOOL_TYPES (brush, felt, rollerball, ballpoint) + presets

A Param says how a NIB property is named, what kind of quantity it is, its
default, its valid range, and its documentation. The NIB validator (Team A)
uses them for checking/conversion; sim.py uses `to_c_kv` for the C ABI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .. import units


@dataclass(frozen=True)
class Param:
    name: str
    kind: str                      # units.py kind, or "color" / "enum" / "str"
    default: Any
    lo: float | None = None
    hi: float | None = None
    doc: str = ""
    enum: tuple = ()               # allowed names for kind == "enum" (value = index)
    aliases: tuple = ()


def P(name, kind, default, lo=None, hi=None, doc="", enum=(), aliases=()):
    return Param(name, kind, default, lo, hi, doc, tuple(enum), tuple(aliases))


@dataclass
class ToolType:
    name: str                      # NIB type name, e.g. "pointed-nib"
    owner: str                     # "D" or "E"
    doc: str
    params: dict = field(default_factory=dict)    # name -> Param
    presets: dict = field(default_factory=dict)   # preset name -> {param: value}
    default_preset: str | None = None


# common to every tool type (core)
COMMON_TOOL_PARAMS = [
    P("reservoir", "volume", 20.0, 0, 5000, "ink the tool can hold (uL)"),
    P("stub_flow", "number", 0.15, 0, 100, "stub only: uL/s at full contact"),
    P("stub_flex", "number", 0.0, 0, 10, "stub only: footprint radius growth mm per N"),
    P("stub_radius", "length", -1, None, None, "stub only: explicit footprint radius"),
    P("default_tilt", "angle", 40.0, 0, 89, "tilt used when strokes omit it"),
    P("default_force", "force", 0.5, 0, 50, "force used when strokes omit F and z"),
]


def _norm(p: Param, value):
    """NIB literal / python value -> canonical JSON value (base units)."""
    if p.kind == "color":
        s = str(value)
        units.parse_color(s)       # validate
        return s if s.startswith("#") else "#" + s
    if p.kind == "enum":
        v = str(value)
        if v not in p.enum:
            raise units.UnitError(f"{p.name}: {v!r} is not one of {', '.join(p.enum)}")
        return v
    if p.kind == "str":
        return str(value)
    v = units.convert(value, p.kind)
    if p.kind == "count":
        v = int(round(v))
    if p.lo is not None and v < p.lo or p.hi is not None and v > p.hi:
        raise units.UnitError(f"{p.name}={v:g} {units.base_unit(p.kind)} outside [{p.lo}, {p.hi}]")
    return v


def resolve(params: dict, presets: dict, base: str | None, overrides: dict,
            what: str = "object") -> dict:
    """defaults <- preset chain <- overrides, all normalised to base units."""
    out = {k: _norm(p, p.default) for k, p in params.items()}
    if base:
        if base not in presets:
            raise KeyError(f"unknown {what} preset {base!r}; known: {', '.join(sorted(presets))}")
        for k, v in presets[base].items():
            if k == "_base":
                continue
            out[k] = _norm(lookup(params, k, what), v)
    for k, v in overrides.items():
        out[lookup(params, k, what).name] = _norm(lookup(params, k, what), v)
    return out


def lookup(params: dict, key: str, what: str) -> Param:
    if key in params:
        return params[key]
    for p in params.values():
        if key in p.aliases:
            return p
    import difflib
    near = difflib.get_close_matches(key, list(params), n=3)
    hint = f" (did you mean {', '.join(near)}?)" if near else ""
    raise KeyError(f"unknown {what} parameter {key!r}{hint}")


def to_c_kv(params: dict, values: dict) -> dict:
    """canonical values -> flat {c_key: float} for the C ABI."""
    out = {}
    for k, v in values.items():
        p = params.get(k)
        if p is None:
            continue
        if p.kind == "color":
            r, g, b = units.parse_color(v)
            out[k + "_r"], out[k + "_g"], out[k + "_b"] = r, g, b
        elif p.kind == "enum":
            out[k] = float(p.enum.index(v))
        elif p.kind == "str":
            continue
        else:
            out[k] = units.to_c(float(v), p.kind)
    return out


# ---------------------------------------------------------------- registry
def paper_schema():
    from . import paper
    return paper.PAPER_PARAMS, paper.PAPER_PRESETS


def ink_schema():
    from . import ink
    return ink.INK_PARAMS, ink.INK_PRESETS


def tool_types() -> dict:
    from . import tools_nib, tools_other
    out = {}
    for mod in (tools_nib, tools_other):
        for t in mod.TOOL_TYPES:
            for p in COMMON_TOOL_PARAMS:
                t.params.setdefault(p.name, p)
            out[t.name] = t
    return out


def tool_presets() -> dict:
    """preset name -> (type name, values)."""
    out = {}
    for t in tool_types().values():
        for name, vals in t.presets.items():
            out[name] = (t.name, vals)
    return out


def markdown_tables() -> str:
    """Render every schema as Markdown tables (python3 -m inkwell schema)."""
    def table(params):
        rows = ["| param | kind (base unit) | default | range | meaning |", "|---|---|---|---|---|"]
        for p in params.values():
            unit = units.base_unit(p.kind) if p.kind in units._TABLE else p.kind
            rng = "|".join(p.enum) if p.enum else (f"{p.lo}..{p.hi}" if p.lo is not None else "")
            rows.append(f"| `{p.name}` | {p.kind} ({unit}) | {p.default} | {rng} | {p.doc} |")
        return "\n".join(rows)
    pp, pr = paper_schema()
    ip, ir = ink_schema()
    md = ["## paper", table(pp), "", "presets: " + ", ".join(f"`{k}`" for k in pr), "",
          "## ink", table(ip), "", "presets: " + ", ".join(f"`{k}`" for k in ir), ""]
    for t in tool_types().values():
        md += [f"## tool type `{t.name}` (Team {t.owner})", t.doc, "", table(t.params), "",
               "presets: " + ", ".join(f"`{k}`" for k in t.presets), ""]
    return "\n".join(md)
