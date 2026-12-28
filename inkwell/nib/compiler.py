"""NIB statement tree -> canonical NIB-JSON.  OWNER: Team A.

The canonical form is what the renderer consumes: includes inlined, macros
expanded, groups flattened, paths converted to keyframes, every channel of
every key explicit, all values in base units, absolute event times "t".

The compiler is also the validator: schema ranges are errors; suspicious
physics are warnings (doc["warnings"]). All errors of a file are collected
and raised together (at most MAX_ERRORS) as one NibError.
"""
from __future__ import annotations

import difflib
import math
import os
import re
from pathlib import Path

from .. import schema, units
from . import svgpath
from .lexer import MAX_ERRORS, Diag, NibError
from .parser import (Bool, Call, Color, Expr, Ident, Pair, PDict, PList, PStr, PTuple, Q, Stmt, Var,
                     KEYWORDS, mk, parse)

NIB_VERSION = 0
PAGE_SIZES = {"A3": (297, 420), "A4": (210, 297), "A5": (148, 210), "A6": (105, 148),
              "B4": (250, 353), "letter": (215.9, 279.4), "tabloid": (279.4, 431.8),
              "comic": (279.4, 431.8), "card": (100, 70)}
CHANNELS = ("x", "y", "z", "F", "tilt", "azimuth", "rotation")
CH_KIND = {"x": "length", "y": "length", "z": "length", "F": "force", "tilt": "angle",
           "azimuth": "angle", "rotation": "angle", "t": "time"}
ALIASES = {"az": "azimuth", "rot": "rotation", "force": "F", "pressure": "F", "f": "F"}
DEFAULT_INTERP = {"xy": "catmull", "F": "monotone", "z": "monotone", "tilt": "smooth",
                  "azimuth": "smooth", "rotation": "smooth"}
INTERP_MODES = {"linear", "step", "smooth", "catmull", "bezier", "monotone"}
SPEED_SHAPES = ("ease", "ease-in", "ease-out", "ease-in-out", "flat")
STDLIB = Path(__file__).resolve().parent / "stdlib"

# validator thresholds (warnings)
F_WARN, F_MAX = 5.0, 50.0            # N
SPEED_WARN = 2000.0                  # mm/s
TILT_WARN = 85.0                     # deg
DIP_TYPES = {"pointed-nib", "broad-nib", "quill", "brush"}
CARTRIDGE_TYPES = {"felt", "rollerball", "ballpoint", "technical-pen"}
DRY_AFTER = {"pointed-nib": 90.0, "broad-nib": 90.0, "quill": 120.0, "brush": 300.0}
MAX_EXPANSION = 200_000              # statements executed through macros/repeat
MAX_MACRO_DEPTH = 40
MAX_WARNINGS = 200

STROKE_PROPS = ("tool", "ink", "interp", "at", "gap", "frame", "seed", "cols", "rows",
                "F", "z", "tilt", "azimuth", "rotation")
PATH_PROPS = ("tool", "ink", "duration", "speed", "F", "z", "tilt", "azimuth", "rotation",
              "interp", "at", "gap", "seed", "frame")
KEY_CHANNELS = ("x", "y", "z", "F", "tilt", "azimuth", "rotation", "c1", "c2")


class _Abort(Exception):
    pass


class _Poisoned(Exception):
    """A statement refers to something whose definition already failed: skip silently."""


# ------------------------------------------------------------------ scopes
class Scope:
    __slots__ = ("vars", "macros", "parent")

    def __init__(self, parent=None):
        self.vars, self.macros, self.parent = {}, {}, parent

    def var(self, name):
        s = self
        while s is not None:
            if name in s.vars:
                return s.vars[name]
            s = s.parent
        raise KeyError(name)

    def macro(self, name):
        s = self
        while s is not None:
            if name in s.macros:
                return s.macros[name]
            s = s.parent
        raise KeyError(name)

    def visible(self, attr):
        out, s = set(), self
        while s is not None:
            out |= set(getattr(s, attr))
            s = s.parent
        return out


class Ctx:
    def __init__(self, file):
        self.file = file
        self.page = {"width": 210.0, "height": 297.0, "dpi": 400.0, "seed": 1, "title": ""}
        self.papers, self.inks, self.tools = {}, {}, {}
        self.defpos = {}
        self.sheet = None
        self.events = []
        self.T = 0.0
        self.hand = {"tilt": 40.0, "azimuth": 30.0, "rotation": 0.0, "force": None,
                     "lift": 0.15, "travel": 0.6, "speed": 60.0}
        self.cur_tool = self.cur_ink = None
        self.paper_rot = 0.0
        self.paper_about = (0.0, 0.0)
        self.loaded = {}                 # tool -> ink
        self.load_t = {}                 # tool -> time of last load
        self.emptied = set()
        self.dry_warned = set()
        self.warnings: list[Diag] = []
        self.errors: list[Diag] = []
        self.version_seen = False
        self.include_stack = []
        self.trace = []                  # macro/include call notes
        self.poisoned = set()            # (kind, name)
        self.expansions = 0
        self.macro_depth = 0
        self.rand_n = 0
        self.settle = None
        self.stroke_seen = False

    def warn(self, where, msg, hint=""):
        if len(self.warnings) < MAX_WARNINGS:
            f, ln, c, n = where
            if self.trace:
                msg += " [" + "; ".join(reversed(self.trace)) + "]"
            self.warnings.append(Diag(msg, f, ln, c, hint, n, severity="warning"))

    def add(self, diags):
        for d in diags:
            if not d.notes and self.trace:
                d.notes = list(reversed(self.trace))
            if len(self.errors) < MAX_ERRORS:
                self.errors.append(d)
        if len(self.errors) >= MAX_ERRORS:
            raise _Abort()


def P(node, st=None):
    p = getattr(node, "pos", None)
    if p:
        return p
    if st is not None:
        return st.pos
    return ("<nib>", 0, 0, 1)


def fail(where, msg, hint=""):
    f, ln, c, n = where
    raise NibError(msg, f, ln, c, hint, n)


def dym(word, options, n=3):
    near = difflib.get_close_matches(str(word), sorted(map(str, options)), n=n, cutoff=0.6)
    return f" (did you mean {' or '.join(near)}?)" if near else ""


def show(v):
    """Short human rendering of an evaluated value for messages."""
    if isinstance(v, Q):
        return f"{v.num:g}{v.unit}"
    if isinstance(v, Ident):
        return v.name
    if isinstance(v, Color):
        return v.hex
    if isinstance(v, Bool):
        return "true" if v.value else "false"
    if isinstance(v, str):
        return '"' + v + '"'
    if isinstance(v, tuple):
        return "(" + ", ".join(show(x) for x in v) + ")"
    if isinstance(v, list):
        return "[" + " ".join(show(x) for x in v) + "]"
    if isinstance(v, Pair):
        return f"{show(v.u)}:{show(v.v)}"
    if isinstance(v, Call):
        return v.name + "(" + ", ".join(show(x) for x in v.args) + ")"
    if isinstance(v, dict):
        return "{" + " ".join(f"{k}={show(x)}" for k, x in v.items()) + "}"
    return str(v)


