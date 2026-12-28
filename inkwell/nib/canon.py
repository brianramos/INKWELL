"""Canonical NIB-JSON: validation (from_json) and pretty-printing back to NIB (dumps_nib).

OWNER: Team A.

    from_json(obj_or_text) -> canonical dict      validates everything; NibError lists every problem
                                                  with its JSON path, e.g. events[3].keys[1].F
    dumps_nib(doc) -> NIB text                    compiles back to the same canonical JSON

Fixed point: for any NIB source, json1 = loads(src); json2 = loads(dumps_nib(json1))
gives json2 == json1 (ignoring "warnings", whose positions refer to the source).
dumps_nib pins every event with at= (absolute time) and writes floats with
repr(), so times and values survive exactly. Parameters are written as the
difference from their base preset.
"""
from __future__ import annotations

import copy
import json
import math
import re

from .. import schema, units
from .lexer import Diag, NibError, MAX_ERRORS
from .parser import KEYWORDS

NIB_VERSION = 0
OPS = ("dip", "refill", "wipe", "wait", "blot", "rotate-paper", "seed", "stroke")
CHANNELS = ("x", "y", "z", "F", "tilt", "azimuth", "rotation")
INTERP_CHANNELS = ("xy", "F", "z", "tilt", "azimuth", "rotation")
INTERP_MODES = ("linear", "step", "smooth", "catmull", "bezier", "monotone")
DEFAULT_INTERP = {"xy": "catmull", "F": "monotone", "z": "monotone", "tilt": "smooth",
                  "azimuth": "smooth", "rotation": "smooth"}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
TOP_KEYS = ("nib", "page", "sheet", "papers", "inks", "tools", "events", "duration", "settle", "warnings")


class _V:
    def __init__(self):
        self.errors = []

    def err(self, path, msg):
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(Diag(f"{path}: {msg}", "<json>", 0, 0))

    def num(self, obj, key, path, lo=None, hi=None, required=True, integer=False):
        if key not in obj:
            if required:
                self.err(path, f"missing {key!r}")
            return None
        v = obj[key]
        p = f"{path}.{key}"
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err(p, f"expected a number, found {json.dumps(v)[:40]}")
            return None
        if not math.isfinite(v):
            self.err(p, "must be finite")
            return None
        if integer and v != int(v):
            self.err(p, f"expected an integer, found {v!r}")
        if lo is not None and v < lo or hi is not None and v > hi:
            self.err(p, f"{v!r} is outside {lo}..{hi}")
        return v

    def name(self, obj, key, path, table=None, what="", allow_empty=False):
        if key not in obj:
            self.err(path, f"missing {key!r}")
            return None
        v = obj[key]
        if not isinstance(v, str):
            self.err(f"{path}.{key}", f"expected a string, found {json.dumps(v)[:40]}")
            return None
        if allow_empty and v == "":
            return v
        if table is not None and v not in table:
            self.err(f"{path}.{key}", f"undefined {what} {v!r}" + (f" (defined: {', '.join(table)})" if table else ""))
        return v


def _check_name(V, name, path):
    if not isinstance(name, str) or not _IDENT.match(name) or name in KEYWORDS:
        V.err(path, f"{name!r} is not a valid NIB name (letters, digits, _ . -; not a keyword)")


def _end(e):
    op = e.get("op")
    t = e.get("t", 0.0)
    if op in ("dip", "refill", "blot"):
        return t + e.get("dwell", 0.0)
    if op == "wait":
        return t + e.get("dt", 0.0)
    if op == "rotate-paper":
        return t + 1.0
    if op == "stroke" and e.get("keys"):
        return t + e["keys"][-1].get("t", 0.0)
    return t


