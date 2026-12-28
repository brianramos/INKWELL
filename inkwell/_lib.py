"""ctypes bindings for lib/libinkwell.so.  OWNER: core.

Mirrors src/inkwell.h exactly. If you need a new C entry point, add it to
inkwell.h via an ABI RFC and declare its prototype here.
"""
from __future__ import annotations

import ctypes as C
import os
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LIBPATH = Path(os.environ.get("INKWELL_LIB", ROOT / "lib" / "libinkwell.so"))
ABI_VERSION = 1

# ---- field enums (keep in sync with inkwell.h) ---------------------------
PAPER_FIELDS = ["height", "fiber", "orient_c", "orient_s", "sizing", "absorb",
                "capacity", "albedo", "aux0"]
WET_FIELDS = ["film", "film_pig", "film_dye", "abs", "abs_pig", "abs_dye",
              "dep_pig", "stain", "binder", "tdep", "ink", "aux0", "aux1"]
TILE = 64
SAMPLE_COLS = ["t", "x", "y", "z", "F", "tilt", "azimuth", "rotation",
               "vx", "vy", "ax", "ay", "flags"]
S_FIRST, S_LAST, S_LIFTED = 1, 2, 4


class KV(C.Structure):
    _fields_ = [("key", C.c_char_p), ("val", C.c_double)]


class SimConfig(C.Structure):
    _fields_ = [("width_mm", C.c_double), ("height_mm", C.c_double), ("dpi", C.c_double),
                ("seed", C.c_uint64), ("dt_max", C.c_double), ("dt_idle_max", C.c_double),
                ("threads", C.c_int), ("reserved", C.c_double * 8)]


class ShadeParams(C.Structure):
    _fields_ = [("light_dir", C.c_double * 3), ("exposure", C.c_double), ("noise", C.c_double),
                ("mtf_sigma_px", C.c_double), ("supersample", C.c_int), ("gray", C.c_int),
                ("reserved", C.c_double * 8)]


class StrokeStats(C.Structure):
    _fields_ = [("deposited_ul", C.c_double), ("picked_ul", C.c_double),
                ("length_mm", C.c_double), ("duration_s", C.c_double),
                ("nsamples", C.c_int), ("nstamps", C.c_int), ("nfluid_steps", C.c_int),
                ("reserved", C.c_double * 8)]


def _build_if_needed() -> None:
    if LIBPATH.exists():
        return
    subprocess.run(["make", "-s", "-C", str(ROOT)], check=True)


_lib = None


def lib():
    """Load (building if missing) and return the configured CDLL."""
    global _lib
    if _lib is not None:
        return _lib
    _build_if_needed()
    L = C.CDLL(str(LIBPATH))
    vp, d, i, u64 = C.c_void_p, C.c_double, C.c_int, C.c_uint64
    fp = C.POINTER(C.c_float)
    sig = {
        "iw_abi_version": (i, []),
        "iw_last_error": (C.c_char_p, []),
        "iw_sim_coat_error": (i, [vp]),
        "iw_sim_stroke_salt": (None, [vp, i, u64]),
        "iw_sim_seed": (u64, [vp]),
        "iw_sim_create_seeded": (vp, [C.POINTER(SimConfig)]),
        "iw_sim_create": (vp, [C.POINTER(SimConfig)]),
        "iw_sim_destroy": (None, [vp]),
        "iw_sim_px_mm": (d, [vp]),
        "iw_sim_width_px": (i, [vp]),
        "iw_sim_height_px": (i, [vp]),
        "iw_sim_time": (d, [vp]),
        "iw_sim_memory_bytes": (C.c_size_t, [vp]),
        "iw_sim_gather": (None, [vp, i, i, i, i, i, i, C.c_float, fp]),
        "iw_sim_scatter": (None, [vp, i, i, i, i, i, fp]),
        "iw_sim_advance": (None, [vp, d]),
        "iw_ink_define": (i, [vp, C.c_char_p, C.POINTER(KV), i]),
        "iw_paper_set": (i, [vp, C.POINTER(KV), i]),
        "iw_tool_create": (vp, [vp, C.c_char_p, C.POINTER(KV), i]),
        "iw_tool_load": (None, [vp, vp, i, d, d, d]),
        "iw_tool_query": (i, [vp, C.c_char_p, C.POINTER(d)]),
        "iw_tool_wipe": (None, [vp, vp, d]),
        "iw_fluid_set_quality": (None, [vp, i]),
        "iw_tool_types": (i, [C.POINTER(C.c_char_p), i]),
        "iw_stroke_run": (i, [vp, vp, C.POINTER(d), i, C.POINTER(StrokeStats)]),
        "iw_fluid_blot": (None, [vp, d, d, d, d, d, d, d]),
        "iw_render": (i, [vp, C.POINTER(ShadeParams), i, i, i, i, C.POINTER(C.c_uint8)]),
    }
    for name, (res, args) in sig.items():
        f = getattr(L, name)
        f.restype = res
        f.argtypes = args
    v = L.iw_abi_version()
    if v != ABI_VERSION:
        raise RuntimeError(f"libinkwell ABI {v} != python ABI {ABI_VERSION}; run make")
    _lib = L
    return L


def kv_array(params: dict) -> tuple:
    """dict[str, float] -> (KV array, n, keepalive)."""
    items = [(k.encode(), float(v)) for k, v in params.items()
             if isinstance(v, (int, float)) and not isinstance(v, bool) or isinstance(v, bool)]
    arr = (KV * max(1, len(items)))()
    keep = []
    for j, (k, v) in enumerate(items):
        b = C.c_char_p(k)
        keep.append(b)
        arr[j].key = k
        arr[j].val = v
    return arr, len(items), keep


def as_samples(a: np.ndarray) -> np.ndarray:
    a = np.ascontiguousarray(a, dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != len(SAMPLE_COLS):
        raise ValueError(f"samples must be (n,{len(SAMPLE_COLS)}) float64: {SAMPLE_COLS}")
    return a
