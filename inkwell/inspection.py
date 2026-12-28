"""One physical coordinate convention for the scanner and saved impressions."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, PngImagePlugin

TAG = "inkwell.sheet"


def parse_crop(text):
    """Parse a page rectangle in mm. Bounds are checked by pixel_box."""
    if text is None:
        return None
    if isinstance(text, str):
        text = text.split(",")
    try:
        box = tuple(map(float, text))
    except (ValueError, TypeError):
        box = ()
    if (len(box) != 4 or not all(map(math.isfinite, box))
            or min(box[:2]) < 0 or min(box[2:]) <= 0):
        raise ValueError("use x,y,width,height in mm with x,y >= 0 and positive dimensions")
    return box


def pixel_box(rect, size, mm, origin=(0, 0), available=None):
    """Half-open rectangle. Round sheet endpoints independently, even on a nested crop."""
    width, height = size
    sw, sh = mm
    ox, oy = origin
    aw, ah = available or size
    if rect is None:
        return (0, 0, aw, ah)
    x, y, w, h = parse_crop(rect)
    if x + w > sw + 1e-8 or y + h > sh + 1e-8:
        raise ValueError(f"crop exceeds the {sw:g} x {sh:g} mm sheet")
    sx, sy = width / sw, height / sh
    l, t = round(x*sx) - ox, round(y*sy) - oy
    r, b = round((x+w)*sx) - ox, round((y+h)*sy) - oy
    if l < 0 or t < 0 or r > aw or b > ah:
        raise ValueError("crop extends outside this saved region (use original page coordinates)")
    if r <= l or b <= t:
        raise ValueError("crop is smaller than one pixel at this resolution")
    return l, t, r, b


def write_scan(image, out, meta):
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    tag = PngImagePlugin.PngInfo()
    tag.add_text(TAG, json.dumps(meta, separators=(",", ":"), allow_nan=False))
    image.save(path, format="PNG", dpi=(meta['dpi'],)*2, pnginfo=tag)


def inspect_scan(src, crop=None, out=None, *, paper=None, threshold=0.55, dpi=None):
    """Measure and optionally save pixels from an existing sheet, without a new draw."""
    if out and (Path(src).resolve() == Path(out).resolve() or
                (Path(out).exists() and Path(src).samefile(out))):
        raise ValueError("choose a separate output to keep the original impression")
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be a fraction in (0, 1]")
    with Image.open(src) as scan:
        if scan.format != "PNG" or scan.mode not in ("RGB", "L"):
            raise ValueError("expected an RGB or gray PNG impression")
        if TAG in scan.info and dpi is None:
            try:
                meta = json.loads(scan.info[TAG])
                for name in ("size", "mm", "origin"):
                    a,b = meta[name]
                    if not all(math.isfinite(v) and v >= 0 for v in (a,b)):
                        raise ValueError
                if (min(*meta["mm"], *meta["size"], meta['dpi']) <= 0 or
                    not math.isfinite(meta['dpi']) or
                    any(type(v) is not int for v in meta['size'] + meta['origin']) or
                    meta['extent'] != list(scan.size) or
                    any(o+w > n for o,w,n in zip(meta['origin'], scan.size, meta['size']))):
                    raise ValueError
            except (TypeError, KeyError, ValueError, OverflowError) as exc:
                raise ValueError("invalid sheet metadata, use --dpi to treat as a new image") from exc
        else:
            if dpi is None:
                dpi = scan.info.get('dpi', (0.,))[0]
            if not math.isfinite(dpi) or dpi <= 0:
                raise ValueError("supply a positive --dpi for an untagged PNG")
            meta = dict(size=scan.size, origin=(0,0), mm=[n*25.4/dpi for n in scan.size], dpi=dpi)
        def select(rect):
            return pixel_box(rect, meta["size"], meta["mm"], meta["origin"], scan.size)
        def mean_rgb(im):
            return np.asarray(im.convert("RGB")).mean(axis=-1)
        l,t,r,b = select(crop)
        tile = scan.crop((l,t,r,b))
        white = float(np.median(mean_rgb(scan.crop(select(paper))))) if paper is not None else 255.
        if white <= 0:
            raise ValueError("paper reference is black, sample a blank margin")
        values = mean_rgb(tile)
        ox,oy = meta['origin']
        meta.update(origin=[ox+l,oy+t], extent=list(tile.size))
        if out:
            write_scan(tile, out, meta)
        dark = int(np.count_nonzero(values < threshold * white))
        return dict(sheet_box_px=[ox+l,oy+t,ox+r,oy+b], size=tile.size,
                    dpi=meta["dpi"], paper_RGB=white, cutoff=round(threshold*white, 9),
                    dark_px=dark, pixels=values.size, dark_pct=round(100*dark/values.size, 4),
                    mean_RGB=round(float(values.mean()), 4), providence=meta.get("providence"),
                    quality=meta.get("quality"), out=str(out) if out else None)