# ------------------------------------------------------------- evaluation
def _splitmix(x):
    x = (x + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return x ^ (x >> 31)


def _angle_deg(q, where, fn):
    if q.unit == "":
        return q.num
    try:
        return q.num * units.factor(q.unit, "angle")
    except units.UnitError:
        fail(where, f"{fn}() takes an angle, found {show(q)}", "write e.g. 30deg, 0.5rad or a plain number of degrees")


def _same_unit(qs, where, fn):
    u = next((q.unit for q in qs if q.unit), "")
    out = []
    for q in qs:
        if q.unit and q.unit != u:
            try:
                out.append(units.convert_unit(q.num, q.unit, u))
            except units.UnitError:
                fail(where, f"{fn}(): cannot mix {show(qs[0])} and {show(q)}")
        else:
            out.append(q.num)
    return out, u


MATH_FUNCS = ("sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "abs", "min", "max",
              "floor", "ceil", "round", "hypot", "clamp", "lerp", "rand", "mod")


def math_call(ctx, c, args, where):
    fn = c.name
    for a in args:
        if not isinstance(a, Q):
            fail(P(a) if getattr(a, "pos", None) else where, f"{fn}() needs numbers, found {show(a)}")
    nargs = {"sin": 1, "cos": 1, "tan": 1, "asin": 1, "acos": 1, "atan": 1, "atan2": 2, "sqrt": 1, "abs": 1,
             "floor": 1, "ceil": 1, "hypot": 2, "clamp": 3, "lerp": 3, "rand": 2, "mod": 2}
    if fn in nargs and len(args) != nargs[fn] and not (fn == "round" or fn in ("min", "max")):
        fail(where, f"{fn}() takes {nargs[fn]} argument{'s' if nargs[fn] > 1 else ''}, got {len(args)}")
    if fn in ("min", "max") and not args:
        fail(where, f"{fn}() needs at least one argument")
    if fn == "round" and len(args) not in (1, 2):
        fail(where, "round() takes 1 or 2 arguments: round(x) or round(x, step)")
    try:
        if fn in ("sin", "cos", "tan"):
            r = math.radians(_angle_deg(args[0], where, fn))
            return Q(getattr(math, fn)(r), "", where)
        if fn in ("asin", "acos", "atan"):
            if args[0].unit:
                fail(where, f"{fn}() takes a plain number")
            return Q(math.degrees(getattr(math, fn)(args[0].num)), "deg", where)
        if fn == "atan2":
            (y, x), _ = _same_unit(args, where, fn)
            return Q(math.degrees(math.atan2(y, x)), "deg", where)
        if fn == "sqrt":
            if args[0].unit:
                fail(where, "sqrt() takes a plain number (units cannot be square-rooted)")
            if args[0].num < 0:
                fail(where, f"sqrt() of a negative number ({args[0].num:g})")
            return Q(math.sqrt(args[0].num), "", where)
        if fn == "abs":
            return Q(abs(args[0].num), args[0].unit, where)
        if fn in ("floor", "ceil"):
            return Q(float(getattr(math, fn)(args[0].num)), args[0].unit, where)
        if fn == "round":
            if len(args) == 2:
                (x, s), u = _same_unit(args, where, fn)
                if s == 0:
                    fail(where, "round(x, step): step must not be 0")
                return Q(round(x / s) * s, u, where)
            return Q(float(round(args[0].num)), args[0].unit, where)
        if fn in ("min", "max", "hypot", "clamp", "mod"):
            vals, u = _same_unit(args, where, fn)
            if fn == "min":
                return Q(min(vals), u, where)
            if fn == "max":
                return Q(max(vals), u, where)
            if fn == "hypot":
                return Q(math.hypot(*vals), u, where)
            if fn == "mod":
                if vals[1] == 0:
                    fail(where, "mod(x, 0)")
                return Q(math.fmod(vals[0], vals[1]) % abs(vals[1]), u, where)
            return Q(min(max(vals[0], vals[1]), vals[2]), u, where)
        if fn == "lerp":
            (a, b), u = _same_unit(args[:2], where, fn)
            if args[2].unit not in ("", "%"):
                fail(where, "lerp(a, b, t): t must be a plain number")
            t = args[2].num * (0.01 if args[2].unit == "%" else 1)
            return Q(a + (b - a) * t, u, where)
        if fn == "rand":
            (a, b), u = _same_unit(args, where, fn)
            ctx.rand_n += 1
            salt = ctx.page.get("seed", 1) if ctx.rand_salt is None else ctx.rand_salt
            key = ctx.providence.seed(salt, "nib")
            if ctx.providence.mode == "fixed":
                key &= 0xFFFFFFFF
            h = _splitmix(key * 1000003 + ctx.rand_n)
            return Q(a + (b - a) * (h >> 11) / float(1 << 53), u, where)
    except (ValueError, OverflowError) as e:
        fail(where, f"{fn}(): {e}")
    fail(where, f"unknown function {fn}()")


def ev(ctx, v, scope):
    """AST value -> evaluated value (variables substituted, arithmetic done)."""
    if isinstance(v, Var):
        if v.name == "now":
            return Q(ctx.T, "s", v.pos)
        if v.name in ("page_w", "page_h"):
            return Q(ctx.page["width" if v.name == "page_w" else "height"], "mm", v.pos)
        if v.name == "pi":
            return Q(math.pi, "", v.pos)
        try:
            val = scope.var(v.name)
        except KeyError:
            names = scope.visible("vars") | {"now", "page_w", "page_h", "pi"}
            fail(v.pos or ("<nib>", 0, 0, 1), f"undefined variable ${v.name}{dym(v.name, names)}",
                 f"define it first: let {v.name} = VALUE   (built-ins: $now $page_w $page_h $pi)")
        return _repos(val, v.pos)
    if isinstance(v, Expr):
        a = ev(ctx, v.a, scope)
        if v.op == "neg":
            if not isinstance(a, Q):
                fail(P(v), f"cannot negate {show(a)}")
            return Q(-a.num, a.unit, v.pos)
        b = ev(ctx, v.b, scope)
        return arith(v.op, a, b, P(v))
    if isinstance(v, PTuple):
        return mk(PTuple, [ev(ctx, x, scope) for x in v], v.pos)
    if isinstance(v, PList):
        return mk(PList, [ev(ctx, x, scope) for x in v], v.pos)
    if isinstance(v, Pair):
        return Pair(ev(ctx, v.u, scope), ev(ctx, v.v, scope), v.pos)
    if isinstance(v, Call):
        args = [ev(ctx, x, scope) for x in v.args]
        kw = {k: ev(ctx, x, scope) for k, x in v.kwargs.items()}
        if v.name in MATH_FUNCS:
            if kw:
                fail(P(v), f"{v.name}() takes positional arguments only")
            return math_call(ctx, v, args, P(v))
        return Call(v.name, args, kw, v.pos)
    if isinstance(v, PDict):
        d = mk(PDict, {k: ev(ctx, x, scope) for k, x in v.items()}, v.pos)
        d.kpos = v.kpos
        return d
    return v


def _repos(val, pos):
    """A variable's value reported at the place it is used."""
    if pos is None:
        return val
    if isinstance(val, Q):
        return Q(val.num, val.unit, pos)
    if isinstance(val, Ident):
        return Ident(val.name, pos)
    return val


def arith(op, a, b, where):
    if not isinstance(a, Q) or not isinstance(b, Q):
        bad = a if not isinstance(a, Q) else b
        fail(where, f"arithmetic needs numbers, found {show(bad)}",
             "only numbers and quantities such as 4mm can be added or multiplied")
    if op in "+-":
        if a.unit == b.unit or not a.unit or not b.unit:
            u, bn = a.unit or b.unit, b.num
        else:
            try:
                bn, u = units.convert_unit(b.num, b.unit, a.unit), a.unit
            except units.UnitError:
                ka = "/".join(units.kinds_of(a.unit)) or a.unit
                kb = "/".join(units.kinds_of(b.unit)) or b.unit
                fail(where, f"cannot {'add' if op == '+' else 'subtract'} {show(a)} and {show(b)}: "
                     f"{ka} and {kb} do not mix")
        n = a.num + bn if op == "+" else a.num - bn
        r = Q(n, u, where)
    elif op == "*":
        if a.unit and b.unit:
            fail(where, f"cannot multiply two quantities with units ({show(a)} * {show(b)})",
                 "one side of '*' must be a plain number")
        r = Q(a.num * b.num, a.unit or b.unit, where)
    else:
        if b.num == 0:
            fail(where, "division by zero")
        if b.unit:
            if not a.unit:
                fail(where, f"cannot divide a plain number by {show(b)}")
            try:
                r = Q(a.num / units.convert_unit(b.num, b.unit, a.unit), "", where)
            except units.UnitError:
                fail(where, f"cannot divide {show(a)} by {show(b)}: different kinds of quantity")
        else:
            r = Q(a.num / b.num, a.unit, where)
    if not math.isfinite(r.num):
        fail(where, "arithmetic overflow")
    return r


def lit(v):
    """evaluated value -> python literal for schema normalisation."""
    if isinstance(v, Q):
        return f"{v.num!r}{v.unit}" if v.unit else v.num
    if isinstance(v, Ident):
        return v.name
    if isinstance(v, Color):
        return v.hex
    if isinstance(v, Bool):
        return v.value
    if isinstance(v, PStr):
        return str(v)
    return v


def jsonable(v):
    """evaluated value -> JSON-able python value (meta, page metadata)."""
    if isinstance(v, Q):
        return f"{v.num!r}{v.unit}" if v.unit else v.num
    if isinstance(v, Ident):
        return v.name
    if isinstance(v, Color):
        return v.hex
    if isinstance(v, Bool):
        return v.value
    if isinstance(v, str):
        return str(v)
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, Pair):
        return [jsonable(v.u), jsonable(v.v)]
    if isinstance(v, Call):
        return show(v)
    return v


def num(v, kind, what, where=None):
    """evaluated value -> float in the base unit of kind."""
    w = P(v) if getattr(v, "pos", None) else (where or ("<nib>", 0, 0, 1))
    if isinstance(v, Q):
        try:
            x = v.num * units.factor(v.unit, kind)
        except units.UnitError as e:
            fail(w, f"{what}: {e}")
        if kind == "count":
            if abs(x - round(x)) > 1e-9:
                fail(w, f"{what} must be a whole number, found {show(v)}")
            x = float(round(x))
        return x
    want = units.KIND_NAMES.get(kind, kind)
    hint = ""
    if isinstance(v, Ident):
        hint = f"'{v.name}' is a name; {what} needs a {want}" + (
            f" such as 3{units.base_unit(kind)}" if units.base_unit(kind) else "")
    fail(w, f"{what}: expected a {want}, found {show(v)}", hint)


def name_of(v, what, where):
    if isinstance(v, (Ident, PStr)):
        return v.name if isinstance(v, Ident) else str(v)
    fail(P(v) if getattr(v, "pos", None) else where, f"{what}: expected a name, found {show(v)}")


def xy(v, what, where):
    if not isinstance(v, tuple) or len(v) != 2:
        fail(P(v) if getattr(v, "pos", None) else where,
             f"{what} must be a pair (x, y), found {show(v)}", f"write {what}=(10, 20)")
    return (num(v[0], "length", what, where), num(v[1], "length", what, where))


