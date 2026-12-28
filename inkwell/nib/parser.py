"""NIB parser: tokens -> statement tree.  OWNER: Team A.

Grammar: docs/NIB.md section 2. Newlines are insignificant; statements start
with a reserved keyword; `key=value` pairs are properties. Every node keeps
its source position (`pos = (file, line, col, length)`) so the compiler can
point at the exact characters. The parser recovers after an error and keeps
going, so one run reports every syntax error (up to MAX_ERRORS).
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from .lexer import MAX_ERRORS, Diag, NibError, Tok, tokenize

KEYWORDS = {"nib", "page", "paper", "ink", "tool", "use", "dip", "refill", "wipe", "wait",
            "blot", "rotate-paper", "hand", "stroke", "path", "group", "include", "macro",
            "call", "let", "seed", "at", "meta", "repeat"}
# maximum positional values per statement (before properties)
ARITY = {"nib": 1, "page": 0, "use": 0, "dip": 2, "refill": 2, "wipe": 1, "wait": 1,
         "blot": 0, "rotate-paper": 1, "hand": 0, "stroke": 0, "path": 1, "group": 0,
         "include": 1, "seed": 1, "at": 1, "meta": 0, "repeat": 1}
POSITIONAL_DOC = {"dip": "dip [TOOL] [INK]", "refill": "refill [TOOL] [INK]", "wipe": "wipe [TOOL]",
                  "wait": "wait DURATION", "rotate-paper": "rotate-paper ANGLE", "path": 'path "SVG DATA"',
                  "include": 'include "FILE"', "seed": "seed N", "at": "at TIME", "nib": "nib 0",
                  "repeat": "repeat COUNT [as NAME] { ... }"}
STROKE_PROPS = {"tool", "ink", "interp", "at", "gap", "frame", "seed", "cols", "rows"}
MAX_DEPTH = 48


# ------------------------------------------------------------------ nodes
@dataclass
class Q:                     # number with (possibly empty) unit
    num: float
    unit: str = ""
    pos: tuple | None = field(default=None, compare=False, repr=False)

    def __str__(self):
        return f"{self.num:g}{self.unit}"


@dataclass
class Ident:
    name: str
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Var:
    name: str
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Color:
    hex: str
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Bool:
    value: bool
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Call:
    name: str
    args: list
    kwargs: dict
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Expr:
    op: str
    a: object
    b: object
    pos: tuple | None = field(default=None, compare=False, repr=False)


@dataclass
class Pair:                  # profile point  u:v
    u: object
    v: object
    pos: tuple | None = field(default=None, compare=False, repr=False)


class PStr(str):
    pos = None


class PList(list):
    pos = None


class PTuple(tuple):
    pos = None


class PDict(dict):
    pos = None
    kpos: dict = {}


def mk(cls, value, pos):
    o = cls(value)
    o.pos = pos
    return o


@dataclass
class Stmt:
    kw: str
    args: list = field(default_factory=list)
    props: dict = field(default_factory=dict)
    body: list | None = None
    name: str | None = None          # for paper/ink/tool/macro/let/call/repeat
    base: str | None = None          # "= BASE"
    params: list | None = None       # macro params [(name, default)]
    file: str = "<nib>"
    line: int = 0
    col: int = 0
    length: int = 1
    ppos: dict = field(default_factory=dict)   # prop name -> pos of the key
    npos: tuple | None = None                  # pos of the name
    bpos: tuple | None = None                  # pos of the base

    @property
    def pos(self):
        return (self.file, self.line, self.col, self.length)


def tpos(t: Tok):
    return (t.file, t.line, t.col, t.length)


class _Abort(Exception):
    pass


class Parser:
    def __init__(self, toks, errors):
        self.toks, self.i, self.errors, self.depth = toks, 0, errors, 0

    # -- helpers
    def peek(self, k=0) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Tok:
        t = self.toks[min(self.i, len(self.toks) - 1)]
        self.i = min(self.i + 1, len(self.toks))
        return t

    def err(self, msg, tok=None, hint=""):
        t = tok or self.peek()
        raise NibError(msg, t.file, t.line, t.col, hint, t.length)

    def expect(self, kind, val=None, what=None, hint=""):
        t = self.peek()
        if t.kind != kind or (val is not None and t.val != val):
            want = what or (repr(val) if val is not None else {"ID": "a name", "STR": "a string"}.get(kind, kind))
            self.err(f"expected {want}, found {t.text()!r}" if t.kind != "EOF" else f"expected {want}, found end of file",
                     t, hint)
        return self.next()

    def at_punct(self, v, k=0):
        t = self.peek(k)
        return t.kind == "PUNCT" and t.val == v

    def is_prop_start(self):
        return self.peek().kind == "ID" and self.at_punct("=", 1)

    def is_stmt_start(self):
        t = self.peek()
        return t.kind == "ID" and t.val in KEYWORDS and not self.at_punct("=", 1)

    def record(self, e: NibError):
        for d in e.errors:
            if len(self.errors) < MAX_ERRORS:
                self.errors.append(d)
        if len(self.errors) >= MAX_ERRORS:
            raise _Abort()

    def sync(self, stop_at_key=False):
        """Skip to the next statement keyword (or '}' closing the current block)."""
        depth = 0
        start = self.i
        while True:
            t = self.peek()
            if t.kind == "EOF":
                return
            if t.kind == "PUNCT":
                if t.val == "{":
                    depth += 1
                elif t.val == "}":
                    if depth == 0:
                        return
                    depth -= 1
                elif t.val == "@" and stop_at_key and depth == 0 and self.i > start:
                    return
            if depth == 0 and self.i > start and self.is_stmt_start() and (t.nl or t.ws):
                return
            if depth == 0 and self.i > start and t.nl and t.kind == "ID" and not self.at_punct("=", 1):
                return          # an unknown word starting a line: report it on its own
            self.next()

    # -- grammar
    def parse_file(self):
        out = []
        try:
            while self.peek().kind != "EOF":
                if self.at_punct("}"):
                    t = self.next()
                    self.record(NibError("unmatched '}'", t.file, t.line, t.col,
                                         "remove it, or check the '{' that should open this block"))
                    continue
                st = self.safe_statement()
                if st is not None:
                    out.append(st)
        except _Abort:
            pass
        return out

    def safe_statement(self):
        start = self.i
        try:
            return self.statement()
        except NibError as e:
            self.record(e)
            if self.i == start:
                self.next()
            self.sync()
            return None

    def statement(self) -> Stmt | None:
        t = self.peek()
        if t.kind == "PUNCT" and t.val in ";,":
            self.next()
            return None
        if t.kind != "ID" or t.val not in KEYWORDS or self.is_prop_start():
            self.bad_statement_start(t)
        kw = self.next().val
        st = Stmt(kw, file=t.file, line=t.line, col=t.col, length=t.length)
        if kw in ("paper", "ink", "tool"):
            nt = self.expect("ID", what=f"a name for the {kw}",
                             hint=f"for example: {kw} {'g = nikko-g' if kw == 'tool' else 'black = india' if kw == 'ink' else 'sheet = bristol-vellum'}")
            self.check_name(nt, kw)
            st.name, st.npos = nt.val, tpos(nt)
            if self.at_punct("="):
                self.next()
                bt = self.expect("ID", what=f"a {kw} preset{' or type' if kw == 'tool' else ''} after '='")
                st.base, st.bpos = bt.val, tpos(bt)
            elif self.peek().kind == "ID" and not self.is_prop_start() and not self.is_stmt_start():
                bt = self.peek()
                self.err(f"expected '=' between the {kw} name and its base, found {bt.text()!r}", bt,
                         f"write: {kw} {st.name} = {bt.val}")
            if self.at_punct("{"):
                st.props, st.ppos = self.block_props()
            else:
                st.props, st.ppos = self.inline_props()
            return st
        if kw == "macro":
            nt = self.expect("ID", what="a macro name", hint="macro NAME(param, param=default) { ... }")
            self.check_name(nt, "macro")
            st.name, st.npos = nt.val, tpos(nt)
            st.params = []
            self.expect("PUNCT", "(", hint=f"macro {st.name}(x, y, len=8mm) {{ ... }}  (use () for no parameters)")
            seen = set()
            while not self.at_punct(")"):
                p = self.peek()
                if p.kind == "VAR":
                    self.err(f"macro parameters are plain names: write {p.val}, not ${p.val}", p,
                             f"inside the body, refer to it as ${p.val}")
                pt = self.expect("ID", what="a parameter name or ')'")
                if pt.val in seen:
                    self.err(f"macro {st.name}: parameter {pt.val!r} is listed twice", pt)
                seen.add(pt.val)
                dv = None
                if self.at_punct("="):
                    self.next()
                    dv = self.value()
                st.params.append((pt.val, dv))
                if self.at_punct(","):
                    self.next()
                elif not self.at_punct(")"):
                    self.err(f"expected ',' or ')' in the parameter list of macro {st.name}, found {self.peek().text()!r}")
            self.next()
            st.body = self.stmt_block(f"macro {st.name}")
            return st
        if kw == "call":
            nt = self.expect("ID", what="a macro name", hint="call NAME(arg, name=value)")
            st.name, st.npos = nt.val, tpos(nt)
            st.args, st.props = [], {}
            if self.at_punct("("):
                self.next()
                while not self.at_punct(")"):
                    if self.peek().kind == "EOF":
                        self.err(f"unterminated argument list of call {st.name}: missing ')'")
                    if self.is_prop_start():
                        k = self.next()
                        self.next()
                        if k.val in st.props:
                            self.err(f"argument {k.val!r} given twice", k)
                        st.ppos[k.val] = tpos(k)
                        st.props[k.val] = self.value()
                    else:
                        if st.props:
                            self.err("positional arguments must come before named ones", self.peek())
                        st.args.append(self.value())
                    if self.at_punct(","):
                        self.next()
                    elif not self.at_punct(")"):
                        self.err(f"expected ',' or ')' in call {st.name}(...), found {self.peek().text()!r}")
                self.next()
            return st
        if kw == "let":
            p = self.peek()
            if p.kind == "VAR":
                self.err(f"write 'let {p.val} = ...' without '$' (use ${p.val} to read it)", p)
            nt = self.expect("ID", what="a variable name", hint="let width = 4mm   (then use $width)")
            st.name, st.npos = nt.val, tpos(nt)
            self.expect("PUNCT", "=", hint=f"let {nt.val} = VALUE")
            st.args = [self.value()]
            return st
        if kw == "repeat":
            st.args = [self.value()]
            if self.peek().kind == "ID" and self.peek().val == "as":
                self.next()
                p = self.peek()
                if p.kind == "VAR":
                    self.next()
                    st.name, st.npos = p.val, tpos(p)
                else:
                    nt = self.expect("ID", what="a loop variable name after 'as'")
                    st.name, st.npos = nt.val, tpos(nt)
            st.props, st.ppos = self.inline_props()
            st.body = self.stmt_block("repeat")
            return st
        # generic: positional args, inline props, optional body
        for _ in range(ARITY.get(kw, 0)):
            p = self.peek()
            if p.kind == "EOF" or self.is_prop_start() or (p.kind == "PUNCT" and p.val in "{};") or \
                    self.is_stmt_start() or (p.nl and p.kind == "ID"):
                break
            st.args.append(self.value())
        st.props, st.ppos = self.inline_props()
        p = self.peek()
        if p.kind in ("NUM", "STR", "COLOR", "VAR") or (p.kind == "ID" and not self.is_stmt_start() and not p.nl) \
                or (p.kind == "PUNCT" and p.val in "([" ):
            n = ARITY.get(kw, 0)
            usage = POSITIONAL_DOC.get(kw, kw + " name=value ...")
            if n == 0:
                self.err(f"'{kw}' takes only name=value properties; unexpected {p.text()!r}", p,
                         f"usage: {usage}" if kw not in ("stroke", "group") else
                         "did you forget the '=' of a property?")
            self.err(f"'{kw}' takes at most {n} value{'s' if n > 1 else ''} before its properties; "
                     f"unexpected {p.text()!r}", p, f"usage: {usage}")
        if kw == "stroke":
            if not self.at_punct("{"):
                self.err(f"stroke needs a {{ ... }} block of keyframes, found {self.peek().text()!r}",
                         hint="stroke { @0 x=10 y=10 F=0.2  @0.3 x=40 y=12 F=0.6 }")
            st.body = self.stroke_block(st)
        elif kw == "group":
            st.body = self.stmt_block("group")
        return st

    def bad_statement_start(self, t):
        if t.kind == "EOF":
            self.err("unexpected end of file", t)
        if t.kind == "ID" and self.at_punct("=", 1):
            self.err(f"property '{t.val}=' outside a statement", t,
                     "properties follow a statement keyword on the same statement, e.g. 'hand tilt=40deg' "
                     "or '@0.2 x=10 y=5' inside stroke { }")
        if t.kind == "ID":
            near = difflib.get_close_matches(t.val, sorted(KEYWORDS), n=2, cutoff=0.6)
            if self.at_punct("(", 1):
                self.err(f"unknown statement {t.val!r}", t, f"to expand a macro, write: call {t.val}(...)")
            dym = f" (did you mean {' or '.join(near)}?)" if near else ""
            self.err(f"unknown statement {t.val!r}{dym}", t,
                     "statements start with one of: " + " ".join(sorted(KEYWORDS)))
        if t.kind == "COLOR":
            self.err(f"unexpected colour {t.val!r}", t,
                     "a '#' followed by 3 or 6 hex digits is a colour; for a comment put a space after '#'")
        if t.kind == "PUNCT" and t.val == "@":
            self.err("keyframe '@' outside a stroke block", t, "keyframes live inside stroke { @0 x=.. y=.. }")
        if t.kind == "PUNCT" and t.val == "{":
            self.err("unexpected '{'", t, "a block must follow a statement such as stroke, group, macro or a definition")
        self.err(f"expected a statement, found {t.text()!r}", t,
                 "statements start with one of: " + " ".join(sorted(KEYWORDS)))

    def check_name(self, t, what):
        if t.val in KEYWORDS:
            self.err(f"'{t.val}' is a reserved keyword and cannot name a {what}", t, f"pick another name, e.g. {t.val}1")

    def prop(self, props, ppos):
        k = self.next()
        self.next()
        if k.val in props:
            f, ln, c, _ = ppos[k.val]
            self.err(f"property {k.val!r} given twice (first at {ln}:{c})", k, "remove one of them")
        ppos[k.val] = tpos(k)
        props[k.val] = self.value()

    def inline_props(self):
        props, ppos = {}, {}
        while self.is_prop_start():
            self.prop(props, ppos)
        return props, ppos

    def block_props(self):
        open_ = self.expect("PUNCT", "{")
        props, ppos = {}, {}
        while not self.at_punct("}"):
            if self.at_punct(",") or self.at_punct(";"):
                self.next()
                continue
            if self.peek().kind == "EOF":
                self.err("unterminated block: missing '}'", open_, "the block opened here never closes")
            if not self.is_prop_start():
                t = self.peek()
                hint = ""
                if t.kind == "ID" and self.peek(1).kind in ("NUM", "ID", "STR", "COLOR"):
                    hint = f"write {t.val}={self.peek(1).text()}"
                self.err(f"expected name=value inside the block, found {t.text()!r}", t, hint)
            self.prop(props, ppos)
        self.next()
        return props, ppos

    def stmt_block(self, what):
        if not self.at_punct("{"):
            t = self.peek()
            self.err(f"{what} needs a {{ ... }} block, found {t.text()!r}", t)
        open_ = self.next()
        body = []
        while not self.at_punct("}"):
            if self.peek().kind == "EOF":
                self.err(f"unterminated {what} block: missing '}}'", open_, "the block opened here never closes")
            st = self.safe_statement()
            if st is not None:
                body.append(st)
        self.next()
        return body

    def stroke_block(self, st):
        open_ = self.expect("PUNCT", "{")
        keys = []
        while not self.at_punct("}"):
            t = self.peek()
            if t.kind == "EOF":
                self.err("unterminated stroke block: missing '}'", open_, "the block opened here never closes")
            if self.at_punct(",") or self.at_punct(";"):
                self.next()
                continue
            try:
                if self.at_punct("@"):
                    at = self.next()
                    if self.at_punct("}") or self.peek().kind == "EOF" or self.is_prop_start():
                        self.err("'@' must be followed by the key time, as in @0.25", self.peek())
                    kt = self.value()
                    kp, kpos = {}, {}
                    while self.is_prop_start():
                        name = self.peek().val
                        if name in STROKE_PROPS:
                            self.prop(st.props, st.ppos)
                        else:
                            self.prop(kp, kpos)
                    keys.append(("key", kt, kp, (at.file, at.line, at.col, 1), kpos))
                elif self.is_prop_start():
                    self.prop(st.props, st.ppos)
                elif self.is_stmt_start() and t.nl:
                    self.record(NibError("unterminated stroke block: missing '}'", open_.file, open_.line,
                                         open_.col, f"close the stroke before '{t.val}' on line {t.line}"))
                    return keys
                else:
                    hint = "keyframes look like: @0.25 x=12 y=40 F=0.6N"
                    if t.kind == "NUM":
                        hint = f"key times need '@': @{t.text()} x=.. y=.."
                    self.err(f"expected '@time name=value...' keyframe or a stroke property, found {t.text()!r}",
                             t, hint)
            except NibError as e:
                self.record(e)
                if self.peek() is t:
                    self.next()
                self.sync(stop_at_key=True)
                if self.peek().kind == "EOF" or self.is_stmt_start():
                    return keys
        self.next()
        return keys

    # -- values
    def value(self):
        self.depth += 1
        try:
            if self.depth > MAX_DEPTH:
                self.err("value nested too deeply", self.peek())
            v = self.sum()
            if self.at_punct(":"):          # profile pair u:v
                c = self.next()
                v = Pair(v, self.sum(), pos=getattr(v, "pos", None) or tpos(c))
            return v
        finally:
            self.depth -= 1

    def sum(self):
        a = self.product()
        while self.at_punct("+") or self.at_punct("-"):
            op = self.next()
            a = Expr(op.val, a, self.product(), pos=getattr(a, "pos", None) or tpos(op))
        return a

    def product(self):
        a = self.atom()
        while self.at_punct("*") or self.at_punct("/"):
            op = self.next()
            a = Expr(op.val, a, self.atom(), pos=getattr(a, "pos", None) or tpos(op))
        return a

    def atom(self):
        t = self.peek()
        if t.kind == "EOF":
            self.err("expected a value, found end of file", t)
        self.next()
        p = tpos(t)
        if t.kind == "NUM":
            return Q(t.val, t.unit, pos=p)
        if t.kind == "STR":
            return mk(PStr, t.val, p)
        if t.kind == "COLOR":
            return Color(t.val, pos=p)
        if t.kind == "VAR":
            return Var(t.val, pos=p)
        if t.kind == "PUNCT" and t.val in "-+":
            self.depth += 1
            try:
                if self.depth > MAX_DEPTH:
                    self.err("value nested too deeply", t)
                inner = self.atom()
            finally:
                self.depth -= 1
            return Expr("neg", inner, None, pos=p) if t.val == "-" else inner
        if t.kind == "ID":
            if self.at_punct("(") and t.val not in KEYWORDS and not self.peek().ws:
                self.next()
                args, kwargs = [], {}
                while not self.at_punct(")"):
                    if self.peek().kind == "EOF":
                        self.err(f"unterminated call {t.val}(: missing ')'", t)
                    if self.is_prop_start():
                        k = self.next()
                        self.next()
                        kwargs[k.val] = self.value()
                    else:
                        args.append(self.value())
                    if self.at_punct(","):
                        self.next()
                    elif not self.at_punct(")"):
                        self.err(f"expected ',' or ')' in {t.val}(...), found {self.peek().text()!r}")
                self.next()
                return Call(t.val, args, kwargs, pos=p)
            if t.val in ("true", "false"):
                return Bool(t.val == "true", pos=p)
            return Ident(t.val, pos=p)
        if t.kind == "PUNCT" and t.val == "(":
            if self.at_punct(")"):
                self.err("empty parentheses: expected a value or a tuple such as (10, 20)", self.peek())
            items = [self.value()]
            tup = False
            while self.at_punct(","):
                self.next()
                tup = True
                if self.at_punct(")"):
                    break
                items.append(self.value())
            if not self.at_punct(")"):
                q = self.peek()
                hint = "tuples separate items with commas: (10, 20)"
                if q.kind == "NUM" and q.val < 0 and not self.peek().nl:
                    hint = f"to subtract, put a space after the minus: ... - {abs(q.val):g}{q.unit}"
                self.err(f"expected ',' or ')', found {q.text()!r}", q, hint)
            self.next()
            return mk(PTuple, items, p) if tup else items[0]
        if t.kind == "PUNCT" and t.val == "[":
            items = []
            while not self.at_punct("]"):
                if self.at_punct(","):
                    self.next()
                    continue
                if self.peek().kind == "EOF" or self.is_stmt_start() and self.peek().nl:
                    self.err("unterminated list: missing ']'", t, "the list opened here never closes")
                items.append(self.value())
            self.next()
            return mk(PList, items, p)
        if t.kind == "PUNCT" and t.val == "{":
            self.i -= 1
            props, ppos = self.block_props()
            d = mk(PDict, props, p)
            d.kpos = ppos
            return d
        hint = ""
        if t.kind == "PUNCT" and t.val == "@":
            hint = "'@' starts a keyframe; it is only valid inside stroke { }"
        elif t.kind == "PUNCT" and t.val == "=":
            hint = "a property is name=value with exactly one '='"
        self.err(f"expected a value, found {t.text()!r}", t, hint)


def parse(text: str, file: str = "<nib>"):
    """Text -> list of Stmt. Raises NibError with every syntax error found."""
    errors: list = []
    toks = tokenize(text, file, errors)
    p = Parser(toks, errors)
    out = p.parse_file()
    if errors:
        raise NibError(errors=errors[:MAX_ERRORS])
    return out