def from_json(obj) -> dict:
    """Validate canonical NIB-JSON (text, bytes or dict) and return a canonical copy.

    Parameters are re-resolved against the current schemas (new parameters get
    their defaults); every other value is checked, not changed."""
    if isinstance(obj, (str, bytes, bytearray)):
        try:
            doc = json.loads(obj)
        except json.JSONDecodeError as e:
            raise NibError(f"not valid JSON: {e.msg}", "<json>", e.lineno, e.colno)
    else:
        doc = copy.deepcopy(obj)
    V = _V()
    if not isinstance(doc, dict):
        raise NibError("NIB-JSON must be an object", "<json>")
    if doc.get("nib") != NIB_VERSION:
        raise NibError(f"NIB-JSON version {doc.get('nib')!r} unsupported (expected \"nib\": {NIB_VERSION})", "<json>")
    for k in ("page", "sheet", "papers", "inks", "tools", "events"):
        if k not in doc:
            V.err("$", f"missing key {k!r}")
    if V.errors:
        raise NibError(errors=V.errors)
    # page
    page = doc["page"]
    if not isinstance(page, dict):
        V.err("page", "must be an object")
    else:
        V.num(page, "width", "page", 1e-3, 2000)
        V.num(page, "height", "page", 1e-3, 2000)
        V.num(page, "dpi", "page", 50, 2400)
        V.num(page, "seed", "page", 0, 2 ** 63 - 1, integer=True)
        if "title" in page and not isinstance(page["title"], str):
            V.err("page.title", "expected a string")
    # objects
    for kind, getter in (("papers", schema.paper_schema), ("inks", schema.ink_schema)):
        table = doc[kind]
        if not isinstance(table, dict):
            V.err(kind, "must be an object of name -> {base, params}")
            continue
        P, presets = getter()
        for name, o in table.items():
            path = f"{kind}.{name}"
            _check_name(V, name, path)
            if not isinstance(o, dict) or not isinstance(o.get("params", {}), dict):
                V.err(path, "must be {\"base\": PRESET|null, \"params\": {...}}")
                continue
            base = o.get("base")
            if base is not None and base not in presets:
                V.err(f"{path}.base", f"unknown {kind[:-1]} preset {base!r}")
                continue
            try:
                o["params"] = schema.resolve(P, presets, base, o.get("params", {}), kind[:-1])
                o.setdefault("base", None)
            except (KeyError, units.UnitError, ValueError, TypeError) as e:
                V.err(f"{path}.params", str(e).strip("'\""))
    tools = doc["tools"]
    if not isinstance(tools, dict):
        V.err("tools", "must be an object of name -> {type, base, params}")
        tools = {}
    types = schema.tool_types()
    for name, o in tools.items():
        path = f"tools.{name}"
        _check_name(V, name, path)
        if not isinstance(o, dict) or not isinstance(o.get("params", {}), dict):
            V.err(path, "must be {\"type\": TYPE, \"base\": PRESET|null, \"params\": {...}}")
            continue
        T = types.get(o.get("type"))
        if T is None:
            V.err(f"{path}.type", f"unknown tool type {o.get('type')!r} (types: {', '.join(types)})")
            continue
        base = o.get("base")
        if base is not None and base not in T.presets:
            V.err(f"{path}.base", f"{base!r} is not a {T.name} preset ({', '.join(T.presets)})")
            continue
        try:
            o["params"] = schema.resolve(T.params, T.presets, base, o.get("params", {}), f"{T.name} tool")
            o.setdefault("base", None)
        except (KeyError, units.UnitError, ValueError, TypeError) as e:
            V.err(f"{path}.params", str(e).strip("'\""))
    papers = doc["papers"] if isinstance(doc["papers"], dict) else {}
    inks = doc["inks"] if isinstance(doc["inks"], dict) else {}
    if doc["sheet"] not in papers:
        V.err("sheet", f"{doc['sheet']!r} is not one of the papers ({', '.join(papers) or 'none'})")
    # events
    evs = doc["events"]
    if not isinstance(evs, list):
        V.err("events", "must be a list")
        evs = []
    clock = 0.0
    for i, e in enumerate(evs):
        path = f"events[{i}]"
        if not isinstance(e, dict):
            V.err(path, "must be an object")
            continue
        op = e.get("op")
        if op not in OPS:
            V.err(f"{path}.op", f"unknown op {op!r} (ops: {', '.join(OPS)})")
            continue
        t = V.num(e, "t", path, 0, 1e9)
        if t is not None and t < clock - 1e-6:
            V.err(f"{path}.t", f"t={t!r} is before the end of the previous event ({clock!r}); events must not overlap")
        if op in ("dip", "refill"):
            V.name(e, "tool", path, tools, "tool")
            V.name(e, "ink", path, inks, "ink")
            V.num(e, "depth", path, 0, 100)
            V.num(e, "dwell", path, 0, 3600)
            V.num(e, "wipe", path, 0, 1)
            if op == "refill":
                V.num(e, "amount", path, -1e9, 1e9)
        elif op == "wipe":
            V.name(e, "tool", path, tools, "tool")
            V.num(e, "amount", path, 0, 1)
        elif op == "wait":
            V.num(e, "dt", path, 0, 1e9)
        elif op == "blot":
            r = e.get("rect")
            if not (isinstance(r, list) and len(r) == 4 and all(isinstance(x, (int, float)) and
                                                                 not isinstance(x, bool) and math.isfinite(x) for x in r)):
                V.err(f"{path}.rect", "must be [x, y, w, h] numbers")
            elif r[2] <= 0 or r[3] <= 0:
                V.err(f"{path}.rect", "w and h must be positive")
            V.num(e, "pressure", path, 0, 10)
            V.num(e, "dwell", path, 0, 3600)
            V.num(e, "absorbency", path, 0, 10)
        elif op == "rotate-paper":
            V.num(e, "angle", path, -1e6, 1e6)
            V.num(e, "total", path, -1e9, 1e9)
            a = e.get("about")
            if not (isinstance(a, list) and len(a) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                                 for x in a)):
                V.err(f"{path}.about", "must be [x, y]")
        elif op == "seed":
            V.num(e, "seed", path, 0, 2 ** 63 - 1, integer=True)
        elif op == "stroke":
            V.name(e, "tool", path, tools, "tool")
            V.name(e, "ink", path, inks, "ink", allow_empty=True)
            if "seed" in e:
                V.num(e, "seed", path, 0, 2 ** 63 - 1, integer=True)
            it = e.get("interp")
            if it is None:
                e["interp"] = dict(DEFAULT_INTERP)
            elif not isinstance(it, dict):
                V.err(f"{path}.interp", "must be an object channel -> mode")
            else:
                for c, m in it.items():
                    if c not in INTERP_CHANNELS:
                        V.err(f"{path}.interp.{c}", f"unknown channel (channels: {', '.join(INTERP_CHANNELS)})")
                    elif m not in INTERP_MODES:
                        V.err(f"{path}.interp.{c}", f"unknown mode {m!r} (modes: {', '.join(INTERP_MODES)})")
                    elif m == "bezier" and c != "xy":
                        V.err(f"{path}.interp.{c}", "bezier is for xy only")
                e["interp"] = {**DEFAULT_INTERP, **it}
            keys = e.get("keys")
            if not isinstance(keys, list) or len(keys) < 2:
                V.err(f"{path}.keys", "a stroke needs a list of at least two keys")
            else:
                prev = None
                for j, k in enumerate(keys):
                    kp = f"{path}.keys[{j}]"
                    if not isinstance(k, dict):
                        V.err(kp, "must be an object")
                        continue
                    kt = V.num(k, "t", kp, 0, 1e7)
                    for c in CHANNELS:
                        V.num(k, c, kp)
                    if j == 0 and kt not in (None, 0, 0.0):
                        V.err(f"{kp}.t", "the first key must be at t=0")
                    if kt is not None and prev is not None and kt <= prev:
                        V.err(f"{kp}.t", f"key times must strictly increase ({kt!r} after {prev!r})")
                    prev = kt if kt is not None else prev
                    F = k.get("F")
                    if isinstance(F, (int, float)) and not isinstance(F, bool) and F < 0 and F != -1:
                        V.err(f"{kp}.F", "F must be >= 0, or -1 meaning 'use z'")
                    tl = k.get("tilt")
                    if isinstance(tl, (int, float)) and not isinstance(tl, bool) and not 0 <= tl < 90:
                        V.err(f"{kp}.tilt", f"tilt {tl!r} outside 0..90")
                    for c in ("c1", "c2"):
                        if c in k:
                            v = k[c]
                            if not (isinstance(v, list) and len(v) == 2 and all(
                                    isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                                    for x in v)):
                                V.err(f"{kp}.{c}", "must be [x, y]")
                    extra = set(k) - set(CHANNELS) - {"t", "c1", "c2"}
                    if extra:
                        V.err(kp, f"unknown key fields: {', '.join(sorted(extra))}")
        if not V.errors or len(V.errors) < MAX_ERRORS:
            try:
                clock = max(clock, _end(e))
            except TypeError:
                pass
    if "duration" in doc:
        d = V.num(doc, "duration", "$", 0, 1e9)
        if d is not None and d < clock - 1e-6:
            V.err("duration", f"{d!r} ends before the last event ({clock!r})")
    else:
        doc["duration"] = round(clock, 9)
    if "settle" in doc:
        V.num(doc, "settle", "$", 0, 1e6)
    if "warnings" in doc and not (isinstance(doc["warnings"], list) and all(isinstance(w, str) for w in doc["warnings"])):
        V.err("warnings", "must be a list of strings")
    if V.errors:
        raise NibError(errors=V.errors)
    return doc