# ----------------------------------------------------------- definitions
def define(ctx, st, scope):
    kind = st.kw
    props = {k: ev(ctx, v, scope) for k, v in st.props.items()}
    table = {"paper": ctx.papers, "ink": ctx.inks, "tool": ctx.tools}[kind]
    where_base = st.bpos or st.pos
    if kind == "tool":
        types, presets = schema.tool_types(), schema.tool_presets()
        base, parent, ttype = st.base, {}, None
        if base is not None and ("tool", base) in ctx.poisoned:
            raise _Poisoned()
        if base in ctx.tools:
            ttype, parent, base = ctx.tools[base]["type"], dict(ctx.tools[base]["params"]), ctx.tools[base]["base"]
        elif base in types:
            ttype, base = base, types[base].default_preset
        elif base in presets:
            ttype = presets[base][0]
        elif base is None and "type" in props:
            ttype = lit(props["type"])
            if ttype not in types:
                fail(P(props["type"], st), f"unknown tool type {ttype!r}{dym(ttype, types)}",
                     "tool types: " + " ".join(types))
            base = types[ttype].default_preset
        if ttype is None:
            if base is None:
                fail(st.npos or st.pos, f"tool {st.name}: missing base type or preset",
                     f"write: tool {st.name} = nikko-g   (types: {' '.join(types)})")
            opts = set(types) | set(presets) | set(ctx.tools)
            fail(where_base, f"tool {st.name}: unknown base {base!r}{dym(base, opts)}",
                 "use a tool type (" + " ".join(types) + "), a preset (" + " ".join(sorted(presets)) +
                 ") or an earlier tool")
        props.pop("type", None)
        T = types[ttype]
        params, pres, what = T.params, T.presets, f"{ttype} tool"
    else:
        params, pres = schema.paper_schema() if kind == "paper" else schema.ink_schema()
        what = kind
        base, parent = st.base, {}
        if base is not None and (kind, base) in ctx.poisoned:
            raise _Poisoned()
        if base in table:
            parent, base = dict(table[base]["params"]), table[base]["base"]
        elif base is not None and base not in pres:
            fail(where_base, f"{kind} {st.name}: unknown base {base!r}{dym(base, set(pres) | set(table))}",
                 f"{kind} presets: " + " ".join(pres) + (f"; earlier {kind}s: " + " ".join(table) if table else ""))
    over = {}
    for k, v in props.items():
        kp = st.ppos.get(k, st.pos)
        try:
            p = schema.lookup(params, k, what)
        except KeyError:
            fail(kp, f"unknown {what} parameter {k!r}{dym(k, params)}",
                 f"{what} parameters: " + " ".join(params))
        val = lit(v)
        if isinstance(v, (PTuple, PList, Pair, Call, PDict)) or isinstance(v, (list, tuple, dict)):
            fail(P(v, st), f"{what} {k}: expected a single value, found {show(v)}")
        if p.kind == "enum" and str(val) not in p.enum:
            fail(P(v, st), f"{what} {k}: {show(v)} is not one of: {', '.join(p.enum)}{dym(val, p.enum)}")
        try:
            schema.resolve({p.name: p}, {}, None, {p.name: val}, what)
        except (units.UnitError, KeyError, ValueError, TypeError) as e:
            msg = str(e).strip("'\"")
            rng = ""
            if p.lo is not None or p.hi is not None:
                rng = f"{p.name} takes {p.lo:g}..{p.hi:g} {units.base_unit(p.kind) if p.kind in units._TABLE else ''}".rstrip()
            fail(P(v, st), f"{what} {k}: {msg}", rng)
        over[p.name] = val
    try:
        vals = schema.resolve(params, pres, base, {**parent, **over}, what)
    except (units.UnitError, KeyError, ValueError, TypeError) as e:
        fail(st.pos, f"{what} {st.name}: {str(e).strip(chr(39) + chr(34))}")
    obj = {"base": base, "params": vals}
    if kind == "tool":
        obj = {"type": ttype, "base": base, "params": vals}
    if st.name in table:
        if table[st.name] == obj:
            return
        f, ln, c, _ = ctx.defpos.get((kind, st.name), ("?", 0, 0, 1))
        fail(st.npos or st.pos, f"{kind} {st.name!r} is already defined (at {f}:{ln}) with other values",
             f"give it another name, or derive from it: {kind} {st.name}2 = {st.name} {{ ... }}")
    table[st.name] = obj
    ctx.defpos[(kind, st.name)] = st.pos
    if kind == "paper" and ctx.sheet is None:
        ctx.sheet = st.name


def need(ctx, kind, name, where, verb):
    table = {"paper": ctx.papers, "ink": ctx.inks, "tool": ctx.tools}[kind]
    if name in table:
        return name
    if (kind, name) in ctx.poisoned:
        raise _Poisoned()
    others = {"paper": ctx.papers, "ink": ctx.inks, "tool": ctx.tools}
    for ok, ot in others.items():
        if ok != kind and name in ot:
            fail(where, f"{verb}: {name!r} is a{'n' if ok == 'ink' else ''} {ok}, not a{'n' if kind == 'ink' else ''} {kind}",
                 "dip and refill take the TOOL first, then the INK: dip g black" if verb in ("dip", "refill") else "")
    hint = f"define it first: {kind} {name} = " + {"paper": "bristol-vellum", "ink": "india", "tool": "nikko-g"}[kind]
    if table:
        hint += f"   (defined {kind}s: {' '.join(table)})"
    fail(where, f"{verb}: undefined {kind} {name!r}{dym(name, table)}", hint)


# --------------------------------------------------------------- profiles
def shape(name, where):
    s = {"ease": lambda u: 0.35 + 0.65 * math.sin(math.pi * u),
         "ease-in-out": lambda u: 0.25 + 0.75 * math.sin(math.pi * u),
         "ease-in": lambda u: 0.3 + 0.7 * u, "ease-out": lambda u: 1.0 - 0.7 * u,
         "flat": lambda u: 1.0}
    if name not in s:
        fail(where, f"unknown speed shape {name!r}{dym(name, s)}", "speed shapes: " + " ".join(s))
    return s[name]


def profile(v, kind, what, where):
    """evaluated value -> (f(u) for u in [0,1] in base units, is_relative_shape)."""
    if isinstance(v, Ident):
        if kind != "speed":
            fail(P(v, None) if v.pos else where, f"{what}: {v.name!r} is a speed shape; {what} needs a value or a profile",
                 f"for example {what}=[0:0.1 0.5:0.8 1:0] or {what}=taper(0.1, 0.3, 0.8, 0.05)")
        return shape(v.name, P(v) if v.pos else where), True
    if isinstance(v, Q):
        c = num(v, kind, what, where)
        return (lambda u: c), False
    if isinstance(v, list):
        if not v:
            fail(P(v) if getattr(v, "pos", None) else where, f"{what}: empty profile list")
        pts = []
        for p in v:
            if not isinstance(p, Pair):
                fail(P(p) if getattr(p, "pos", None) else where,
                     f"{what}: profile lists need u:value pairs, found {show(p)}",
                     f"for example {what}=[0:0.1 0.5:0.8 1:0]  (u runs 0..1 along the path)")
            u = num(p.u, "ratio", f"{what} profile position", where)
            if not -1e-9 <= u <= 1 + 1e-9:
                fail(P(p.u) if getattr(p.u, "pos", None) else where,
                     f"{what}: profile position {u:g} is outside 0..1", "u is the fraction of the path length")
            pts.append((u, num(p.v, kind, f"{what} profile", where)))
        pts.sort(key=lambda t: t[0])

        def f(u, pts=pts):
            if u <= pts[0][0]:
                return pts[0][1]
            for (u0, v0), (u1, v1) in zip(pts, pts[1:]):
                if u <= u1:
                    return v0 + (v1 - v0) * (u - u0) / max(u1 - u0, 1e-12)
            return pts[-1][1]
        return f, False
    if isinstance(v, Call):
        w = P(v) if v.pos else where
        if v.name == "const":
            if len(v.args) != 1:
                fail(w, "const(v) takes one value")
            c = num(v.args[0], kind, what, w)
            return (lambda u: c), False
        if v.name == "linear":
            if len(v.args) != 2:
                fail(w, "linear(a, b) takes two values")
            a0, a1 = num(v.args[0], kind, what, w), num(v.args[1], kind, what, w)
            return (lambda u: a0 + (a1 - a0) * u), False
        if v.name == "taper":           # taper(in, out, peak, base)
            if len(v.args) > 4:
                fail(w, "taper(in, out, peak, base) takes at most four values")
            names = ("in", "out", "peak", "base")
            vals = dict(zip(names, v.args))
            for k, x in v.kwargs.items():
                if k not in names:
                    fail(w, f"taper(): unknown argument {k!r}{dym(k, names)}")
                vals[k] = x
            tin = num(vals["in"], "ratio", "taper in", w) if "in" in vals else 0.15
            tout = num(vals["out"], "ratio", "taper out", w) if "out" in vals else 0.25
            peak = num(vals["peak"], kind, "taper peak", w) if "peak" in vals else 1.0
            base = num(vals["base"], kind, "taper base", w) if "base" in vals else 0.0
            if not (0 <= tin <= 1 and 0 <= tout <= 1):
                fail(w, "taper(in, out, ...): in and out are fractions of the path, 0..1")

            def f(u):
                k = 1.0
                if tin > 0 and u < tin:
                    k = u / tin
                if tout > 0 and u > 1 - tout:
                    k = min(k, (1 - u) / tout)
                k = max(0.0, min(1.0, k))
                k = k * k * (3 - 2 * k)
                return base + (peak - base) * k
            return f, False
        fail(w, f"unknown profile function {v.name}(){dym(v.name, ('const', 'linear', 'taper'))}",
             "use const(v), linear(a, b), taper(in, out, peak, base) or [u:v ...]")
    fail(P(v) if getattr(v, "pos", None) else where, f"{what}: bad profile value {show(v)}",
         f"a constant ({what}=0.5), a list [0:0.1 1:0.6], or const()/linear()/taper()")


# -------------------------------------------------------------- transforms
_TF = re.compile(r"\s*([A-Za-z]+)\s*\(([^)]*)\)\s*,?")


