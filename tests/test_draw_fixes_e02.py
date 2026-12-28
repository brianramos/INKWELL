"""Issue 2 library fixes (inkwell.draw), one test per fix in E01/pages/ENGINE_ISSUES.md.

Geometric checks work on the emitted performance (Page.doc() keys, widths from
page.nominal_widths); one draft render checks the brush overshoot in ink."""
from __future__ import annotations

import importlib.util
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from inkwell import nib  # noqa: E402
from inkwell.draw import ComicPage, Page, Region, balloons, fills, geom, lettering  # noqa: E402
from inkwell.draw.page import brush_overshoot, nominal_widths  # noqa: E402

TEMPLATE = Path(os.environ.get("INKWELL_PAGE_TEMPLATE",
                               Path(__file__).resolve().parents[1] / "examples" / "page_template.py"))
# test outputs go to one kept folder and are overwritten in place (no pytest tmp_path: its
# retention prunes old /tmp/pytest-of-* folders)
OUT = Path(os.environ.get("INKWELL_TEST_OUT", "/tmp/inkwell_test_e02"))


# ------------------------------------------------------------------ helpers
def strokes(pg, tool=None):
    """[(tool, xy (N,2) page mm, F (N,))] of the emitted strokes."""
    out = []
    for e in pg.doc()["events"]:
        if e["op"] == "stroke" and (tool is None or e["tool"] == tool):
            k = e["keys"]
            out.append((e["tool"], np.array([[q["x"], q["y"]] for q in k]), np.array([q["F"] for q in k])))
    return out