# ------------------------------------------------------------------ dumps_nib
def _f(v):
    """Exact, lexer-safe number text."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    v = float(v)
    if v == int(v) and abs(v) < 1e15:
        return repr(v)                       # 3.0 stays a float
    return repr(v)


def _s(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def _val(p, v):
    if p is not None and p.kind == "color":
        return str(v)
    if p is not None and p.kind == "enum":
        return str(v)
    if isinstance(v, str):
        if re.match(r"^#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?$", v) and (p is None or p.kind == "color"):
            return v
        return _s(v)
    if isinstance(v, (list, tuple)):
        return "[" + " ".join(_val(None, x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + " ".join(f"{k}={_val(None, x)}" for k, x in v.items()) + "}"
    if v is None:
        return '""'
    return _f(v)


def _diff_params(params, presets, base, values, what):
    try:
        ref = schema.resolve(params, presets, base, {}, what)
    except (KeyError, units.UnitError):
        ref = {}
    out = []
    for k, v in values.items():
        if k not in params:
            continue
        if k not in ref or ref[k] != v:
            out.append(f"{k}={_val(params[k], v)}")
    return out


def _define(kw, name, base, body):
    head = f"{kw} {name}" + (f" = {base}" if base else "")
    if not body:
        return head
    one = head + " { " + " ".join(body) + " }"
    if len(one) <= 100:
        return one
    return head + " {\n" + "\n".join("  " + b for b in body) + "\n}"


def dumps_nib(doc: dict, header_comment: bool = True) -> str:
    """Pretty-print canonical NIB-JSON as NIB that compiles back to the same JSON."""
    doc = from_json(doc)
    L = ["nib 0"]
    if header_comment:
        L.append("# canonical NIB written by inkwell.nib.dumps_nib: every event is pinned with at=")
    pg = doc["page"]
    props = [f"size=({_f(pg['width'])}, {_f(pg['height'])})", f"dpi={_f(pg['dpi'])}", f"seed={int(pg['seed'])}"]
    for k in ("title", "author", "episode", "panel"):
        if k in pg:
            props.append(f"{k}={_val(None, pg[k])}")
    if "settle" in doc:
        props.append(f"settle={_f(doc['settle'])}")
    L.append("page " + " ".join(props))
    if pg.get("meta"):
        L.append("meta " + " ".join(f"{k}={_val(None, v)}" for k, v in pg["meta"].items()))
    P, pr = schema.paper_schema()
    for name, o in doc["papers"].items():
        L.append(_define("paper", name, o.get("base"), _diff_params(P, pr, o.get("base"), o["params"], "paper")))
    if doc["papers"] and next(iter(doc["papers"])) != doc["sheet"]:
        L.append(f"use paper={doc['sheet']}")
    P, pr = schema.ink_schema()
    for name, o in doc["inks"].items():
        L.append(_define("ink", name, o.get("base"), _diff_params(P, pr, o.get("base"), o["params"], "ink")))
    types = schema.tool_types()
    for name, o in doc["tools"].items():
        T = types[o["type"]]
        base = o.get("base") or o["type"]
        body = _diff_params(T.params, T.presets, o.get("base"), o["params"], f"{T.name} tool")
        if o.get("base") is None and T.default_preset is not None:
            # no preset: write every parameter so the type's default preset cannot leak in
            body = [f"type={o['type']}"] + [f"{k}={_val(T.params[k], v)}" for k, v in o["params"].items()
                                             if k in T.params]
            L.append(_define("tool", name, None, body))
        else:
            L.append(_define("tool", name, base, body))
    rot = 0.0
    for e in doc["events"]:
        op, t = e["op"], _f(e["t"])
        if op in ("dip", "refill"):
            s = f"{op} {e['tool']} {e['ink']} depth={_f(e['depth'])} dwell={_f(e['dwell'])} wipe={_f(e['wipe'])}"
            if op == "refill":
                s += f" amount={_f(e['amount'])}"
            L.append(s + f" at={t}")
        elif op == "wipe":
            L.append(f"wipe {e['tool']} amount={_f(e['amount'])} at={t}")
        elif op == "wait":
            L.append(f"wait {_f(e['dt'])} at={t}")
        elif op == "blot":
            x, y, w, h = e["rect"]
            L.append(f"blot rect=({_f(x)}, {_f(y)}, {_f(w)}, {_f(h)}) pressure={_f(e['pressure'])} "
                     f"dwell={_f(e['dwell'])} absorbency={_f(e['absorbency'])} at={t}")
        elif op == "rotate-paper":
            a = e["about"]
            L.append(f"rotate-paper {_f(e['angle'])} about=({_f(a[0])}, {_f(a[1])}) at={t}")
            rot = e["total"]
        elif op == "seed":
            L.append(f"seed {int(e['seed'])} at={t}")
        elif op == "stroke":
            L.append(_stroke(e, rot))
    return "\n".join(L) + "\n"


def _stroke(e, rot):
    it = e["interp"]
    names = {"xy": "xy", "F": "F", "z": "z", "tilt": "tilt", "azimuth": "az", "rotation": "rot"}
    interp = "{" + " ".join(f"{names[c]}={it[c]}" for c in INTERP_CHANNELS) + "}"
    head = f"stroke tool={e['tool']}" + (f" ink={e['ink']}" if e.get("ink") else "") + f" at={_f(e['t'])}"
    if "seed" in e:
        head += f" seed={int(e['seed'])}"
    head += f" interp={interp}"
    keys = e["keys"]

    def az(k):
        return k["azimuth"] + rot if rot else k["azimuth"]
    if any("c1" in k or "c2" in k for k in keys):
        lines = [head + " {"]
        for k in keys:
            s = (f"  @{_f(k['t'])} x={_f(k['x'])} y={_f(k['y'])} z={_f(k['z'])} F={_f(k['F'])} "
                 f"tilt={_f(k['tilt'])} az={_f(az(k))} rot={_f(k['rotation'])}")
            for c in ("c1", "c2"):
                if c in k:
                    s += f" {c}=({_f(k[c][0])}, {_f(k[c][1])})"
            lines.append(s)
        lines.append("}")
        return "\n".join(lines)
    rows = [" ".join(_f(v) for v in (k["t"], k["x"], k["y"], k["z"], k["F"], k["tilt"], az(k), k["rotation"]))
            for k in keys]
    return head + " cols=(t, x, y, z, F, tilt, az, rot) rows=[\n  " + "\n  ".join(rows) + "\n] { }"