def tf_parse(v, st):
    """transform value -> 2x3 affine (a,b,c,d,e,f) mapping (x,y)->(ax+cy+e, bx+dy+f)."""
    M = (1, 0, 0, 1, 0, 0)
    calls = []
    where = P(v, st)
    if isinstance(v, str):
        s = str(v)
        pos = 0
        while pos < len(s):
            if s[pos:].strip() == "":
                break
            m = _TF.match(s, pos)
            f, ln, c, n = where
            if not m:
                fail((f, ln, c + 1 + pos, 1), f"bad transform at {s[pos:pos + 12]!r}",
                     'write transform="translate(10, 0) rotate(5) scale(0.5)"')
            args = []
            for a in [x for x in re.split(r"[\s,]+", m.group(2).strip()) if x]:
                kind = "angle" if m.group(1) in ("rotate", "skewX", "skewY") else "length"
                if m.group(1) == "scale" or m.group(1) == "matrix":
                    kind = "number"
                try:
                    args.append(units.convert(a, kind))
                except units.UnitError as e:
                    fail((f, ln, c + 1 + m.start(2), max(1, len(m.group(2)))), f"transform {m.group(1)}(): {e}")
            calls.append((m.group(1), args, (f, ln, c + 1 + m.start(1), len(m.group(1)))))
            pos = m.end()
    else:
        for cl in (v if isinstance(v, list) else [v]):
            if not isinstance(cl, Call):
                fail(P(cl, st), "transform must be a string or translate()/rotate()/scale() calls",
                     'transform="translate(40, 0) rotate(5)"')
            kind = "angle" if cl.name in ("rotate", "skewX", "skewY") else (
                "number" if cl.name in ("scale", "matrix") else "length")
            args = [num(x, "angle" if (cl.name == "rotate" and i == 0) else kind, cl.name, P(cl, st))
                    for i, x in enumerate(cl.args)]
            calls.append((cl.name, args, P(cl, st)))
    for name, a, w in calls:
        want = {"translate": (1, 2), "rotate": (1, 3), "scale": (1, 2), "skewX": (1, 1), "skewY": (1, 1),
                "matrix": (6, 6)}
        if name not in want:
            fail(w, f"unknown transform {name}(){dym(name, want)}", "transforms: translate rotate scale skewX skewY matrix")
        lo, hi = want[name]
        if not lo <= len(a) <= hi or (name == "rotate" and len(a) == 2):
            fail(w, f"{name}() takes {lo if lo == hi else f'{lo} or {hi}'} values, got {len(a)}")
        if name == "translate":
            N = (1, 0, 0, 1, a[0], a[1] if len(a) > 1 else 0)
        elif name == "rotate":
            r = math.radians(a[0])
            cx, cy = (a[1], a[2]) if len(a) > 2 else (0, 0)
            co, si = math.cos(r), math.sin(r)
            N = (co, si, -si, co, cx - co * cx + si * cy, cy - si * cx - co * cy)
        elif name == "scale":
            sx = a[0]
            sy = a[1] if len(a) > 1 else sx
            N = (sx, 0, 0, sy, 0, 0)
        elif name == "skewX":
            N = (1, 0, math.tan(math.radians(a[0])), 1, 0, 0)
        elif name == "skewY":
            N = (1, math.tan(math.radians(a[0])), 0, 1, 0, 0)
        else:
            N = tuple(a)
        M = compose(M, N)
    if not all(math.isfinite(x) for x in M):
        fail(where, "transform is not finite")
    return M


def compose(M, N):
    a, b, c, d, e, f = M
    A, B, Cc, D, E, F = N
    return (a * A + c * B, b * A + d * B, a * Cc + c * D, b * Cc + d * D, a * E + c * F + e, b * E + d * F + f)


def apply(M, x, y):
    a, b, c, d, e, f = M
    return a * x + c * y + e, b * x + d * y + f


def desk_to_paper(ctx, x, y):
    r = math.radians(-ctx.paper_rot)
    cx, cy = ctx.paper_about
    dx, dy = x - cx, y - cy
    return cx + dx * math.cos(r) - dy * math.sin(r), cy + dx * math.sin(r) + dy * math.cos(r)


# ------------------------------------------------------------------ strokes
def interp_of(ctx, v, st):
    out = dict(DEFAULT_INTERP)
    if v is None:
        return out
    where = P(v, st)
    items = []
    if isinstance(v, dict):
        for k, m in v.items():
            kp = getattr(v, "kpos", {}).get(k, where)
            k2 = ALIASES.get(k, k)
            if k2 == "all":
                for c in out:
                    items.append((c, m, kp))
            elif k2 not in out:
                fail(kp, f"interp: unknown channel {k!r}{dym(k, list(out) + ['az', 'rot', 'all'])}",
                     "channels: xy F z tilt az rot (or all)")
            else:
                items.append((k2, m, kp))
    else:
        items.append(("xy", v, where))
    for c, m, kp in items:
        mode = lit(m)
        w = P(m) if getattr(m, "pos", None) else kp
        if not isinstance(mode, str) or mode not in INTERP_MODES:
            fail(w, f"unknown interpolation {show(m)}{dym(mode, INTERP_MODES)}",
                 "modes: " + " ".join(sorted(INTERP_MODES)))
        if mode == "bezier" and c != "xy":
            if items and len(items) == 6:     # all=bezier: keep the others smooth
                continue
            fail(w, f"bezier interpolation is for xy only, not {c}", "use monotone or smooth for other channels")
        out[c] = mode
    return out


def _tool_defaults(ctx, tool):
    return ctx.tools.get(tool, {"params": {}})["params"]


def finish_keys(ctx, st, M, keys, chan_defaults, frame, interp, tool, kwhere):
    """keys: list of (t, {channel: float | (x, y)}, pos, kpos) -> canonical key dicts."""
    if len(keys) < 2:
        fail(st.pos, f"a stroke needs at least two keyframes, found {len(keys)}",
             "stroke { @0 x=10 y=10 F=0.2  @0.3 x=40 y=12 F=0.6 }")
    tp = _tool_defaults(ctx, tool)
    cur = {"tilt": ctx.hand["tilt"] if ctx.hand.get("_tilt_set") else tp.get("default_tilt", ctx.hand["tilt"]),
           "azimuth": ctx.hand["azimuth"], "rotation": ctx.hand["rotation"],
           "F": ctx.hand["force"] if ctx.hand["force"] is not None else tp.get("default_force", 0.5),
           "z": 0.0}
    for c, v in chan_defaults.items():
        cur[c] = v
        if c == "z" and "F" not in chan_defaults:
            cur["F"] = -1.0
        if c == "F" and "z" not in chan_defaults:
            cur["z"] = 0.0
    out, tprev, prevpos = [], None, None
    desk = frame == "desk"
    W, H = ctx.page["width"], ctx.page["height"]
    outside = None
    warned = set()
    for i, (t, k, kp, kpos) in enumerate(keys):
        kw = lambda c: kpos.get(c, kp)  # noqa: E731
        if tprev is not None and t <= tprev:
            fail(kp, f"keyframe times must increase: @{t:g} comes after @{tprev:g}",
                 "each @time is seconds from the stroke start and must be larger than the previous one")
        tprev, prevpos = t, kp
        k = dict(k)
        if i == 0 and ("x" not in k or "y" not in k):
            fail(kp, "the first keyframe must give both x and y", "@0 x=10 y=20 ...")
        if "z" in k and "F" not in k:
            k["F"] = -1.0
        if "F" in k and "z" not in k:
            k["z"] = 0.0
        if "F" in k:
            F = k["F"]
            if F < 0 and F != -1.0:
                fail(kw("F"), f"force F={F:g} N is negative", "F is >= 0; F=-1 means 'use z' (the pen height)")
            if F > F_MAX:
                fail(kw("F"), f"force F={F:g} N is beyond any hand ({F_MAX:g} N max)")
            if F > F_WARN and "F" not in warned:
                warned.add("F")
                ctx.warn(kw("F"), f"F={F:g} N is very heavy (more than {F_WARN:g} N, about 500 g on the tip)",
                         "typical: hairline 0.02-0.1 N, swell 0.5-2 N")
        if "tilt" in k:
            tl = k["tilt"]
            if not 0 <= tl < 90:
                fail(kw("tilt"), f"tilt={tl:g} deg is outside 0..90 (0 is vertical)")
            if tl >= TILT_WARN and "tilt" not in warned:
                warned.add("tilt")
                ctx.warn(kw("tilt"), f"tilt={tl:g} deg: the pen is almost lying on the paper",
                         "most tools stop touching with the tip beyond about 80 deg")
        for c in CHANNELS:
            if c in k:
                cur[c] = k[c]
            else:
                k[c] = cur[c]
        x, y = apply(M, k["x"], k["y"])
        if desk:
            x, y = desk_to_paper(ctx, x, y)
        k["x"], k["y"] = x, y
        for c in ("c1", "c2"):
            if c in k:
                cx, cy = apply(M, *k[c])
                if desk:
                    cx, cy = desk_to_paper(ctx, cx, cy)
                k[c] = [round(cx, 6), round(cy, 6)]
        k["azimuth"] = k["azimuth"] - ctx.paper_rot
        if outside is None and (k["F"] >= 0 or k["z"] <= 0) and not (
                -1e-6 <= x <= W + 1e-6 and -1e-6 <= y <= H + 1e-6):
            outside = (x, y, kp)
        k["_pos"] = kp
        k["t"] = t
        out.append(k)
    t0 = out[0]["t"]
    res = []
    for k in out:
        r = {"t": round(k["t"] - t0, 9)}
        for c in CHANNELS:
            r[c] = round(k[c], 6)
        for c in ("c1", "c2"):
            if c in k:
                r[c] = k[c]
        res.append(r)
    if outside is not None:
        x, y, kp = outside
        ctx.warn(kp, f"stroke goes outside the sheet (at x={x:.1f} y={y:.1f} mm; the sheet is {W:g}x{H:g} mm)",
                 "ink off the sheet is lost")
    # speed check between keys (pen down)
    for a, b, k in zip(res, res[1:], out[1:]):
        dt = b["t"] - a["t"]
        d = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        if dt > 0 and d / dt > SPEED_WARN and (b["F"] >= 0 or b["z"] <= 0):
            ctx.warn(k["_pos"], f"pen speed {d / dt / 1000:.1f} m/s between keys is faster than a hand "
                                f"(more than {SPEED_WARN / 1000:g} m/s)", "check the key times (seconds) and units")
            break
    if interp["xy"] == "bezier":
        _fill_bezier(res, st, ctx)
    else:
        if any("c1" in k or "c2" in k for k in res):
            ctx.warn(kwhere, "c1/c2 control points are ignored unless interp=bezier")
            for k in res:
                k.pop("c1", None)
                k.pop("c2", None)
    if interp["xy"] == "step":
        ctx.warn(kwhere, "interp xy=step makes the pen jump between keys", "use linear for straight segments")
    return res


