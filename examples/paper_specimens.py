"""Team B specimen sheets: every paper preset, magnified and as scanned.

    python3 examples/paper_specimens.py          # writes out/specimens/teamB_*.png
Small on purpose (shared CPUs): 5 mm crops at 1200 dpi, 14 mm at 400 dpi.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from inkwell import schema  # noqa: E402
from inkwell.sim import Sim  # noqa: E402

OUT = ROOT / "out" / "specimens"
P, PR = schema.paper_schema()
NAMES = list(PR)


def paper_tile(name, mm, dpi, light=(-0.35, -0.35, 0.87), ink=False, seed=11):
    vals = schema.resolve(P, PR, name, {}, "paper")
    with Sim(mm[0], mm[1], dpi=dpi, seed=seed) as s:
        s.set_paper(vals)
        if ink:
            k = s.define_ink("k", schema.resolve(*schema.ink_schema(), "india", {}))
            T = schema.tool_types()["brush"]
            pen = s.tool("brush", schema.resolve(T.params, T.presets, T.default_preset, {}, "t"))
            s.load(pen, k)
            n = 400
            smp = np.zeros((n, 13))
            smp[:, 0] = s.time + np.linspace(0.01, 0.6, n)
            smp[:, 1] = np.linspace(1.5, mm[0] - 1.5, n)
            smp[:, 2] = mm[1] * 0.72 + 0.6 * np.sin(np.linspace(0, 6, n))
            smp[:, 4] = 0.6
            smp[:, 5] = np.radians(30)
            s.stroke(pen, smp)
            s.wait(3.0)
        return s.render(light=light)


def sheet(fname, cells, cols, label_h=16):
    h, w = cells[0][1].shape[:2]
    rows = (len(cells) + cols - 1) // cols
    im = Image.new("RGB", (cols * w, rows * (h + label_h)), (40, 40, 40))
    d = ImageDraw.Draw(im)
    for k, (name, a) in enumerate(cells):
        x, y = (k % cols) * w, (k // cols) * (h + label_h)
        im.paste(Image.fromarray(a), (x, y + label_h))
        d.text((x + 4, y + 2), name, fill=(235, 235, 235))
    im.save(OUT / fname)
    print("wrote", OUT / fname, im.size)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["mag", "rake", "scan"]
    if "mag" in which:      # 5 x 5 mm at 1200 dpi, scanner light
        sheet("teamB_magnified.png", [(n, paper_tile(n, (5, 5), 1200)) for n in NAMES], 5)
    if "rake" in which:     # same crops under a raking light from the left
        sheet("teamB_raking.png", [(n, paper_tile(n, (5, 5), 1200, light=(-0.94, -0.05, 0.34)))
                                   for n in NAMES], 5)
    if "scan" in which:     # 14 x 11 mm at 400 dpi with a pen line, as an illustrator sees it
        sheet("teamB_scan400.png", [(n, paper_tile(n, (14, 11), 400, ink=True)) for n in NAMES], 5)
