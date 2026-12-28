"""Python handle on one simulated sheet.  OWNER: core.

    s = Sim(width_mm=100, height_mm=60, dpi=600, seed=1)
    s.set_paper(params)                    # canonical paper params (base units)
    ink = s.define_ink("india", params)
    pen = s.tool("pointed-nib", params)
    s.load(pen, ink, depth=3, dwell=0.4, wipe=0.3)
    s.stroke(pen, samples)                 # (n,13) array, see _lib.SAMPLE_COLS
    s.wait(2.0)
    img = s.render()                       # HxWx3 uint8 (sRGB)
    s.field("film")                        # numpy view of a field (debug/tests)
"""
from __future__ import annotations

import ctypes as C
import os

import numpy as np

from . import schema
from ._lib import (PAPER_FIELDS, WET_FIELDS, ShadeParams, SimConfig, StrokeStats,
                   as_samples, kv_array, lib)


class Sim:
    def __init__(self, width_mm, height_mm, dpi=400, seed=1, dt_max=0.004, threads=None, *, providence=None):
        self.h = None
        from .providence import resolve
        self.providence = resolve(providence)
        self.seed = self.providence.seed(seed)
        # 2 threads on the shared machine (ARCHITECTURE.md 7); a dedicated render box
        # may set INKWELL_THREADS=4. A single impression shares one seed across threads.
        if threads is None:
            threads = max(1, int(os.environ.get("INKWELL_THREADS", "2") or 2))
        self.L = lib()
        cfg = SimConfig(width_mm=width_mm, height_mm=height_mm, dpi=dpi, seed=self.seed,
                        dt_max=dt_max, dt_idle_max=0.25, threads=threads)
        self.h = self.L.iw_sim_create_seeded(C.byref(cfg))
        if not self.h:
            raise RuntimeError(self.L.iw_last_error().decode())
        self.dpi, self.width_mm, self.height_mm = dpi, width_mm, height_mm
        self.px_mm = self.L.iw_sim_px_mm(self.h)
        self.W, self.H = self.L.iw_sim_width_px(self.h), self.L.iw_sim_height_px(self.h)
        self.tools, self.inks = {}, {}
        self.stats = []

    def close(self):
        if self.h:
            self.L.iw_sim_destroy(self.h)
            self.h = None

    __del__ = close

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # -- setup ------------------------------------------------------------
    def set_paper(self, params: dict):
        P, _ = schema.paper_schema()
        arr, n, _keep = kv_array(schema.to_c_kv(P, params))
        self.L.iw_paper_set(self.h, arr, n)

    def define_ink(self, name: str, params: dict) -> int:
        P, _ = schema.ink_schema()
        arr, n, _keep = kv_array(schema.to_c_kv(P, params))
        i = self.L.iw_ink_define(self.h, name.encode(), arr, n)
        self.inks[name] = i
        return i

    def tool(self, ttype: str, params: dict, name: str | None = None):
        T = schema.tool_types()[ttype]
        arr, n, _keep = kv_array(schema.to_c_kv(T.params, params))
        t = self.L.iw_tool_create(self.h, ttype.encode(), arr, n)
        if not t:
            raise RuntimeError(f"cannot create tool of type {ttype}")
        if name:
            self.tools[name] = t
        return t

    def set_quality(self, quality: str = "final"):
        """'final' (full wet physics) or 'draft' (deposits resolve at once; Team C)."""
        q = {"draft": 0, "final": 1}[quality]
        self.L.iw_fluid_set_quality(self.h, q)
        self.quality = quality

    # -- events -----------------------------------------------------------
    def load(self, tool, ink_id: int, depth=3.0, dwell=0.4, wipe=0.3):
        self.L.iw_tool_load(tool, self.h, ink_id, depth, dwell, wipe)

    def wipe(self, tool, amount=0.5):
        """Wipe the tool on a rag, removing `amount` (0..1) of its load (NIB `wipe`)."""
        self.L.iw_tool_wipe(tool, self.h, float(amount))

    def stroke_salt(self, value):
        """Set a local tool-noise salt. None returns to the unsalted sheet."""
        self.L.iw_sim_stroke_salt(self.h, value is not None, 0 if value is None else int(value))

    def stroke(self, tool, samples: np.ndarray) -> StrokeStats:
        a = as_samples(samples)
        st = StrokeStats()
        self.L.iw_stroke_run(self.h, tool, a.ctypes.data_as(C.POINTER(C.c_double)), a.shape[0], C.byref(st))
        self.stats.append(st)
        return st

    def advance(self, t: float):
        self.L.iw_sim_advance(self.h, float(t))

    def wait(self, dt: float):
        self.advance(self.time + dt)

    def blot(self, x0, y0, x1, y1, pressure=0.02, dwell=1.0, absorbency=1.0):
        self.L.iw_fluid_blot(self.h, x0, y0, x1, y1, pressure, dwell, absorbency)

    def query(self, tool, key: str) -> float | None:
        v = C.c_double()
        return v.value if self.L.iw_tool_query(tool, key.encode(), C.byref(v)) else None

    @property
    def time(self) -> float:
        return self.L.iw_sim_time(self.h)

    @property
    def memory_bytes(self) -> int:
        return self.L.iw_sim_memory_bytes(self.h)

    # -- output -----------------------------------------------------------
    def render(self, supersample=1, gray=False, noise=0.004, light=(-0.35, -0.35, 0.87),
               region=None) -> np.ndarray:
        """Returns uint8 HxWx3 (or HxW). region=(x0,y0,w,h) in OUTPUT pixels."""
        if self.L.iw_sim_coat_error(self.h):
            raise MemoryError("INKWELL could not store all dry coats")
        sp = ShadeParams()
        sp.light_dir[:] = light
        sp.exposure, sp.noise, sp.mtf_sigma_px = 1.0, noise, 0.35
        sp.supersample, sp.gray = supersample, int(gray)
        ow, oh = self.W // supersample, self.H // supersample
        x0, y0, w, h = region if region else (0, 0, ow, oh)
        nc = 1 if gray else 3
        out = np.zeros((h, w, nc), dtype=np.uint8)
        self.L.iw_render(self.h, C.byref(sp), x0, y0, w, h, out.ctypes.data_as(C.POINTER(C.c_uint8)))
        return out[:, :, 0] if gray else out

    def field(self, name: str, region=None) -> np.ndarray:
        """Copy of a paper or wet field over region=(x0,y0,w,h) sim px (default whole sheet)."""
        kind, idx = (0, PAPER_FIELDS.index(name)) if name in PAPER_FIELDS else (1, WET_FIELDS.index(name))
        x0, y0, w, h = region if region else (0, 0, self.W, self.H)
        out = np.zeros((h, w), dtype=np.float32)
        self.L.iw_sim_gather(self.h, kind, idx, x0, y0, w, h, 0.0,
                             out.ctypes.data_as(C.POINTER(C.c_float)))
        return out
