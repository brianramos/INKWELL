"""NIB tokenizer and diagnostics.  OWNER: Team A.

Every token knows its file, line, column and length, so every error can point
at the exact characters. Errors are collected (not raised one by one): a
NibError carries a list of `Diag`s, at most MAX_ERRORS of them.

Sign rule: '-' or '+' directly followed by a digit is a *sign* when it starts
a value (after '=', '(', ',', ':', '[', an operator, or after whitespace that
follows a value, as in `[1 -2]`). Written without spaces after a value
(`$x-4mm`, `3-2`) or with a space after it (`3 - 2`) it is an *operator*.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .. import units

MAX_ERRORS = 20
SOURCES: dict = {}          # file name -> list of source lines (for excerpts)


@dataclass
class Diag:
    msg: str
    file: str = "<nib>"
    line: int = 0
    col: int = 0
    hint: str = ""
    length: int = 1
    severity: str = "error"
    notes: list = field(default_factory=list)
    src: str | None = None

    def __post_init__(self):
        if self.src is None and self.line:
            lines = SOURCES.get(self.file)
            if lines and 0 < self.line <= len(lines):
                self.src = lines[self.line - 1]

    def loc(self):
        if self.line:
            return f"{self.file}:{self.line}:{self.col}"
        return self.file

    def short(self):
        return f"{self.loc()}: {self.msg}"

    def format(self, excerpt=True):
        out = [f"{self.loc()}: {self.severity}: {self.msg}"]
        if excerpt and self.src is not None and self.line:
            src = self.src.replace("\t", " ")
            g = f"{self.line:5d} | "
            out.append(g + src.rstrip())
            n = max(1, min(self.length, max(1, len(src) - self.col + 1)))
            out.append(" " * (len(g) - 2) + "| " + " " * max(0, self.col - 1) + "^" + "~" * (n - 1))
        if self.hint:
            out.append(f"  hint: {self.hint}")
        for n in self.notes:
            out.append(f"  note: {n}")
        return "\n".join(out)


class NibError(Exception):
    """One or more NIB errors. `.errors` lists every Diag; the attributes
    msg/file/line/col/hint describe the first one."""

    def __init__(self, msg="", file="<nib>", line=0, col=0, hint="", length=1, errors=None, notes=None):
        if errors is None:
            errors = [Diag(msg, file, line, col, hint, length, notes=list(notes or []))]
        self.errors = list(errors)
        d = self.errors[0]
        self.msg, self.file, self.line, self.col, self.hint = d.msg, d.file, d.line, d.col, d.hint
        super().__init__(self._text())

    def _text(self):
        parts = [d.format() for d in self.errors]
        if len(self.errors) > 1:
            parts.append(f"{len(self.errors)} errors")
        return "\n".join(parts)

    def __str__(self):
        return self._text()


@dataclass
class Tok:
    kind: str      # NUM STR ID VAR COLOR PUNCT EOF
    val: object
    unit: str
    line: int
    col: int
    file: str
    length: int = 1
    ws: bool = False          # whitespace (or start of file) directly before this token
    nl: bool = False          # a newline lies between the previous token and this one

    def __repr__(self):
        return f"{self.kind}:{self.val}{self.unit}"

    def text(self):
        if self.kind == "EOF":
            return "end of file"
        if self.kind == "NUM":
            return f"{self.val:g}{self.unit}"
        if self.kind == "STR":
            return '"' + str(self.val) + '"'
        if self.kind == "VAR":
            return "$" + str(self.val)
        return str(self.val)


_UNIT = r"[A-Za-zµμ°%][A-Za-z0-9µμ°%*/·]*(?:\^[0-9.]+[A-Za-z0-9µμ°%*/·]*)?"
_NUMRX = re.compile(r"((?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)(" + _UNIT + r")?")
_IDRX = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]*")
_VARRX = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
_COLRX = re.compile(r"#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})(?![0-9A-Za-z_])")
_PUNCT = set("{}()[]=,;:@*/+-")
_VALUE_END = ("NUM", "VAR", "STR", "COLOR", "ID")
_ESC = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "0": "\0", "/": "/"}
_FRIENDLY = {
    "'": "strings use double quotes: \"like this\"",
    "\u2212": "that is a Unicode minus sign; use the ASCII '-'",
    "\u2013": "that is an en dash; use the ASCII '-'",
    "\u00d7": "use '*' to multiply",
    "\u201c": "that is a curly quote; use the ASCII '\"'",
    "\u201d": "that is a curly quote; use the ASCII '\"'",
    "%": "'%' must follow a number directly, as in 50%",
    "^": "there is no power operator; write the product out",
    "<": "comparisons are not part of NIB",
    ">": "comparisons are not part of NIB",
    "|": "NIB has no '|' operator; enum values are written alone, as hair=sable",
    "&": "NIB has no '&' operator",
    "!": "NIB has no '!' operator",
    "?": "NIB has no '?' operator",
}


def tokenize(text: str, file: str = "<nib>", errors: list | None = None):
    """Text -> tokens. Lexical errors are appended to `errors` if given,
    otherwise raised together as one NibError at the end."""
    SOURCES[file] = text.split("\n")
    own = errors is None
    errs = [] if own else errors
    toks, pos, line, lstart = [], 0, 1, 0
    n = len(text)
    ws, nl = True, False

    def add(kind, val, unit, start, end):
        nonlocal ws, nl
        toks.append(Tok(kind, val, unit, line, start - lstart + 1, file, max(1, end - start), ws, nl))
        ws = nl = False

    def error(msg, start, length=1, hint=""):
        if len(errs) < MAX_ERRORS:
            errs.append(Diag(msg, file, line, start - lstart + 1, hint, length))

    while pos < n:
        c = text[pos]
        if c in " \t\r":
            pos += 1
            ws = True
            continue
        if c == "\n":
            pos += 1
            line += 1
            lstart = pos
            ws = nl = True
            continue
        if c == "#" and not _COLRX.match(text, pos) or text.startswith("//", pos):
            e = text.find("\n", pos)
            pos = n if e < 0 else e
            ws = True
            continue
        if c == "#":
            m = _COLRX.match(text, pos)
            add("COLOR", m.group(), "", pos, m.end())
            pos = m.end()
            continue
        if c.isdigit() or (c == "." and pos + 1 < n and text[pos + 1].isdigit()) or \
                (c in "+-" and _sign_starts_number(text, pos, toks, ws)):
            sign = 1.0
            start = pos
            if c in "+-":
                sign = -1.0 if c == "-" else 1.0
                pos += 1
            m = _NUMRX.match(text, pos)
            try:
                val = sign * float(m.group(1))
            except (ValueError, OverflowError):
                val = math.nan
            unit = m.group(2) or ""
            end = m.end()
            if not math.isfinite(val):
                error(f"number {text[start:end]!r} is out of range", start, end - start)
                val = 0.0
            if unit and not units.is_unit(unit):
                _bad_unit(unit, text[start:end], start, end, error)
            add("NUM", val, unit, start, end)
            pos = end
            continue
        if c == '"':
            start = pos
            pos += 1
            buf = []
            closed = False
            while pos < n:
                ch = text[pos]
                if ch == '"':
                    pos += 1
                    closed = True
                    break
                if ch == "\n":
                    break
                if ch == "\\" and pos + 1 < n:
                    e = text[pos + 1]
                    if e == "u" and re.match(r"[0-9A-Fa-f]{4}", text[pos + 2:pos + 6]):
                        buf.append(chr(int(text[pos + 2:pos + 6], 16)))
                        pos += 6
                        continue
                    if e in _ESC:
                        buf.append(_ESC[e])
                        pos += 2
                        continue
                    error(f"unknown escape '\\{e}' in string", pos, 2,
                          'escapes: \\" \\\\ \\n \\t \\uXXXX')
                    pos += 2
                    continue
                buf.append(ch)
                pos += 1
            if not closed:
                error("unterminated string: missing closing '\"'", start, pos - start,
                      "strings must close on the same line")
            add("STR", "".join(buf), "", start, pos)
            continue
        if c == "$":
            m = _VARRX.match(text, pos)
            if not m:
                error("'$' must be followed by a variable name, as in $width", pos, 1)
                pos += 1
                continue
            add("VAR", m.group(1), "", pos, m.end())
            pos = m.end()
            continue
        if c.isalpha() or c == "_":
            m = _IDRX.match(text, pos)
            if m is None:            # non-ASCII letter
                error(f"unexpected character {c!r}", pos, 1, "identifiers use ASCII letters, digits, '_', '-', '.'")
                pos += 1
                continue
            s = m.group()
            # an identifier never ends with '-' or '.': give them back as punctuation
            while len(s) > 1 and s[-1] in "-.":
                s = s[:-1]
            add("ID", s, "", pos, pos + len(s))
            pos += len(s)
            continue
        if c in _PUNCT:
            add("PUNCT", c, "", pos, pos + 1)
            pos += 1
            continue
        error(f"unexpected character {c!r}", pos, 1, _FRIENDLY.get(c, ""))
        pos += 1
    add("EOF", None, "", pos, pos + 1)
    if own and errs:
        raise NibError(errors=errs)
    return toks


def _sign_starts_number(text, pos, toks, ws):
    nxt = text[pos + 1] if pos + 1 < len(text) else ""
    if not (nxt.isdigit() or (nxt == "." and pos + 2 < len(text) and text[pos + 2].isdigit())):
        return False
    if not toks:
        return True
    p = toks[-1]
    if p.kind in _VALUE_END or (p.kind == "PUNCT" and p.val in ")]}"):
        return ws          # `[1 -2]` -> literal;  `3-2` -> operator
    return True


def _bad_unit(unit, lexeme, start, end, error):
    for op in "*/":
        k = unit.find(op)
        if k > 0 and units.is_unit(unit[:k]) and not units.is_unit(unit):
            num = lexeme[:len(lexeme) - len(unit)]
            error(f"unknown unit {unit!r} in {lexeme!r}", start, end - start,
                  f"put spaces around operators: {num}{unit[:k]} {op} {unit[k + 1:]}")
            return
    near = units.suggest(unit)
    dym = f" (did you mean {' or '.join(near)}?)" if near else ""
    error(f"unknown unit {unit!r} in {lexeme!r}{dym}", start, end - start,
          "units: mm cm in pt um | s ms min | N mN gf | deg rad | mPa*s cP | mN/m | uL nL mL | "
          "mm/s m/s | MPa kPa | N/mm | um/s | gsm | g/cm3 | %")