def _fill_bezier(res, st, ctx):
    """Give every segment explicit handles: missing ones are the Catmull-Rom
    equivalents (c1 = P0 + m0*h/3, c2 = P1 - m1*h/3), so the curve is the same
    as catmull until you move a handle."""
    n = len(res)
    if "c1" in res[0] or "c2" in res[0]:
        res[0].pop("c1", None)
        res[0].pop("c2", None)
    ts = [k["t"] for k in res]
    for j, c in enumerate("xy"):
        v = [k[c] for k in res]
        m = [0.0] * n
        for i in range(n):
            if 0 < i < n - 1:
                m[i] = (v[i + 1] - v[i - 1]) / max(ts[i + 1] - ts[i - 1], 1e-12)
            elif i == 0:
                m[i] = (v[1] - v[0]) / max(ts[1] - ts[0], 1e-12)
            else:
                m[i] = (v[-1] - v[-2]) / max(ts[-1] - ts[-2], 1e-12)
        for i in range(1, n):
            h = ts[i] - ts[i - 1]
            if "c1" not in res[i] or len(res[i]["c1"]) == 1:
                res[i].setdefault("_c1", [None, None])[j] = round(v[i - 1] + m[i - 1] * h / 3, 6)
            if "c2" not in res[i] or len(res[i]["c2"]) == 1:
                res[i].setdefault("_c2", [None, None])[j] = round(v[i] - m[i] * h / 3, 6)
    for k in res[1:]:
        for c in ("c1", "c2"):
            if "_" + c in k:
                if c not in k:
                    k[c] = k["_" + c]
                del k["_" + c]


def convert_keys(ctx, st, scope, raw):
    """raw stroke keys from the parser -> (t, {ch: float}, pos, kpos)."""
    out = []
    for item in raw:
        _, kt, kp, kpos_at, kpos = item
        t = num(ev(ctx, kt, scope), "time", "keyframe time", kpos_at)
        k, kposm = {}, {}
        for name, v in kp.items():
            c = ALIASES.get(name, name)
            where = kpos.get(name, kpos_at)
            if c not in KEY_CHANNELS:
                fail(where, f"unknown keyframe channel {name!r}{dym(name, list(KEY_CHANNELS) + list(ALIASES))}",
                     "channels: x y z F tilt az rot c1 c2  (aliases: force pressure azimuth rotation)")
            if c in k:
                fail(where, f"channel {c} given twice in one keyframe")
            val = ev(ctx, v, scope)
            if c in ("c1", "c2"):
                k[c] = xy(val, c, where)
            else:
                k[c] = num(val, CH_KIND[c], c, where)
            kposm[c] = where
        out.append((t, k, kpos_at, kposm))
    return out


def table_keys(ctx, st, scope, props):
    cols_v = ev(ctx, props.pop("cols"), scope) if "cols" in props else None
    rows_v = ev(ctx, props.pop("rows"), scope) if "rows" in props else None
    where = st.ppos.get("cols", st.pos)
    if cols_v is None or rows_v is None:
        fail(st.ppos.get("rows", where), "the table form needs both cols=(...) and rows=[...]",
             "stroke cols=(t, x, y, F) rows=[0 10 10 0.1  0.2 30 12 0.8] { }")
    if not isinstance(cols_v, tuple):
        cols_v = (cols_v,)
    cols = []
    for c in cols_v:
        nm = c.name if isinstance(c, Ident) else None
        if nm is None:
            fail(P(c, st), f"cols: expected channel names, found {show(c)}")
        nm = ALIASES.get(nm, nm)
        if nm not in ("t",) + CHANNELS:
            fail(P(c, st), f"cols: unknown channel {nm!r}{dym(nm, ('t',) + CHANNELS)}",
                 "columns: t x y z F tilt az rot")
        if nm in cols:
            fail(P(c, st), f"cols: channel {nm} listed twice")
        cols.append(nm)
    if "t" not in cols:
        fail(where, "cols must include t (the key time)", "cols=(t, x, y, F)")
    if not isinstance(rows_v, list):
        fail(P(rows_v, st), "rows must be a list of numbers: rows=[0 10 10  0.2 30 12]")
    if len(rows_v) % len(cols):
        fail(P(rows_v, st), f"rows has {len(rows_v)} numbers, not a multiple of the {len(cols)} columns "
             f"({', '.join(cols)})", f"each row gives {len(cols)} values")
    out = []
    rw = P(rows_v, st)
    for r in range(0, len(rows_v), len(cols)):
        k, kposm = {}, {}
        t = None
        for j, c in enumerate(cols):
            v = rows_v[r + j]
            w = P(v) if getattr(v, "pos", None) else rw
            x = num(v, CH_KIND[c], f"rows column {c}", w)
            if c == "t":
                t = x
            else:
                k[c] = x
                kposm[c] = w
        out.append((t, k, P(rows_v[r]) if getattr(rows_v[r], "pos", None) else rw, kposm))
    return out


def stroke_props(ctx, st, scope, allowed):
    props, pw = {}, {}
    for k, v in st.props.items():
        k2 = ALIASES.get(k, k)
        if k2 not in allowed:
            fail(st.ppos.get(k, st.pos), f"unknown {st.kw} property {k!r}{dym(k, allowed)}",
                 f"{st.kw} properties: " + " ".join(allowed))
        props[k2] = v
        pw[k2] = st.ppos.get(k, st.pos)
    return props, pw


def resolve_tool(ctx, st, scope, props, pw):
    tool = name_of(ev(ctx, props.pop("tool"), scope), "tool", pw["tool"]) if "tool" in props else ctx.cur_tool
    if tool is None:
        fail(st.pos, f"{st.kw}: no tool is in hand",
             "define one (tool g = nikko-g), load it (dip g black) or name it: stroke tool=g { ... }")
    need(ctx, "tool", tool, pw.get("tool", st.pos), st.kw)
    return tool


def event_time(ctx, props, pw, scope, default):
    if "at" in props:
        t = num(ev(ctx, props.pop("at"), scope), "time", "at", pw["at"])
        if t < ctx.T - 1e-9:
            fail(pw["at"], f"at={t:g}s is before the current clock ({ctx.T:g}s)",
                 "events happen in order; use a later time, or omit at=")
        return t
    return default


def emit_stroke(ctx, st, scope, props, pw, keys, interp, tool, kind):
    ink = name_of(ev(ctx, props.pop("ink"), scope), "ink", pw["ink"]) if "ink" in props else (ctx.cur_ink or "")
    if "ink" in pw and ink:
        need(ctx, "ink", ink, pw["ink"], kind)
    ttype = ctx.tools[tool]["type"]
    if ctx.loaded.get(tool) is None:
        ctx.warn(st.pos, f"tool {tool!r} was never dipped or refilled: it draws dry",
                 f"load it first: {'refill' if ttype in CARTRIDGE_TYPES else 'dip'} {tool} INK")
    elif ink and ink != ctx.loaded.get(tool):
        ctx.warn(pw.get("ink", st.pos), f"{kind} says ink={ink} but {tool} holds {ctx.loaded[tool]}",
                 f"the tool draws with what it was loaded with; dip {tool} {ink} to change")
    elif tool in ctx.emptied:
        ctx.warn(st.pos, f"tool {tool!r} was wiped clean: it draws (almost) dry", f"reload it: dip {tool} INK")
    if ctx.loaded.get(tool) is not None and ttype in DRY_AFTER and tool not in ctx.dry_warned:
        idle = ctx.T - ctx.load_t.get(tool, ctx.T)
        if idle > DRY_AFTER[ttype]:
            ctx.dry_warned.add(tool)
            ctx.warn(st.pos, f"the ink on {tool!r} has been drying for {idle:.0f}s since it was loaded: "
                             f"a {ttype} is probably dry by now", f"dip {tool} again before this {kind}")
    if ctx.tools[tool]["params"].get("reservoir", 1) <= 0:
        ctx.warn(st.pos, f"tool {tool!r} has reservoir=0: it cannot hold ink")
    ctx.cur_tool = tool
    gap = num(ev(ctx, props.pop("gap"), scope), "time", "gap", pw["gap"]) if "gap" in props else ctx.hand["lift"]
    if gap < 0:
        fail(pw["gap"], f"gap={gap:g}s is negative", "gap is the pen-up time before the stroke")
    t0 = event_time(ctx, props, pw, scope, ctx.T + gap)
    seed = props.pop("seed", None)
    e = {"op": "stroke", "t": round(t0, 9), "tool": tool, "ink": ctx.loaded.get(tool) or ink,
         "interp": interp, "keys": keys}
    if seed is not None:
        e["seed"] = int(num(ev(ctx, seed, scope), "count", "seed", pw["seed"]))
    ctx.events.append(e)
    ctx.T = t0 + keys[-1]["t"]
    ctx.stroke_seen = True


def chan_defaults_of(ctx, props, pw, scope):
    d = {}
    for c in ("F", "z", "tilt", "azimuth", "rotation"):
        if c in props:
            d[c] = num(ev(ctx, props.pop(c), scope), CH_KIND[c], c, pw[c])
    return d


def frame_of(ctx, props, pw, scope):
    if "frame" not in props:
        return "paper"
    f = lit(ev(ctx, props.pop("frame"), scope))
    if f not in ("paper", "desk"):
        fail(pw["frame"], f"frame must be paper or desk, found {f!r}")
    return f


