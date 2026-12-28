"""Canonical NIB-JSON -> simulated sheet -> image.  OWNER: core.

This is the only place that walks the event list. Event semantics are
specified in docs/NIB.md section 7; times come pre-computed from the
compiler (absolute 't' on each event).

Quality (`quality=` here, `--quality` on the CLI, `$INKWELL_QUALITY`):
  final  full wet physics at the page dpi (default)
  draft  Team C's draft fluid (every deposit resolves at once into its dried
         state: no film flow, no smear, no settle cost) at DRAFT_DPI (150) unless
         a dpi is given. For layout and composition previews.

Renders take an inter-process lock (/tmp/inkwell_render.lock, fcntl.flock) so
that several illustrators sharing a machine queue instead of thrashing the CPU
and running out of memory. Set INKWELL_NO_LOCK=1 to skip it.
"""
from __future__ import annotations

import contextlib
import os
import sys
import time as _time
from pathlib import Path

import numpy as np
from PIL import Image

from . import nib
from .nib.interp import sample_stroke
from .sim import Sim
from .inspection import parse_crop, pixel_box, write_scan

QUALITIES = ("draft", "final")
DRAFT_DPI = 150.0
LOCK_PATH = os.environ.get("INKWELL_LOCK_PATH", "/tmp/inkwell_render.lock")


def resolve_quality(quality: str | None) -> str:
    q = (quality or os.environ.get("INKWELL_QUALITY") or "final").strip().lower()
    if q in ("0", "preview"):
        q = "draft"
    if q not in QUALITIES:
        raise ValueError(f"quality must be one of {QUALITIES}, not {quality!r}")
    return q


@contextlib.contextmanager
def render_lock(label: str = "", quiet: bool = False):
    """Serialise native renders across processes (fcntl.flock on LOCK_PATH).

    Blocks while another process renders and prints one 'waiting for render lock'
    line when it has to wait. INKWELL_NO_LOCK=1 disables it. Re-entrant within a
    process (a nested call does not wait on itself)."""
    if os.environ.get("INKWELL_NO_LOCK", "") not in ("", "0") or render_lock.depth > 0:
        render_lock.depth += 1
        try:
            yield 0.0
        finally:
            render_lock.depth -= 1
        return
    import fcntl
    fd = os.open(LOCK_PATH, os.O_RDWR | os.O_CREAT, 0o666)
    waited = 0.0
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not quiet:
                print(f"waiting for render lock\u2026 ({LOCK_PATH}{': ' + label if label else ''})",
                      file=sys.stderr, flush=True)
            t0 = _time.time()
            fcntl.flock(fd, fcntl.LOCK_EX)
            waited = _time.time() - t0
            if not quiet:
                print(f"got render lock after {waited:.0f}s", file=sys.stderr, flush=True)
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()} {label}\n".encode())
        except OSError:
            pass
        render_lock.depth += 1
        try:
            yield waited
        finally:
            render_lock.depth -= 1
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


render_lock.depth = 0


def build(doc: dict, dpi: float | None = None, verbose=False, quality: str | None = None, *, providence=None) -> Sim:
    """Run every event of a canonical document and return the simulated sheet.

    dpi=None uses the page dpi (final) or DRAFT_DPI (draft)."""
    q = resolve_quality(quality)
    page = doc["page"]
    if dpi is None:
        dpi = float(page.get("dpi", 400))
        if q == "draft":
            dpi = min(dpi, DRAFT_DPI)
    dpi = float(dpi)
    s = Sim(page["width"], page["height"], dpi=dpi, seed=int(page.get("seed", 1)),
            providence=providence)
    s.set_quality(q)
    s.set_paper(doc["papers"][doc["sheet"]]["params"])
    ink_ids = {name: s.define_ink(name, d["params"]) for name, d in doc["inks"].items()}
    tools = {name: s.tool(d["type"], d["params"], name) for name, d in doc["tools"].items()}
    t0 = _time.time()
    pen_salt = None
    for e in doc["events"]:
        op = e["op"]
        if op in ("dip", "refill"):
            s.advance(e["t"])
            s.load(tools[e["tool"]], ink_ids[e["ink"]], e["depth"], e["dwell"], e["wipe"])
        elif op == "wait":
            s.advance(e["t"] + e["dt"])
        elif op == "stroke":
            smp = sample_stroke(e, s.px_mm)
            if "seed" in e:
                s.stroke_salt(e["seed"])
            st = s.stroke(tools[e["tool"]], smp)
            if "seed" in e:
                s.stroke_salt(pen_salt)
            if verbose:
                print(f"  stroke t={e['t']:.2f}s {e['tool']}: {st.nsamples} samples, "
                      f"{st.length_mm:.1f} mm, {st.deposited_ul:.3f} uL")
        elif op == "blot":
            x, y, w, h = e["rect"]
            s.advance(e["t"])
            s.blot(x, y, x + w, y + h, e["pressure"], e["dwell"], e["absorbency"])
        elif op == "wipe":
            s.advance(e["t"])
            if e.get("tool") in tools:
                s.wipe(tools[e["tool"]], float(e.get("amount", 0.5)))
        elif op == "seed":
            s.advance(e["t"])
            pen_salt = e["seed"]
            s.stroke_salt(pen_salt)
        elif op == "rotate-paper":
            s.advance(e["t"])          # frames already applied by the compiler
        else:
            raise ValueError(f"unknown event op {op!r}")
    s.advance(doc.get("duration", s.time) + float(doc.get("settle", 0.0)))
    if verbose:
        print(f"  simulated {doc.get('duration', 0):.1f}s of drawing in {_time.time() - t0:.2f}s wall"
              f" ({q}, {dpi:g} dpi)")
    return s


