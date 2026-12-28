#!/usr/bin/env python3
"""Comic page template (INKWELL illustrator kit). Copy to pNN.py, set PAGE, draw in draw_page().

    python3 pNN.py                 # write pNN.nib (final settings) + pNN_draft.png (~10-40 s)
    python3 pNN.py --nib-only      # just write and check pNN.nib
    python3 pNN.py --crop 20,30,40,25    # final-quality crop pNN_crop.png (mm on the page)

pNN.nib is always complete and self-contained (400 dpi, 60 s settle). Render
the final from it with  python3 -m inkwell render pNN.nib -o pNN.png --quality final
Use inspect on the final to study the same impression. See AGENTS.md.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # the INKWELL folder
from inkwell.draw import ComicPage, Region, fills, lettering   # noqa: E402

PAGE = 0                                   # 0 = this template's demo page
HERE = Path(__file__).resolve().parent
LIVE = (10, 10, 150, 240)                  # Example: live area [10, 10, 150, 240], gutters 4 mm


def new_page(page: int, paper="bristol-smooth", seed=None, hand="crisp") -> ComicPage:
    """A 170 x 260 mm Comic page at final settings: 400 dpi and 60 s of drying before the scan."""
    pg = ComicPage(size=(170, 260), margin=(10, 10, 10, 10), gutter=(4.0, 4.0), dpi=400,
                   paper=paper, seed=seed if seed is not None else 1000 + page,
                   title=f"Comic p{page:02d}", hand=hand)
    pg.settle = 60
    return pg


def reversed_text(cv, text, at, size, mono=None, fnt="timesr", align="center", weight=None,
                  pad=1.6, tool="bigbrush", near_tool="pen", jitter=1.0, extra=None):
    """SCREEN / SUPER treatment: solid black with the text REVERSED (left as paper).

    The black is the band around the letters (plus `extra` Region, e.g. the whole panel):
    a pen cuts in around the letters, then the brush fills what is left. at = (x, baseline)."""
    seed = cv.page.seed * 7 + len(cv.page.ops)
    letters = lettering.text_region(text, at, size, weight=weight, fnt=fnt, align=align,
                                    mono=mono, jitter=jitter, seed=seed)
    x0, y0, x1, y1 = letters.bbox()
    band = Region.rect(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    cv.spot(band - letters, tool=near_tool, outline_tool=near_tool, F=0.75, outline_F=0.45)
    if extra is not None:
        cv.spot(extra - band, tool=tool, outline_tool="pen", outline_F=0.9, method="boustro", F=0.9)
    return band


def draw_page(pg: ComicPage):
    """The demo: one of everything an comic page uses. Replace with your page."""
    # Rectangles use [x, y, w, h] page mm; panels draw in panel-local mm.
    p1 = pg.panel(10, 10, 150, 70)
    p2 = pg.panel(10, 84, 73, 80)
    p3 = pg.panel(87, 84, 73, 80)
    p4 = pg.panel(10, 168, 150, 82)
    for p in (p1, p2, p3, p4):
        p.border(tool="tech", F=0.5)                       # RULE: ruled borders first

    # 1. lettering is placed before the art: balloons and captions reserve their area
    p1.caption("THE MEDIAN. 2:14 A.M.", at=(3, 3), width=46)
    p1.balloon("CAN YOU SEE THE SHORE?", at=(112, 14), tail=(126, 34))
    # 2. spot the blacks big (BR4/BR6): night sky; the moon is reserved paper
    sky = Region.rect(0, 0, p1.w, 38) - Region.circle((30, 22), 7)
    p1.spot(sky, tool="bigbrush", outline_tool="pen", outline_F=0.9, method="boustro")
    # 3. contours with the G-pen, hatching with the crowquill (form-following, tapered)
    p1.curve([(0, 52), (40, 46), (90, 50), (150, 44)], tool="pen", F=0.7)
    p1.hatch(Region.rect(0, 52, 150, 18), angle=35, spacing=0.9, tool="crow")

    # panel 2: a lit sphere toned by hatch layers + crosshatch core
    p2.contour_hatch(Region.ellipse((36, 40), 22, 22), spacing=0.8, light=(-1, -1))
    p2.circle((36, 40), 22, tool="pen", F=0.6)
    p2.balloon("NOT YET.", at=(54, 10), tail=(40, 22))

    # panel 3: SUPER box (reversed caption) and dry brush on the ground
    reversed_text(p3, "SUPER: 2005", (36.5, 9.0), 2.4, mono=2.1)
    p3.ellipse((36, 48), 18, 9, tool="crow", F=0.35)
    p3.stroke([(4, 70), (30, 66), (68, 70)], tool="brush", F=0.6)

    # panel 4: SCREEN black with reversed lettering (the title-card technique)
    reversed_text(p4, "THERE IS NO SHORE.", (75, 46), 7.0, mono=6.0,
                  extra=Region.rect(0, 0, p4.w, p4.h))


def run(page: int, draw, argv=None, paper="bristol-smooth"):
    ap = argparse.ArgumentParser(description=f"Comic page {page:02d}")
    ap.add_argument("--nib-only", action="store_true", help="write and check pNN.nib only")
    ap.add_argument("--crop", default=None, metavar="X,Y,W,H",
                    help="final-quality crop (page mm) to check ink behaviour")
    ap.add_argument("--out", default=str(HERE), help="output directory")
    from inkwell.providence import session, MODES
    fate = ap.add_mutually_exclusive_group()
    fate.add_argument("--providence", choices=MODES)
    fate.add_argument("--entropy", dest="providence", action="store_const", const="entropy")
    a = ap.parse_args(argv)
    with session(a.providence):
        return _run(a, page, draw, paper)


def _run(a, page, draw, paper):
    try:
        os.nice(10)                 # builds are background work: renders and tools stay responsive
    except OSError:
        pass
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"p{page:02d}"

    t0 = time.time()
    pg = new_page(page, paper=paper)
    draw(pg)
    nib = pg.save(f"{stem}.nib")                       # emitted once, streamed to the file
    pg = None                                          # let the page go (its dense samples)
    import gc
    gc.collect()
    from inkwell import nib as nibmod                  # parse the saved file exactly as the CLI will
    doc = nibmod.loads(Path(nib).read_text(), file=str(nib))
    n = sum(1 for e in doc["events"] if e["op"] == "stroke")
    warns = doc.get("warnings", [])
    print(f"{nib}: {n} strokes, {doc['duration'] / 60:.1f} min of drawing, "
          f"{len(warns)} warnings ({time.time() - t0:.1f}s)")
    for w in warns[:10]:
        print("  warning:", w)
    if a.nib_only:
        return
    from inkwell.render import render_doc
    if a.crop:
        info = render_doc(doc, f"{stem}_crop.png", quality="final", crop=a.crop, label=str(nib))
    else:
        info = render_doc(doc, f"{stem}_draft.png", quality="draft", label=str(nib))
    print(f"wrote {info['out']} {info['size'][0]}x{info['size'][1]} px @ {info['dpi']:g} dpi "
          f"({info['quality']}) in {info['seconds']}s"
          + (f", after {info['waited']}s in the render queue" if info["waited"] else ""))


if __name__ == "__main__":
    run(PAGE, draw_page)
