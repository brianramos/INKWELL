"""NIB: the INKWELL markup language.  OWNER: Team A.

    from inkwell import nib
    doc = nib.load("page.nib")        # canonical NIB-JSON dict (.nib or .json)
    doc = nib.loads(text)             # from text (includes resolve against the cwd)
    nib.dumps_json(doc)               # canonical JSON text
    nib.from_json(obj_or_text)        # validate fully + return a canonical dict
    nib.dumps_nib(doc)                # canonical JSON -> NIB text (round-trips exactly)
    nib.check(text) -> (doc|None, errors, warnings)   # never raises on NIB errors

Errors: NibError, with .errors = [Diag(msg, file, line, col, hint, ...)] for
every problem in the file (at most 20); str(e) shows each with a source
excerpt, a caret and a hint. Command line: python3 -m inkwell.nib --help
"""
from __future__ import annotations

import json
from pathlib import Path

from .canon import dumps_nib, from_json
from .compiler import NIB_VERSION, compile_text
from .lexer import Diag, NibError
from .parser import parse

__all__ = ["load", "loads", "dumps_json", "from_json", "dumps_nib", "parse", "check",
           "NibError", "Diag", "NIB_VERSION"]


def loads(text: str, file: str = "<nib>", *, providence=None) -> dict:
    return compile_text(text, file, providence=providence)


def load(path, *, providence=None) -> dict:
    p = Path(path)
    if p.suffix == ".json":
        return from_json(p.read_text(encoding="utf-8"))
    return compile_text(p.read_text(encoding="utf-8"), str(p), providence=providence)


def dumps_json(doc: dict, indent=None) -> str:
    return json.dumps(doc, indent=indent, ensure_ascii=False)


def check(text: str, file: str = "<nib>"):
    """Compile without raising: (doc or None, [error Diag], [warning str])."""
    try:
        doc = compile_text(text, file)
    except NibError as e:
        return None, e.errors, []
    return doc, [], list(doc.get("warnings", []))