def ink_mask(pg, box, res=0.02, scale=1.0, tools=None):
    """Raster (page mm box x0,y0,x1,y1) of the emitted strokes drawn at scale * nominal width."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = box
    W, H = int(math.ceil((x1 - x0) / res)), int(math.ceil((y1 - y0) / res))
    im = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(im)
    for tool, xy, Fv in strokes(pg):
        if tools and tool not in tools:
            continue
        info = pg.tools[tool]
        hw = 0.5 * scale * nominal_widths(info.ttype, info.preset, Fv)
        P = geom.resample(xy, 0.03)
        h = np.interp(geom.cumlen(P), geom.cumlen(xy), hw) if len(xy) > 1 else np.full(len(P), hw[0])
        for (px, py), r in zip(P, h):
            u, v, rp = (px - x0) / res - 0.5, (py - y0) / res - 0.5, max(r / res, 0.5)
            d.ellipse([u - rp, v - rp, u + rp, v + rp], fill=1)
    return np.array(im, bool), (x0, y0, res)


def region_mask(region, frame, shape):
    x0, y0, res = frame
    H, W = shape
    return geom._raster(region, x0, y0, res, W, H)


# ------------------------------------------------------------------ 1
def test_block_layout_width_is_a_hard_limit():
    rng = np.random.default_rng(4)
    words = "THE BUS WAS LATE AGAIN, AND SHE WAITED BY THE MEDIAN WITH THE COFFEE GOING COLD *NOW*".split()
    for trial in range(25):
        text = " ".join(rng.choice(words, size=int(rng.integers(6, 18))))
        W = float(rng.uniform(22, 60))
        lay = lettering.layout(text, 2.4, W, shape="block", align="left")
        assert all(ln.width <= W + 1e-9 for ln in lay.lines), (text, W, [ln.width for ln in lay.lines])
        # the drawn letters stay inside the block too (pen centre lines, small jitter allowance)
        pg = Page(size=(120, 80), seed=trial)
        lettering.letter(pg, text, (10, 10), size=2.4, width=W, layout_obj=lay)
        xs = np.vstack([xy for _, xy, _ in strokes(pg)])[:, 0]
        assert xs.max() <= 10 + W + 0.25 and xs.min() >= 10 - 0.25


# ------------------------------------------------------------------ 2
def test_clipped_brush_ends_stop_short_by_the_overshoot():
    pg = Page(size=(100, 40), seed=2)
    box = Region.rect(20, 5, 60, 30)
    for k, y in enumerate((12, 20, 28)):
        p = [(5, y), (95, y)] if k % 2 == 0 else [(95, y), (5, y)]
        pg.stroke(np.linspace(*p, 120), tool="brush", F=0.9, taper=(0.1, 0.25), clip=box)
    info = pg.tools["brush"]
    for _, xy, Fv in strokes(pg, "brush"):
        hw0 = 0.5 * nominal_widths("brush", info.preset, Fv[:1])[0]
        fwd = 1 if xy[-1, 0] > xy[0, 0] else -1
        x_in, x_out = (20, 80) if fwd > 0 else (80, 20)
        # start: the trailing tip reaches back ov_start; end: the belly front runs ov_end on
        assert (xy[0, 0] - x_in) * fwd >= brush_overshoot(info.preset, Fv[0], "start") + hw0 - 0.6
        assert (x_out - xy[-1, 0]) * fwd >= brush_overshoot(info.preset, Fv[-1], "end") - 0.2


def test_boustro_brush_fill_stays_inside_in_ink():
    """Draft render: a sable boustro spot keeps its ink inside the black (E01 p02 spilled ~2 mm)."""
    from PIL import Image
    from inkwell.render import render_doc
    pg = Page(size=(60, 40), dpi=300, seed=5)
    black = Region.rect(10, 8, 40, 24)
    pg.spot(black, tool="brush", outline_tool="pen", outline_F=0.9, method="boustro")
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "boustro.png"
    render_doc(pg.doc(), out, quality="draft", dpi=300, lock=False)
    im = np.asarray(Image.open(out).convert("L"), float) / 255.0
    px = 25.4 / 300
    yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    X, Y = (xx + 0.5) * px, (yy + 0.5) * px
    outside = (X < 10 - 0.35) | (X > 50 + 0.35) | (Y < 8 - 0.35) | (Y > 32 + 0.35)
    inside = (X > 10.4) & (X < 49.6) & (Y > 8.4) & (Y < 31.6)
    assert (im[outside] < 0.5).mean() < 0.002            # no spill past the edge
    assert (im[inside] > 0.6).mean() < 0.01              # and no paper left inside


# ------------------------------------------------------------------ 3
@pytest.mark.parametrize("width", [2.0, 0.8])
def test_spot_narrow_black_is_covered_without_seam_or_dashes(width):
    pg = Page(size=(60, 20), seed=3)
    slat = Region.rect(10, 8, 40, width)
    pg.spot(slat, tool="brush", outline_tool="pen", outline_F=0.5)
    m, fr = ink_mask(pg, (8, 6, 52, 8 + width + 2))
    reg = region_mask(Region.rect(10.05, 8.05, 39.9, width - 0.1), fr, m.shape)
    assert (m & reg).sum() / reg.sum() > 0.985
    out = region_mask(Region.rect(0, 0, 60, 20) - Region.rect(9.95, 7.95, 40.1, width + 0.1), fr, m.shape)
    assert (m & out).sum() * fr[2] ** 2 < 0.05            # mm^2 of planned ink past the edge


def test_spot_first_ring_survives_the_clip():
    pg = Page(size=(60, 60), seed=1)
    disc = Region.circle((30, 30), 15)
    pg.spot(disc, tool="brush", outline_tool="pen", outline_F=0.5)
    m, fr = ink_mask(pg, (10, 10, 50, 50), res=0.02, tools={"pen"})
    rim = region_mask(Region.circle((30, 30), 14.9) - Region.circle((30, 30), 14.6), fr, m.shape)
    assert (m & rim).sum() / rim.sum() > 0.97


# ------------------------------------------------------------------ 4
def test_spot_cut_in_beside_a_thin_reserved_white():
    pg = Page(size=(60, 40), seed=8)
    crack = Region.poly([(10, 19.8), (50, 19.8), (50, 20.2), (10, 20.2)])   # a 0.4 mm white line
    black = Region.rect(5, 10, 50, 20) - crack
    pg.spot(black, tool="brush", outline_tool="pen", outline_F=0.5)
    m, fr = ink_mask(pg, (4, 9, 56, 31))
    near = region_mask(Region.rect(12, 19.0, 36, 0.75) | Region.rect(12, 20.25, 36, 0.75), fr, m.shape)
    assert (m & near).sum() / near.sum() > 0.97
    gap = region_mask(Region.rect(12, 19.85, 36, 0.3), fr, m.shape)
    assert (m & gap).sum() / gap.sum() < 0.02


# ------------------------------------------------------------------ 5
def test_spot_clip_intersects_with_the_region():
    pg = Page(size=(80, 40), seed=9)
    box = Region.rect(10, 10, 60, 20)
    letters = lettering.text_region("OK", (40, 26), 12, align="center")
    pg.spot(box - letters, tool="pen", outline_tool="pen", F=0.75, outline_F=0.45, clip=box)
    pg2 = Page(size=(80, 40), seed=9)
    pg2.spot(box - letters, tool="pen", outline_tool="pen", F=0.75, outline_F=0.45, method="boustro",
             clip=box)
    for p in (pg, pg2):
        m, fr = ink_mask(p, (8, 8, 72, 32))
        core = region_mask(letters, fr, m.shape) & ~region_mask(
            Region.rect(0, 0, 80, 40) - letters.inset(0.12), fr, m.shape)
        assert (m & core).sum() / max(core.sum(), 1) < 0.01


# ------------------------------------------------------------------ 6
def test_clip_built_on_everything_is_not_empty():
    pg = ComicPage(seed=2)
    p = pg.panel(10, 10, 100, 60)
    iron = Region.circle((50, 30), 8)
    p.stroke([(5, 30), (95, 30)], tool="brush", F=0.6, clip=Region.everything() - iron)
    p.stroke([(5, 50), (95, 50)], tool="pen", F=0.5, clip=Region.everything() - iron)
    st = strokes(pg)
    assert len([s for s in st if s[0] == "brush"]) == 2        # split by the iron, both sides drawn
    assert len([s for s in st if s[0] == "pen"]) == 1
    with pytest.raises(ValueError, match="unbounded"):
        (Region.everything() - iron).mask()


# ------------------------------------------------------------------ 7
def test_stipple_on_an_empty_or_inverted_bbox_draws_nothing():
    pg = Page(size=(40, 40), seed=1)
    empty = Region.rect(0, 0, 5, 5) & Region.rect(10, 10, 5, 5)
    fills.stipple(pg, empty, tone=0.5)
    fills.stipple(pg, Region.rect(5, 5, 0, 3), tone=0.5)
    assert pg.nstrokes == 0


# ------------------------------------------------------------------ 8
def test_thick_contains_is_fast_and_right():
    t = np.linspace(0, 40 * math.pi, 6000)
    line = np.column_stack([10 + t * 0.7, 50 + 20 * np.sin(t / 3)])
    th = balloons._Thick([line], 0.35)
    rng = np.random.default_rng(0)
    P = np.column_stack([rng.uniform(5, 105, 400_000), rng.uniform(25, 75, 400_000)])
    t0 = time.time()
    got = th.contains(P)
    assert time.time() - t0 < 5.0
    from scipy.spatial import cKDTree
    dense = geom.resample(line, 0.005)
    d, _ = cKDTree(dense).query(P)
    sure = np.abs(d - 0.35) > 0.04
    assert np.array_equal(got[sure], (d <= 0.35)[sure])


# ------------------------------------------------------------------ 9
def test_brush_redips_within_its_budget():
    pg = Page(size=(120, 80), seed=4)
    pg.spot(Region.rect(10, 10, 100, 60), tool="brush", outline_tool="pen", method="boustro", F=0.42)
    assert pg._budget(pg.tools["brush"]) == pytest.approx(90.0)
    pg.width("bigbrush")
    assert pg._budget(pg.tools["bigbrush"]) == pytest.approx(90.0 * 3 / (4.0 / 2.4))
    used, worst = 0.0, 0.0
    for e in pg.doc()["events"]:
        if e["op"] == "dip" and e["tool"] == "brush":
            used = 0.0
        elif e["op"] == "stroke" and e["tool"] == "brush":
            xy = np.array([[k["x"], k["y"]] for k in e["keys"]])
            Fm = np.mean([k["F"] for k in e["keys"]])
            used += geom.length(xy) * max(1.0, Fm / 0.5)
            worst = max(worst, used)
    assert 0 < worst <= 90.0 * 1.02


# ------------------------------------------------------------------ 10
def test_small_reversed_five_keeps_its_notch_black():
    pg = Page(size=(40, 20), seed=1010)
    letters = lettering.text_region("2005", (20, 11), 2.4, fnt="timesr", align="center", mono=2.1,
                                    jitter=1.0, seed=7)
    x0, y0, x1, y1 = letters.bbox()
    band = Region.rect(x0 - 1.6, y0 - 1.6, x1 - x0 + 3.2, y1 - y0 + 3.2)
    pg.spot(band - letters, tool="pen", outline_tool="pen", F=0.75, outline_F=0.45)
    m, fr = ink_mask(pg, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), res=0.01)
    black = band - letters
    sd, (sx, sy, sr) = geom.signed_distance(black, 0.01)
    deep = np.zeros(m.shape, bool)
    H, W = m.shape
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    X, Y = sx + 0, sy + 0
    cx, cy = fr[0] + (jj + 0.5) * fr[2], fr[1] + (ii + 0.5) * fr[2]
    si = np.clip(((cy - sy) / sr).astype(int), 0, sd.shape[0] - 1)
    sj = np.clip(((cx - sx) / sr).astype(int), 0, sd.shape[1] - 1)
    deep = sd[si, sj] > 0.08                       # black that is not just the hairline at its edge
    from scipy.ndimage import label
    lab, n = label(deep & ~m)
    biggest = max((np.sum(lab == k + 1) for k in range(n)), default=0) * fr[2] ** 2
    assert biggest < 0.02                          # no paper hole of 0.02 mm^2 in the black


# ------------------------------------------------------------------ 11
def _strip_use(text):
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith("use ink=")) + "\n"


def test_cartridge_and_dip_inks_compile_without_spurious_warnings():
    pg = ComicPage(seed=7)
    pg.ink("d3", "india", optical_density=0.35, od_per_um=0.06)
    pg.tool("d3rule", "rapido-018", ink="d3")
    pg.tool("d3brush", "sable-2", ink="d3")
    p = pg.panel(10, 10, 150, 60)
    p.line((5, 5), (60, 10), tool="pen", F=0.6)
    pg.dip("d3brush")
    p.stroke([(5, 20), (70, 22)], tool="d3brush", F=0.4)
    p.ruler((5, 30), (90, 30), tool="d3rule")
    p.line((5, 40), (60, 45), tool="pen", F=0.6)
    p.ruler((5, 50), (90, 50), tool="tech")
    p.stroke([(80, 20), (140, 25)], tool="brush", F=0.5)
    p.ruler((5, 55), (90, 55), tool="d3rule")
    text = pg.text()
    assert "use ink=" in text
    doc = nib.loads(text)
    assert not [w for w in doc.get("warnings", []) if "says ink=" in str(w)]
    old = nib.loads(_strip_use(text))                    # what E01 emitted: same events, warnings
    assert [w for w in old.get("warnings", []) if "says ink=" in str(w)]
    strip = lambda d: [{k: v for k, v in e.items()} for e in d["events"]]  # noqa: E731
    assert strip(doc) == strip(old)                      # the render is unchanged
    ink_of = {e["tool"]: e["ink"] for e in doc["events"] if e["op"] == "stroke"}
    assert ink_of["d3rule"] == "d3" and ink_of["pen"] == "india"


# ------------------------------------------------------------------ 12
def test_template_run_emits_once_and_parses_the_saved_file(monkeypatch):
    from inkwell.draw import page as pagemod
    spec = importlib.util.spec_from_file_location("e02_template", TEMPLATE)
    tpl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tpl)
    calls = {"lines": 0, "text": 0, "compile": 0}
    orig_lines = pagemod.Page._lines

    def lines(self):
        calls["lines"] += 1
        return orig_lines(self)
    monkeypatch.setattr(pagemod.Page, "_lines", lines)
    monkeypatch.setattr(pagemod.Page, "compile", lambda self: calls.__setitem__("compile", 1))

    def draw(pg):
        p = pg.panel(10, 10, 150, 70)
        p.border()
        p.caption("THE MEDIAN.", at=(3, 3), width=40)
        p.spot(Region.rect(5, 30, 60, 20), tool="bigbrush", outline_tool="pen", method="boustro")

    OUT.mkdir(parents=True, exist_ok=True)
    tpl.run(3, draw, ["--nib-only", "--out", str(OUT)])
    nibf = OUT / "p03.nib"
    assert nibf.exists() and calls["lines"] == 1 and calls["compile"] == 0
    doc = nib.loads(nibf.read_text())
    assert sum(1 for e in doc["events"] if e["op"] == "stroke") > 50
