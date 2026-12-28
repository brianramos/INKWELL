"""Simulated providence. One draw of the renderer's clock per sheet.

The epoch is real time, independent of the fictional time in the NIB. A
session is local to the current context. Only an explicit session shares
one draw across multiple calls (e.g. the pieces of one physical sheet).
"""
from __future__ import annotations

import contextlib
import contextvars
from dataclasses import dataclass, field
import os
import time

MODES = ("epoch", "entropy", "fixed")
_MASK = (1 << 64) - 1
_CURRENT = contextvars.ContextVar("inkwell_providence", default=None)


def _mix(x):
    """SplitMix64 finalizer, matching iw_hash64. For simulation only."""
    x = (x + 0x9E3779B97F4A7C15) & _MASK
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & _MASK
    return x ^ (x >> 31)


@dataclass(frozen=True)
class Providence:
    mode: str
    epoch_ns: int | None
    _root: int = field(repr=False)

    def seed(self, salt=1, stream="sheet"):
        """Combine an authored seed with this impression and a stream name."""
        salt = int(salt)
        if self.mode == "fixed":
            return salt
        key = self._root
        for b in stream.encode("utf-8"):
            key = _mix(key ^ b)
        return _mix(key ^ _mix(salt))

    def rng(self, salt, stream="drawing"):
        import numpy as np
        return np.random.default_rng(self.seed(salt, stream))


def resolve(mode=None):
    if isinstance(mode, Providence):
        return mode
    if mode is None:
        active = _CURRENT.get()
        if active is not None:
            return active
        mode = os.environ.get("INKWELL_PROVIDENCE", "epoch")
    if mode not in MODES:
        raise ValueError(f"Unknown INKWELL providence {mode!r}. Choose epoch, entropy or fixed.")
    if mode == "fixed":
        return Providence(mode, None, 0)
    stamp = time.time_ns()
    root = _mix(stamp)
    if mode == "entropy":
        # Read the kernel's entropy supply, never the contents of the host.
        data = os.urandom(16)
        for i in (0, 8):
            root = _mix(root ^ int.from_bytes(data[i:i+8], "little"))
    return Providence(mode, stamp, root)


@contextlib.contextmanager
def session(mode=None):
    """Use one impression for authoring, NIB expressions and simulation."""
    instance = resolve(mode)
    token = _CURRENT.set(instance)
    try:
        yield instance
    finally:
        _CURRENT.reset(token)