def compile_stroke(ctx, st, scope, M):
    props, pw = stroke_props(ctx, st, scope, STROKE_PROPS)
    keys = []
    if "cols" in props or "rows" in props:
        keys += table_keys(ctx, st, scope, props)
    keys += convert_keys(ctx, st, scope, st.body or [])
    if len(keys) < 2:
        fail(st.pos, f"a stroke needs at least two keyframes, found {len(keys)}",
             "stroke { @0 x=10 y=10 F=0.2  @0.3 x=40 y=12 F=0.6 }")
    tool = resolve_tool(ctx, st, scope, props, pw)
    interp = interp_of(ctx, ev(ctx, props.pop("interp"), scope) if "interp" in props else None, st)
    frame = frame_of(ctx, props, pw, scope)
    defaults = chan_defaults_of(ctx, props, pw, scope)
    keys = finish_keys(ctx, st, M, keys, defaults, frame, interp, tool, st.pos)
    emit_stroke(ctx, st, scope, props, pw, keys, interp, tool, "stroke")


def compile_path(ctx, st, scope, M):
    if not st.args or not isinstance(st.args[0], str):
        fail(st.pos, 'path needs an SVG path string: path "M 10 10 L 50 10" ...',
             'path data is a quoted string of M L H V C S Q T A Z commands, in mm')
    d = str(st.args[0])
    props, pw = stroke_props(ctx, st, scope, PATH_PROPS)
    tool = resolve_tool(ctx, st, scope, props, pw)
    try:
        pts, corners = svgpath.sample_ex(d, step=0.25)
    except svgpath.PathError as e:
        f, ln, c, n = P(st.args[0], st)
        raw = SOURCE_LINE(f, ln)
        off = e.offset
        col = c + 1 + off if raw is not None and "\\" not in d and "\n" not in d else c
        fail((f, ln, col, 1), f"path: {e}",
             'one path is one pen-down stroke: "M x y" then L H V C S Q T A Z (lowercase = relative)')
    if len(pts) < 2:
        fail(P(st.args[0], st), "path has a single point", "a path needs at least one drawing command after M")
    s = [0.0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        s.append(s[-1] + math.hypot(x1 - x0, y1 - y0))
    L = s[-1]
    if L < 1e-6:
        fail(P(st.args[0], st), "path has zero length", "for a dot, use a stroke with two keys at the same place")
    interp = interp_of(ctx, ev(ctx, props.pop("interp"), scope) if "interp" in props else None, st)
    frame = frame_of(ctx, props, pw, scope)
    has_dur = "duration" in props
    if "speed" in props:
        sp, rel = profile(ev(ctx, props.pop("speed"), scope), "speed", "speed", pw["speed"])
    else:
        sp, rel = (lambda u, v=ctx.hand["speed"]: v), False
    if rel and not has_dur:
        base_sp = ctx.hand["speed"]
        sp = (lambda u, f=sp: f(u) * base_sp)
    t = [0.0]
    for i in range(1, len(pts)):
        u = s[i] / L
        v = max(sp(u), 1e-3)
        t.append(t[-1] + (s[i] - s[i - 1]) / v)
    if has_dur:
        D = num(ev(ctx, props.pop("duration"), scope), "time", "duration", pw["duration"])
        if D <= 0:
            fail(pw["duration"], f"duration={D:g}s must be positive")
        t = [ti * D / max(t[-1], 1e-12) for ti in t]
    if t[-1] > 1e5:
        fail(st.pos, f"path takes {t[-1]:.0f}s to draw", "check speed= (mm/s) and duration=")
    chans = {}
    for c in ("F", "z", "tilt", "azimuth", "rotation"):
        if c in props:
            chans[c], _ = profile(ev(ctx, props.pop(c), scope), CH_KIND[c], c, pw[c])
    cset = set(corners)
    raw, last = [], -1e9
    for i, (x, y) in enumerate(pts):
        if s[i] - last >= 0.5 or i == len(pts) - 1 or i in cset:
            u = s[i] / L
            k = {"x": x, "y": y}
            for c, f in chans.items():
                k[c] = f(u)
            raw.append([t[i], k, st.pos, {}])
            last = s[i]
    if len(raw) >= 2 and raw[-1][0] <= raw[-2][0]:
        raw[-1][0] = raw[-2][0] + 1e-4
    for i in range(1, len(raw)):
        if raw[i][0] <= raw[i - 1][0]:
            raw[i][0] = raw[i - 1][0] + 1e-6
    keys = finish_keys(ctx, st, M, [tuple(r) for r in raw], {}, frame, interp, tool, st.pos)
    emit_stroke(ctx, st, scope, props, pw, keys, interp, tool, "path")


def SOURCE_LINE(f, ln):
    from .lexer import SOURCES
    lines = SOURCES.get(f)
    return lines[ln - 1] if lines and 0 < ln <= len(lines) else None


# --------------------------------------------------------------- statements
def _props(ctx, st, scope, allowed, what=None):
    out, pw = {}, {}
    for k, v in st.props.items():
        k2 = ALIASES.get(k, k) if st.kw == "hand" else k
        if k2 not in allowed:
            kp = st.ppos.get(k, st.pos)
            hint = f"{what or st.kw} properties: " + " ".join(allowed)
            if kp[1] != st.line:
                hint += (f"; note: '{k}=' is on line {kp[1]} but continues the '{st.kw}' statement of line "
                         f"{st.line} (newlines do not end statements)")
            fail(kp, f"unknown {what or st.kw} property {k!r}{dym(k, allowed)}", hint)
        out[k2] = ev(ctx, v, scope)
        pw[k2] = st.ppos.get(k, st.pos)
    return out, pw


def _range(x, lo, hi, what, where, unit=""):
    if not lo <= x <= hi:
        fail(where, f"{what}={x:g}{unit} is outside {lo:g}..{hi:g}{unit}")
    return x


def _compat(ctx, st, tool, ink, verb):
    ttype = ctx.tools[tool]["type"]
    visc = ctx.inks[ink]["params"].get("viscosity", 10)
    if verb == "dip" and ttype in CARTRIDGE_TYPES:
        ctx.warn(st.pos, f"a {ttype} is not dipped: use 'refill {tool} {ink}'")
    if verb == "refill" and ttype in DIP_TYPES:
        ctx.warn(st.pos, f"a {ttype} is dipped, not refilled: use 'dip {tool} {ink}'")
    if ttype == "ballpoint" and visc < 1000:
        ctx.warn(st.pos, f"a ballpoint needs a paste ink (viscosity >= 1000 mPa*s); {ink} is {visc:g} mPa*s: "
                         "it will flood and blot", "use ink = ballpoint-paste")
    elif ttype == "rollerball" and visc > 5000:
        ctx.warn(st.pos, f"{ink} ({visc:g} mPa*s) is too thick for a rollerball: it will skip and starve",
                 "use gel or a liquid ink")
    elif ttype not in ("ballpoint", "rollerball") and visc > 300:
        ctx.warn(st.pos, f"{ink} ({visc:g} mPa*s) is too thick to flow through a {ttype}",
                 "dip pens, brushes, felts and technical pens need liquid ink (india, sumi, iron-gall, fineliner-pigment)")


def exec_stmt(ctx, st, scope, M):
    kw = st.kw
    if kw in ("nib", "include", "at", "let", "macro") and st.props:
        _props(ctx, st, scope, ())
    if kw == "nib":
        v = num(ev(ctx, st.args[0], scope), "number", "nib version", st.pos) if st.args else None
        if v is None or v != NIB_VERSION:
            fail(P(st.args[0], st) if st.args else st.pos, f"unsupported NIB version {v if v is None else f'{v:g}'}",
                 f"this compiler reads 'nib {NIB_VERSION}'")
        ctx.version_seen = True
        return
    if kw == "page":
        if ctx.events:
            fail(st.pos, "page must come before the first event (dip, stroke, wait, ...)")
        p, pw = _props(ctx, st, scope, ("size", "orientation", "dpi", "seed", "title", "author", "episode",
                                         "panel", "settle"))
        if "size" in p:
            v = p["size"]
            if isinstance(v, (Ident, PStr)):
                name = lit(v)
                if name not in PAGE_SIZES:
                    fail(P(v, st) if getattr(v, "pos", None) else pw["size"],
                         f"unknown page size {name!r}{dym(name, PAGE_SIZES)}",
                         "use " + " ".join(PAGE_SIZES) + " or (w, h) such as (90mm, 50mm)")
                ctx.page["width"], ctx.page["height"] = map(float, PAGE_SIZES[name])
            else:
                w, h = xy(v, "size", pw["size"])
                if not (0 < w <= 2000 and 0 < h <= 2000):
                    fail(pw["size"], f"page size {w:g}x{h:g} mm: each side must be 0..2000 mm")
                ctx.page["width"], ctx.page["height"] = w, h
        if "orientation" in p:
            o = lit(p["orientation"])
            if o not in ("portrait", "landscape"):
                fail(pw["orientation"], f"orientation must be portrait or landscape{dym(o, ('portrait', 'landscape'))}")
            w, h = ctx.page["width"], ctx.page["height"]
            if (o == "landscape") == (w < h):
                ctx.page["width"], ctx.page["height"] = h, w
        if "dpi" in p:
            ctx.page["dpi"] = _range(num(p["dpi"], "number", "dpi", pw["dpi"]), 50, 2400, "dpi", pw["dpi"])
        if "seed" in p:
            ctx.page["seed"] = int(_range(num(p["seed"], "count", "seed", pw["seed"]), 0, 2 ** 63 - 1,
                                          "seed", pw["seed"]))
        for k in ("title", "author", "episode", "panel"):
            if k in p:
                ctx.page[k] = jsonable(p[k])
        if "settle" in p:
            ctx.settle = _range(num(p["settle"], "time", "settle", pw["settle"]), 0, 1e6, "settle", pw["settle"], "s")
        return
    if kw in ("paper", "ink", "tool"):
        try:
            define(ctx, st, scope)
        except (NibError, _Poisoned):
            ctx.poisoned.add((kw, st.name))
            raise
        return
    if kw == "use":
        p, pw = _props(ctx, st, scope, ("paper", "tool", "ink"))
        for k, v in p.items():
            name = name_of(v, f"use {k}", pw[k])
            need(ctx, k, name, pw[k], "use")
            if k == "paper":
                if ctx.stroke_seen:
                    fail(pw[k], "the sheet must be chosen before the first stroke")
                ctx.sheet = name
            elif k == "tool":
                ctx.cur_tool = name
            else:
                ctx.cur_ink = name
        return
    if kw in ("dip", "refill"):
        a = [ev(ctx, x, scope) for x in st.args]
        allowed = ("tool", "ink", "depth", "dwell", "wipe", "at") if kw == "dip" else \
            ("tool", "ink", "amount", "dwell", "depth", "wipe", "at")
        p, pw = _props(ctx, st, scope, allowed)
        tool = name_of(a[0], kw, st.pos) if len(a) > 0 else ctx.cur_tool
        ink = name_of(a[1], kw, st.pos) if len(a) > 1 else ctx.cur_ink
        tw = P(st.args[0], st) if a else st.pos
        iw = P(st.args[1], st) if len(a) > 1 else st.pos
        if "tool" in p:
            tool, tw = name_of(p.pop("tool"), kw, pw["tool"]), pw["tool"]
        if "ink" in p:
            ink, iw = name_of(p.pop("ink"), kw, pw["ink"]), pw["ink"]
        if tool is None:
            fail(st.pos, f"{kw}: which tool?", f"{kw} TOOL INK, e.g. {kw} g black")
        if ink is None:
            fail(st.pos, f"{kw}: which ink?", f"{kw} {tool} INK, e.g. {kw} {tool} black")
        need(ctx, "tool", tool, tw, kw)
        need(ctx, "ink", ink, iw, kw)
        ctx.cur_tool, ctx.cur_ink = tool, ink
        e = {"op": kw, "tool": tool, "ink": ink}
        if kw == "dip":
            e["depth"] = _range(num(p.pop("depth", Q(3, "mm")), "length", "depth", pw.get("depth")), 0, 100,
                                "depth", pw.get("depth", st.pos), " mm")
            e["dwell"] = _range(num(p.pop("dwell", Q(0.4, "s")), "time", "dwell", pw.get("dwell")), 0, 3600,
                                "dwell", pw.get("dwell", st.pos), " s")
            e["wipe"] = _range(num(p.pop("wipe", Q(0.3)), "ratio", "wipe", pw.get("wipe")), 0, 1,
                               "wipe", pw.get("wipe", st.pos))
        else:
            e["depth"] = _range(num(p.pop("depth", Q(0)), "length", "depth", pw.get("depth")), 0, 100,
                                "depth", pw.get("depth", st.pos), " mm")
            e["dwell"] = _range(num(p.pop("dwell", Q(1, "s")), "time", "dwell", pw.get("dwell")), 0, 3600,
                                "dwell", pw.get("dwell", st.pos), " s")
            e["wipe"] = _range(num(p.pop("wipe", Q(0)), "ratio", "wipe", pw.get("wipe")), 0, 1,
                               "wipe", pw.get("wipe", st.pos))
            e["amount"] = num(p.pop("amount", Q(-1)), "volume", "amount", pw.get("amount"))
        t = event_time(ctx, p, pw, scope, ctx.T + ctx.hand["travel"])
        e = {"op": kw, "t": round(t, 9), **{k: v for k, v in e.items() if k != "op"}}
        ctx.T = t + e["dwell"]
        ctx.loaded[tool] = ink
        ctx.load_t[tool] = ctx.T
        ctx.emptied.discard(tool)
        ctx.dry_warned.discard(tool)
        _compat(ctx, st, tool, ink, kw)
        ctx.events.append(e)
        return
    if kw == "wipe":
        p, pw = _props(ctx, st, scope, ("tool", "amount", "at"))
        tool = name_of(ev(ctx, st.args[0], scope), "wipe", P(st.args[0], st)) if st.args else ctx.cur_tool
        if "tool" in p:
            tool = name_of(p.pop("tool"), "wipe", pw["tool"])
        if tool is None:
            fail(st.pos, "wipe: which tool?", "wipe TOOL amount=0.5")
        need(ctx, "tool", tool, P(st.args[0], st) if st.args else pw.get("tool", st.pos), "wipe")
        amt = _range(num(p.pop("amount", Q(0.5)), "ratio", "amount", pw.get("amount")), 0, 1, "amount",
                     pw.get("amount", st.pos))
        t = event_time(ctx, p, pw, scope, ctx.T)
        ctx.T = t
        if amt >= 1:
            ctx.emptied.add(tool)
        ctx.events.append({"op": "wipe", "t": round(t, 9), "tool": tool, "amount": amt})
        return
    if kw == "wait":
        if not st.args:
            fail(st.pos, "wait needs a duration", "wait 2s")
        p, pw = _props(ctx, st, scope, ("at",))
        dt = num(ev(ctx, st.args[0], scope), "time", "wait", P(st.args[0], st))
        _range(dt, 0, 1e7, "wait", P(st.args[0], st), " s")
        t = event_time(ctx, p, pw, scope, ctx.T)
        ctx.events.append({"op": "wait", "t": round(t, 9), "dt": dt})
        ctx.T = t + dt
        return
    if kw == "at":
        if not st.args:
            fail(st.pos, "at needs an absolute time", "at 12s")
        t = num(ev(ctx, st.args[0], scope), "time", "at", P(st.args[0], st))
        if t < ctx.T - 1e-9:
            fail(P(st.args[0], st), f"at {t:g}s is before the current clock ({ctx.T:g}s)",
                 "'at' only moves time forward; use 'wait' for a relative pause")
        if t > ctx.T + 1e-12:
            ctx.events.append({"op": "wait", "t": round(ctx.T, 9), "dt": t - ctx.T})
        ctx.T = max(ctx.T, t)
        return
    if kw == "blot":
        p, pw = _props(ctx, st, scope, ("rect", "pressure", "dwell", "absorbency", "at"))
        r = p.pop("rect", None)
        if r is None:
            fail(st.pos, "blot needs rect=(x, y, w, h)", "blot rect=(10, 10, 40, 20) pressure=0.02MPa dwell=1s")
        if not isinstance(r, tuple) or len(r) != 4:
            fail(pw["rect"], f"rect must be (x, y, w, h), found {show(r)}")
        rect = [num(x, "length", "rect", pw["rect"]) for x in r]
        if rect[2] <= 0 or rect[3] <= 0:
            fail(pw["rect"], "rect width and height must be positive")
        cs = [apply(M, rect[0] + dx, rect[1] + dy) for dx in (0, rect[2]) for dy in (0, rect[3])]
        x0, y0 = min(c[0] for c in cs), min(c[1] for c in cs)
        x1, y1 = max(c[0] for c in cs), max(c[1] for c in cs)
        if M[1] == 0 and M[2] == 0 and M[0] == 1 and M[3] == 1:
            bx = [x0, y0, rect[2], rect[3]]
        else:
            bx = [round(x0, 6), round(y0, 6), round(x1 - x0, 6), round(y1 - y0, 6)]
        e = {"op": "blot", "t": 0.0, "rect": bx,
             "pressure": _range(num(p.pop("pressure", Q(0.02, "MPa")), "pressure", "pressure", pw.get("pressure")),
                                0, 10, "pressure", pw.get("pressure", st.pos), " MPa"),
             "dwell": _range(num(p.pop("dwell", Q(1, "s")), "time", "dwell", pw.get("dwell")), 0, 3600, "dwell",
                             pw.get("dwell", st.pos), " s"),
             "absorbency": _range(num(p.pop("absorbency", Q(1)), "ratio", "absorbency", pw.get("absorbency")),
                                  0, 10, "absorbency", pw.get("absorbency", st.pos))}
        t = event_time(ctx, p, pw, scope, ctx.T + ctx.hand["travel"])
        e["t"] = round(t, 9)
        ctx.T = t + e["dwell"]
        ctx.events.append(e)
        return
    if kw == "rotate-paper":
        p, pw = _props(ctx, st, scope, ("about", "to", "at"))
        ang = num(ev(ctx, st.args[0], scope), "angle", "angle", P(st.args[0], st)) if st.args else None
        if "to" in p:
            if ang is not None:
                fail(pw["to"], "give either an angle or to=, not both")
            ang = num(p.pop("to"), "angle", "to", pw["to"]) - ctx.paper_rot
        if ang is None:
            fail(st.pos, "rotate-paper needs an angle", "rotate-paper 30deg  or  rotate-paper to=0deg")
        if "about" in p:
            ctx.paper_about = xy(p.pop("about"), "about", pw["about"])
        t = event_time(ctx, p, pw, scope, ctx.T)
        ctx.paper_rot += ang
        ctx.events.append({"op": "rotate-paper", "t": round(t, 9), "angle": ang,
                           "total": ctx.paper_rot, "about": list(ctx.paper_about)})
        ctx.T = t + 1.0
        return
    if kw == "hand":
        kinds = {"tilt": "angle", "azimuth": "angle", "rotation": "angle", "F": "force",
                 "lift": "time", "travel": "time", "speed": "speed"}
        p, pw = _props(ctx, st, scope, tuple(kinds) + ("handed",))
        for k, v in p.items():
            if k == "handed":
                h = lit(v)
                if h not in ("right", "left"):
                    fail(pw[k], f"handed must be right or left, found {show(v)}")
                ctx.hand["azimuth"] = 30.0 if h == "right" else 150.0
                continue
            x = num(v, kinds[k], k, pw[k])
            if k == "tilt":
                _range(x, 0, 89.999, "tilt", pw[k], " deg")
                if x >= TILT_WARN:
                    ctx.warn(pw[k], f"hand tilt={x:g} deg: the pen is almost lying on the paper")
                ctx.hand["_tilt_set"] = True
            if k == "F":
                _range(x, 0, F_MAX, "F", pw[k], " N")
                if x > F_WARN:
                    ctx.warn(pw[k], f"hand F={x:g} N is very heavy (more than {F_WARN:g} N)")
            if k in ("lift", "travel"):
                _range(x, 0, 3600, k, pw[k], " s")
            if k == "speed":
                _range(x, 0.01, 1e5, k, pw[k], " mm/s")
                if x > SPEED_WARN:
                    ctx.warn(pw[k], f"hand speed {x / 1000:g} m/s is faster than a hand (> {SPEED_WARN / 1000:g} m/s)")
            ctx.hand["force" if k == "F" else k] = x
        return
    if kw == "seed":
        if not st.args:
            fail(st.pos, "seed needs a number", "seed 42")
        p, pw = _props(ctx, st, scope, ("at",))
        sv = int(_range(num(ev(ctx, st.args[0], scope), "count", "seed", P(st.args[0], st)), 0, 2 ** 63 - 1,
                        "seed", P(st.args[0], st)))
        t = event_time(ctx, p, pw, scope, ctx.T)
        ctx.T = t
        ctx.rand_salt = sv
        ctx.rand_n = 0
        ctx.events.append({"op": "seed", "t": round(t, 9), "seed": sv})
        return
    if kw == "meta":
        ctx.page.setdefault("meta", {}).update({k: jsonable(ev(ctx, v, scope)) for k, v in st.props.items()})
        return
    if kw == "let":
        if st.name in ("now", "page_w", "page_h", "pi"):
            fail(st.npos or st.pos, f"${st.name} is built in and cannot be redefined")
        scope.vars[st.name] = ev(ctx, st.args[0], scope)
        return
    if kw == "macro":
        if st.name in KEYWORDS:
            fail(st.npos or st.pos, f"'{st.name}' is a keyword")
        scope.macros[st.name] = (st, scope)
        return
    if kw == "call":
        try:
            m, mscope = scope.macro(st.name)
        except KeyError:
            fail(st.npos or st.pos, f"call of undefined macro {st.name!r}{dym(st.name, scope.visible('macros'))}",
                 "define it before calling it: macro NAME(a, b=1) { ... }")
        names = [pn for pn, _ in m.params]
        if len(st.args) > len(names):
            fail(P(st.args[len(names)], st), f"macro {st.name} takes {len(names)} argument"
                 f"{'s' if len(names) != 1 else ''} ({', '.join(names) or 'none'}), got {len(st.args)}")
        for k in st.props:
            if k not in names:
                fail(st.ppos.get(k, st.pos), f"macro {st.name} has no parameter {k!r}{dym(k, names)}",
                     f"parameters: {', '.join(names) or 'none'}")
        local = Scope(mscope)
        for i, (pn, dv) in enumerate(m.params):
            if pn in st.props:
                if i < len(st.args):
                    fail(st.ppos.get(pn, st.pos), f"argument {pn!r} given both by position and by name")
                local.vars[pn] = ev(ctx, st.props[pn], scope)
            elif i < len(st.args):
                local.vars[pn] = ev(ctx, st.args[i], scope)
            elif dv is not None:
                local.vars[pn] = ev(ctx, dv, mscope)
            else:
                fail(st.pos, f"macro {st.name}: missing argument {pn!r}",
                     f"call {st.name}({', '.join(names)})")
        if ctx.macro_depth >= MAX_MACRO_DEPTH:
            fail(st.pos, f"macro recursion deeper than {MAX_MACRO_DEPTH} (in {st.name})")
        ctx.macro_depth += 1
        ctx.trace.append(f"in macro {st.name}, called at {st.file}:{st.line}:{st.col}")
        try:
            run(ctx, m.body, local, M)
        finally:
            ctx.trace.pop()
            ctx.macro_depth -= 1
        return
    if kw == "repeat":
        n = num(ev(ctx, st.args[0], scope), "count", "repeat count", P(st.args[0], st))
        if n < 0 or n > 100_000:
            fail(P(st.args[0], st), f"repeat count {n:g} is outside 0..100000")
        if st.props:
            k = next(iter(st.props))
            fail(st.ppos.get(k, st.pos), f"repeat takes no properties (found {k}=)", "repeat 10 as i { ... }")
        for i in range(int(n)):
            local = Scope(scope)
            if st.name:
                local.vars[st.name] = Q(float(i), "", st.npos)
            ctx.trace.append(f"in repeat iteration {i}, at {st.file}:{st.line}:{st.col}")
            try:
                run(ctx, st.body, local, M)
            finally:
                ctx.trace.pop()
        return
    if kw == "group":
        p, pw = _props(ctx, st, scope, ("transform",))
        N = M
        if "transform" in p:
            N = compose(M, tf_parse(p["transform"], st))
        run(ctx, st.body, Scope(scope), N)
        return
    if kw == "include":
        if not st.args:
            fail(st.pos, 'include needs a file name: include "tools.nib"')
        name = lit(ev(ctx, st.args[0], scope))
        if not isinstance(name, str):
            fail(P(st.args[0], st), 'include needs a quoted file name: include "tools.nib"')
        path = find_include(ctx, st, name)
        key = str(path.resolve())
        if key in ctx.include_stack:
            chain = " -> ".join(Path(p).name for p in ctx.include_stack + [key])
            fail(P(st.args[0], st), f"recursive include: {chain}", "an include may not include itself, directly or not")
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            fail(P(st.args[0], st), f"include {name!r}: {e}")
        ctx.include_stack.append(key)
        ctx.trace.append(f"included from {st.file}:{st.line}:{st.col}")
        try:
            try:
                stmts = parse(text, str(path))
            except NibError as e:
                ctx.add(e.errors)
                return
            run(ctx, stmts, scope, M)
        finally:
            ctx.trace.pop()
            ctx.include_stack.pop()
        return
    if kw == "stroke":
        compile_stroke(ctx, st, scope, M)
        return
    if kw == "path":
        compile_path(ctx, st, scope, M)
        return
    fail(st.pos, f"statement {kw!r} not implemented")


def find_include(ctx, st, name):
    dirs = []
    if name.startswith("std/"):
        cands = [STDLIB / name[4:]]
        dirs = [STDLIB]
    else:
        here = Path(st.file).parent if not st.file.startswith("<") else Path.cwd()
        dirs = [here] + [Path(p) for p in os.environ.get("INKWELL_PATH", "").split(os.pathsep) if p] + [STDLIB]
        cands = [d / name for d in dirs]
    for c in cands:
        if c.is_file():
            return c
    known = []
    for d in dirs:
        try:
            known += [("std/" + p.name if d == STDLIB else p.name) for p in d.glob("*.nib")]
        except OSError:
            pass
    fail(P(st.args[0], st), f"include: cannot find {name!r}{dym(name, known)}",
         "searched: " + ", ".join(str(d) for d in dirs) + " (set INKWELL_PATH to add directories)")


def run(ctx, stmts, scope, M):
    for st in stmts:
        ctx.expansions += 1
        if ctx.expansions > MAX_EXPANSION:
            ctx.add([Diag(f"more than {MAX_EXPANSION} statements after expanding macros and repeats",
                          st.file, st.line, st.col, "reduce repeat counts or macro recursion")])
            raise _Abort()
        try:
            exec_stmt(ctx, st, scope, M)
        except NibError as e:
            ctx.add(e.errors)
        except _Poisoned:
            pass
        except (_Abort, KeyboardInterrupt):
            raise
        except RecursionError:
            ctx.add([Diag("nesting too deep", st.file, st.line, st.col)])
            raise _Abort()
        except Exception as e:          # safety net: never crash, always point somewhere
            ctx.add([Diag(f"internal compiler error: {type(e).__name__}: {e}", st.file, st.line, st.col,
                          "please report this; meanwhile simplify this statement")])


def compile_text(text: str, file: str = "<nib>", *, providence=None) -> dict:
    from ..providence import resolve
    ctx = Ctx(file)
    ctx.providence = resolve(providence)
    ctx.rand_salt = None
    stmts = parse(text, file)
    ctx.include_stack.append(str(Path(file).resolve()) if not file.startswith("<") else file)
    root = Scope()
    if not stmts or stmts[0].kw != "nib":
        first = stmts[0] if stmts else None
        ctx.errors.append(Diag("a NIB file must start with the header 'nib 0'", file,
                               first.line if first else 1, first.col if first else 1,
                               "add 'nib 0' as the first line"))
    try:
        run(ctx, stmts, root, (1, 0, 0, 1, 0, 0))
    except _Abort:
        pass
    if ctx.errors:
        raise NibError(errors=ctx.errors[:MAX_ERRORS])
    if ctx.sheet is None:
        P_, presets = schema.paper_schema()
        ctx.papers["sheet"] = {"base": "bristol-vellum",
                               "params": schema.resolve(P_, presets, "bristol-vellum", {}, "paper")}
        ctx.sheet = "sheet"
    doc = {"nib": NIB_VERSION, "page": ctx.page, "sheet": ctx.sheet, "papers": ctx.papers,
           "inks": ctx.inks, "tools": ctx.tools, "events": ctx.events,
           "duration": round(ctx.T, 9)}
    if ctx.settle is not None:
        doc["settle"] = ctx.settle
    if ctx.warnings:
        doc["warnings"] = [w.short() for w in ctx.warnings]
    return doc

