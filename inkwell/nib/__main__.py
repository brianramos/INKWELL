"""NIB tools.  OWNER: Team A.

  python3 -m inkwell.nib check FILE...      errors (with excerpts and hints) and warnings; exit 1 on errors
  python3 -m inkwell.nib json FILE          canonical NIB-JSON (FILE may be .nib or .json)
  python3 -m inkwell.nib fmt FILE           canonical NIB (from .nib or .json): every event pinned with at=
  python3 -m inkwell.nib roundtrip FILE     verify NIB -> JSON -> NIB -> JSON is a fixed point
"""
from __future__ import annotations

import argparse
import json
import sys

from . import NibError, dumps_json, dumps_nib, load, loads


def _strip(d):
    return {k: v for k, v in d.items() if k != "warnings"}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m inkwell.nib", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check", "json", "fmt", "roundtrip"))
    ap.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    rc = 0
    for f in a.files:
        try:
            doc = load(f)
            if a.cmd == "check":
                n = sum(1 for e in doc["events"] if e["op"] == "stroke")
                print(f"ok: {f}: {doc['page']['width']:g}x{doc['page']['height']:g} mm, {n} strokes, "
                      f"{len(doc['events'])} events, {doc['duration']:.2f}s")
                for w in doc.get("warnings", []):
                    print(f"warning: {w}")
            elif a.cmd == "json":
                print(dumps_json(doc, indent=1))
            elif a.cmd == "fmt":
                sys.stdout.write(dumps_nib(doc))
            else:
                j1 = json.loads(dumps_json(doc))
                j2 = json.loads(dumps_json(loads(dumps_nib(j1), f + "#canonical")))
                ok = _strip(j1) == _strip(j2)
                print(f"{'ok' if ok else 'MISMATCH'}: {f}")
                rc |= 0 if ok else 1
        except NibError as e:
            print(e, file=sys.stderr)
            rc = 1
        except OSError as e:
            print(f"{f}: {e}", file=sys.stderr)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
