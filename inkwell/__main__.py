"""INKWELL command line.  OWNER: core.

  python3 -m inkwell render FILE.nib -o OUT.png [--quality draft|final] [--dpi N] [--ss N] [--settle S] [-v]
        draft: 150 dpi, deposits dry at once (seconds); final: page dpi, full wet physics.
        Renders queue on /tmp/inkwell_render.lock (INKWELL_NO_LOCK=1 skips the lock).
  python3 -m inkwell inspect FILE.png [--crop X,Y,W,H] [--paper X,Y,W,H] [-o DETAIL.png]
  python3 -m inkwell check FILE.nib         # parse + validate, print summary
  python3 -m inkwell json FILE.nib          # print canonical NIB-JSON
  python3 -m inkwell schema                 # Markdown parameter tables
  python3 -m inkwell types                  # tool types compiled into the C library
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="inkwell")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("src")
    r.add_argument("-o", "--out", default=None)
    r.add_argument("--quality", "-q", choices=("draft", "final"), default=None,
                   help="draft: fast preview at 150 dpi, deposits dry at once; final: full wet "
                        "physics at the page dpi (default; or $INKWELL_QUALITY)")
    r.add_argument("--dpi", type=float, default=None, help="override page dpi (sim resolution)")
    r.add_argument("--no-lock", action="store_true", help="do not queue on the shared render lock")
    r.add_argument("--crop", default=None, metavar="X,Y,W,H",
                   help="replay the full sheet and scan only this rectangle (mm). For an existing PNG use inspect")
    r.add_argument("--ss", type=int, default=1, help="supersample: sim px per output px (1,2,4)")
    r.add_argument("--settle", type=float, default=None, help="extra drying time after the last event (s)")
    from .providence import MODES
    fate = r.add_mutually_exclusive_group()
    fate.add_argument("--providence", choices=MODES,
                      help="epoch (default), entropy (epoch plus OS randomness), or fixed for studies")
    fate.add_argument("--entropy", dest="providence", action="store_const", const="entropy",
                      help="add fresh kernel entropy to the render time")
    r.add_argument("--gray", action="store_true")
    r.add_argument("-v", "--verbose", action="store_true")
    i = sub.add_parser("inspect", help="measure a saved PNG, preserving its exact impression")
    i.add_argument("src")
    i.add_argument("--crop", metavar="X,Y,W,H", help="original page coordinates in mm")
    i.add_argument("--paper", metavar="X,Y,W,H", help="blank reference patch in mm (default white 255)")
    i.add_argument("--threshold", type=float, default=.55, help="dark cutoff as a fraction of paper (default .55)")
    i.add_argument("--dpi", type=float, help="override metadata, using image-local coordinates")
    i.add_argument("-o", "--out", help="optional cropped PNG")
    for name in ("check", "json"):
        c = sub.add_parser(name)
        c.add_argument("src")
    sub.add_parser("schema")
    sub.add_parser("types")
    a = ap.parse_args(argv)

    from . import nib
    try:
        if a.cmd == "render":
            from .render import render_file
            out = a.out or a.src.rsplit(".", 1)[0] + ".png"
            info = render_file(a.src, out, dpi=a.dpi, supersample=a.ss, settle=a.settle,
                               verbose=a.verbose, gray=a.gray, quality=a.quality, lock=not a.no_lock,
                               crop=a.crop, providence=a.providence)
            print(f"wrote {info['out']}  {info['size'][0]}x{info['size'][1]} px @ {info['dpi']:g} dpi  "
                  f"{info['quality']}  {info['seconds']}s"
                  + (f" (+{info['waited']}s waiting for the lock)" if info['waited'] else "")
                  + f"  {info['memory_mb']} MB  providence={info['providence']}")
        elif a.cmd == "inspect":
            from .inspection import inspect_scan
            print(json.dumps(inspect_scan(a.src, a.crop, a.out, paper=a.paper,
                                          threshold=a.threshold, dpi=a.dpi), indent=2))
        elif a.cmd == "check":
            doc = nib.load(a.src)
            n = {}
            for e in doc["events"]:
                n[e["op"]] = n.get(e["op"], 0) + 1
            print(f"ok: {a.src}: {doc['page']['width']:g}x{doc['page']['height']:g} mm, "
                  f"{len(doc['tools'])} tools, {len(doc['inks'])} inks, events {n}, "
                  f"{doc['duration']:.2f}s of drawing")
            for w in doc.get("warnings", []):
                print("warning:", w)
        elif a.cmd == "json":
            print(nib.dumps_json(nib.load(a.src), indent=1))
        elif a.cmd == "schema":
            from .schema import markdown_tables
            print(markdown_tables())
        elif a.cmd == "types":
            import ctypes as C
            from ._lib import lib
            arr = (C.c_char_p * 64)()
            k = lib().iw_tool_types(arr, 64)
            print("\n".join(arr[i].decode() for i in range(k)))
    except (nib.NibError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