def render_doc(doc: dict, out, dpi=None, supersample=1, settle=None, verbose=False, gray=False,
               quality: str | None = None, lock: bool = True, label: str = "", crop=None, *, providence=None) -> dict:
    """Simulate a canonical document and write the PNG (under the render lock).

    A crop saves scanner work only. Replay all upstream and downstream events
    so material, timing, transported ink and tool state match the whole sheet."""
    if settle is not None:
        doc = dict(doc, settle=settle)
    if supersample not in (1, 2, 4):
        raise ValueError("supersample must be 1, 2 or 4")
    crop = parse_crop(crop)
    mm = [doc['page']['width'], doc['page']['height']]
    if crop and (crop[0]+crop[2] > mm[0]+1e-8 or crop[1]+crop[3] > mm[1]+1e-8):
        raise ValueError("crop exceeds the sheet")
    q = resolve_quality(quality)
    ctx = render_lock(label or str(out)) if lock else contextlib.nullcontext(0.0)
    with ctx as waited:
        t0 = _time.time()
        s = build(doc, dpi=dpi, verbose=verbose, quality=q, providence=providence)
        try:
            size = s.W // supersample, s.H // supersample
            x, y, r, b = pixel_box(crop, size, mm)
            region = (x, y, r-x, b-y)
            img = s.render(supersample=supersample, gray=gray, region=region)
        finally:
            mem = s.memory_bytes
            s.close()
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        out_dpi = s.dpi / supersample
        write_scan(Image.fromarray(img), out,
                   dict(dpi=out_dpi, mm=mm, size=size, origin=[x,y], extent=[r-x,b-y],
                        quality=q, providence=s.providence.mode, epoch_ns=s.providence.epoch_ns))
        info = {"out": str(out), "size": img.shape[:2][::-1], "dpi": out_dpi, "quality": q,
                "seconds": round(_time.time() - t0, 3), "waited": round(waited or 0.0, 1),
                "memory_mb": round(mem / 2**20, 1),
                "providence": s.providence.mode, "epoch_ns": s.providence.epoch_ns,
                "strokes": sum(1 for e in doc["events"] if e["op"] == "stroke"),
                "drawing_s": round(float(doc.get("duration", 0.0)), 1)}
    return info


def render_file(src, out, dpi=None, supersample=1, settle=None, verbose=False, gray=False,
                quality: str | None = None, lock: bool = True, crop=None, *, providence=None) -> dict:
    from .providence import session
    # Draw once, after any queueing, before the first NIB rand() expression.
    ctx = render_lock(str(src)) if lock else contextlib.nullcontext(0.0)
    with ctx as waited, session(providence) as impression:
        doc = nib.load(src)
        for w in doc.get("warnings", []):
            print("warning:", w)
        info = render_doc(doc, out, dpi=dpi, supersample=supersample, settle=settle, verbose=verbose,
                          gray=gray, quality=quality, lock=False, label=str(src), crop=crop,
                          providence=impression)
        info["waited"] = round(waited or 0., 1)
        return info
