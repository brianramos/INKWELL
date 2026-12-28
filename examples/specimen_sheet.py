#!/usr/bin/env python3
"""INKWELL specimen sheet: A4 landscape at 300 dpi, final quality (core/integrator).

Each specimen is drawn on its own small sheet of its natural paper and pasted onto a
bristol board, the way a comic artist pastes up panels; the board's labels and the
lettering line are inked by hand with inkwell.draw on the board itself.

    python3 examples/specimen_sheet.py [out.png]      # ~2-4 min on 2 shared cores
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from inkwell.draw import Page, Region  # noqa: E402

DPI = 300
TMP = ROOT / "out" / "specimen_cells"
CW, CH = 63.0, 38.0                       # tool cell size (mm)
import os
REUSE = os.environ.get("SPECIMEN_REUSE", "") not in ("", "0")


def cell(name, paper, seed, size=(CW, CH)):
    pg = Page(size=size, dpi=DPI, paper=paper, seed=seed, title=name, hand="crisp")
    pg.settle = 45
    return pg


# ------------------------------------------------------------------ specimens
def pointed(pg):                          # copperplate drill: swelling downstrokes, hairline ups
    for k in range(6):
        x = 8 + k * 8.6
        pts = [(x, 30), (x + 2.2, 9), (x + 4.3, 8), (x + 5.0, 12), (x + 3.4, 30)]
        pg.stroke(pts, tool="pen", F=1.0, F_profile=[(0, .08), (.08, .1), (.3, .12), (.45, .2),
                                                       (.62, .9), (.85, 1.0), (1, .2)], speed=55)
    pg.stroke([(6, 34), (30, 32.5), (58, 34)], tool="crow", F=0.25, speed=90)


def broad(pg):                            # broad edge at 30deg: thick-thin from direction
    pg.tool("bn", "brause-3mm")
    for k in range(5):
        x = 7 + k * 10
        pg.stroke([(x, 10), (x + 2.5, 28)], tool="bn", F=0.5, taper=(0, 0), speed=40)
        pg.stroke([(x + 2.5, 28), (x + 7.5, 12)], tool="bn", F=0.5, taper=(0, 0), speed=45)
    pg.ellipse((54, 19), 4.0, 8.0, tool="bn", F=0.5)


def quill(pg):                            # iron-gall goose quill: scratchy hatching and a loop
    pg.ink("gall", "iron-gall")
    pg.tool("q", "goose", ink="gall")
    for k in range(14):
        x = 6 + k * 2.1
        pg.line((x, 30), (x + 7, 9), tool="q", F=0.45, taper=(0.3, 1))
    pg.curve([(40, 28), (48, 8), (58, 14), (50, 30), (44, 22), (60, 24)], tool="q", F=0.55)


def techpen(pg):                          # rapidograph: ruled grid, ellipse guide
    for k in range(9):
        pg.ruler((6, 7 + k * 3), (34, 7 + k * 3), tool="tech", F=0.5)
    for k in range(9):
        pg.ruler((6 + k * 3.5, 7), (6 + k * 3.5, 31), tool="fine", F=0.4)
    pg.ellipse((48, 19), 10, 10, tool="tech", guide=True)
    pg.ellipse((48, 19), 5, 5, tool="fine", guide=True)


def brush(pg):                            # sable: a loaded swell, then starved dry brush
    pg.stroke([(6, 12), (25, 8), (44, 13), (58, 9)], tool="bigbrush", F=0.9,
              F_profile=[(0, .1), (.25, 1), (.75, .9), (1, .05)], speed=110)
    pg.dip("bigbrush", depth="2.5mm", dwell="0.15s", wipe=0.97)
    for k in range(4):
        y = 19 + k * 4.3
        pg.stroke([(5, y), (30, y - 1.5), (59, y + 0.5)], tool="bigbrush", F=0.55, speed=260)


def felt(pg):                             # fineliner hatching on layout paper, a pooled dot
    pg.tool("fl", "fineliner-03")
    r = Region.rect(5, 6, 26, 26)
    pg.hatch(r, angle=45, spacing=1.0, tool="fl")
    pg.hatch(Region.rect(5, 6, 13, 26), angle=-45, spacing=1.0, tool="fl")
    pg.circle((46, 19), 11, tool="fl", F=0.4)
    pg.dot((46, 19), F=0.6, tool="fl", dwell=1.2)


def roller(pg):                           # gel rollerball: a fast running spiral
    pg.ink("gel", "gel")
    pg.tool("rb", "gel-07", ink="gel")
    t = np.linspace(0, 7 * math.pi, 300)
    pts = np.column_stack([8 + t * 2.2 + 3.2 * np.cos(t), 20 + 7 * np.sin(t)])
    pg.stroke(pts, tool="rb", F=0.6, speed=110)


def ballpoint(pg):                        # ballpoint shading: scribble tone and start blobs
    pg.ink("paste", "ballpoint-paste")
    pg.tool("bp", "bic-medium", ink="paste")
    rng = pg.providence.rng(3, "ballpoint")
    for k in range(26):
        x = 6 + k * 1.1
        pg.line((x, 30 - rng.uniform(0, 4)), (x + 9, 8 + rng.uniform(0, 3)), tool="bp", F=0.9, taper=(0, 0.5))
    pg.circle((50, 19), 8, tool="bp", F=0.8)


def same_stroke(pg):                      # one G-pen S-curve + one brush flick, any paper
    pg.stroke([(5, 26), (17, 10), (30, 26), (44, 10)], tool="pen", F=1.0,
              F_profile=[(0, .1), (.3, 1), (.6, .5), (1, .1)], speed=70)
    pg.stroke([(6, 32), (24, 30), (44, 33)], tool="brush", F=0.6,
              F_profile=[(0, .1), (.3, 1), (1, .05)], speed=120)


def wet_on_wet(pg):                       # strokes dragged through ink that is still wet
    pg.stroke([(6, 12), (30, 10), (66, 13)], tool="bigbrush", F=0.9, speed=70)
    pg.stroke([(6, 22), (30, 20), (66, 23)], tool="bigbrush", F=0.9, speed=70)
    for k in range(5):                    # 0.2 s later: the G-pen and brush smear the wet band
        x = 12 + k * 11
        pg.stroke([(x, 4), (x + 3, 18), (x + 6, 33)], tool="pen" if k % 2 else "brush",
                  F=0.7, speed=90)


TOOLS = [  # (label, sublabel, paper, painter)
    ("POINTED NIB", "nikko-g - india - bristol-smooth", "bristol-smooth", pointed),
    ("BROAD NIB", "brause 3 mm - india - bristol-vellum", "bristol-vellum", broad),
    ("QUILL", "goose - iron-gall - watercolor-hot", "watercolor-hot", quill),
    ("TECHNICAL PEN", "rapido 0.5 / 0.18 - bristol-smooth", "bristol-smooth", techpen),
    ("BRUSH", "sable 6 loaded, then dry - cold-press", "watercolor-cold", brush),
    ("FELT TIP", "fineliner 0.3 - marker-layout", "marker-layout", felt),
    ("ROLLERBALL", "gel 0.7 - copy-80", "copy-80", roller),
    ("BALLPOINT", "bic medium - paste - copy-80", "copy-80", ballpoint),
]
PAPERS = [("bristol-smooth", "BRISTOL"), ("watercolor-cold", "COLD-PRESS"), ("newsprint", "NEWSPRINT")]


def render_cell(pg, key, painter):
    png = TMP / f"{key}.png"
    if REUSE and png.exists():                       # SPECIMEN_REUSE=1: keep rendered cells
        return Image.open(png).convert("RGB")
    painter(pg)
    info = pg.render(str(png), quality="final", dpi=DPI, nib_path=str(TMP / f"{key}.nib"))
    print(f"  {key}: {info['seconds']}s")
    return Image.open(png).convert("RGB")


def main(out):
    t0 = time.time()
    TMP.mkdir(parents=True, exist_ok=True)
    W, H = 297.0, 210.0
    slots = []                                       # (x, y, w, h, image, label, sub)
    xs = [14, 83, 152, 221]
    for i, (lab, sub, paper, fn) in enumerate(TOOLS):
        x, y = xs[i % 4], 32 + (i // 4) * 54
        slots.append((x, y, CW, CH, render_cell(cell(lab, paper, 11 + i), f"tool{i}", fn), lab, sub))
    for i, (paper, lab) in enumerate(PAPERS):
        x, y = 14 + i * 55, 140
        im = render_cell(cell(lab, paper, 31 + i, size=(50, CH)), f"paper{i}", same_stroke)
        slots.append((x, y, 50, CH, im, lab, "same G-pen and brush strokes" if i == 1 else ""))
    im = render_cell(cell("WET", "bristol-smooth", 41, size=(CW + 10, CH)), "wet", wet_on_wet)
    slots.append((210, 140, CW + 10, CH, im, "WET ON WET", "pen and brush dragged through wet india"))

    # ---- the board: ruled cell frames and hand lettering, inked on bristol
    pg = Page(size=(W, H), dpi=DPI, paper="bristol-vellum", seed=5, title="specimen board",
              hand="crisp", paper_params={"tone": "#f7f3ea"})
    pg.settle = 45
    pg.letter("INKWELL", (W / 2, 9.5), size=7.5, align="center", fnt="futuram", tool="pen",
              bold_tool="pen", F=0.75, width=400)
    pg.letter("SPECIMEN SHEET - BLACK INK ON PAPER, SIMULATED", (W / 2, 20.5), size=2.6,
              align="center", tool="crow", F=0.3, width=400)
    for (x, y, w, h, _, lab, sub) in slots:
        pg.ruler((x - 0.8, y - 0.8), (x + w + 0.8, y - 0.8), tool="fine", F=0.35, clip=False)
        pg.ruler((x + w + 0.8, y - 0.8), (x + w + 0.8, y + h + 0.8), tool="fine", F=0.35, clip=False)
        pg.ruler((x + w + 0.8, y + h + 0.8), (x - 0.8, y + h + 0.8), tool="fine", F=0.35, clip=False)
        pg.ruler((x - 0.8, y + h + 0.8), (x - 0.8, y - 0.8), tool="fine", F=0.35, clip=False)
        pg.letter(lab, (x, y + h + 3.0), size=2.5, tool="letter", F=0.45, width=400)
        if sub:
            pg.letter(sub, (x, y + h + 7.0), size=1.9, tool="crow", F=0.22, upper=False, fnt="futural",
                      width=400)
    pg.letter("THREE PAPERS, ONE STROKE", (14, 135.4), size=2.0, tool="crow", F=0.3, width=400)
    pg.letter("Every line is a performance: ink is dipped, drawn, and left to dry.",
              (14, 190.0), size=4.2, fnt="scripts", tool="crow", F=0.55, upper=False, width=400)
    pg.letter("HAND LETTERING - CROWQUILL, SCRIPT", (14, 199.5), size=1.9, tool="crow", F=0.22,
              width=400)
    TMP.mkdir(parents=True, exist_ok=True)
    pg.render(str(TMP / "board.png"), quality=os.environ.get("BOARD_QUALITY", "draft"), dpi=DPI,
              nib_path=str(TMP / "board.nib"))
    board = Image.open(TMP / "board.png").convert("RGB")
    k = DPI / 25.4
    for (x, y, w, h, im, *_rest) in slots:
        board.paste(im, (int(round(x * k)), int(round(y * k))))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    board.save(out, dpi=(DPI, DPI))
    print(f"wrote {out} {board.size[0]}x{board.size[1]} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "INKWELL_specimen_sheet.png"))
