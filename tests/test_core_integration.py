"""Core integration: wipe events (RFC-E1), draft/final quality, the render lock."""
import os
import subprocess
import sys

import numpy as np

from inkwell import nib, render
from inkwell.render import build

SRC = """nib 0
page size=(30mm, 20mm) dpi=300 seed=4
paper sheet = bristol-smooth
ink k = india
tool g = nikko-g
tool b = sable-2
dip g k
dip b k
stroke tool=g { @0 x=4 y=5 F=0.2  @0.2 x=20 y=5 F=0.6 }
%s
stroke tool=b { @0 x=4 y=12 F=0.3  @0.25 x=24 y=12 F=0.5 }
"""


def _reservoirs(doc, quality="final"):
    s = build(doc, quality=quality)
    out = {n: s.query(s.tools[n], "reservoir") for n in ("g", "b")}
    s.close()
    return out


def test_wipe_event_removes_load():
    plain = nib.loads(SRC % "")
    wiped = nib.loads(SRC % "wipe g amount=0.8\nwipe b amount=0.9")
    assert any(e["op"] == "wipe" for e in wiped["events"])
    r0, r1 = _reservoirs(plain), _reservoirs(wiped)
    assert r1["g"] < 0.5 * r0["g"], (r0, r1)
    assert r1["b"] < 0.6 * r0["b"], (r0, r1)


def test_draft_quality_is_low_dpi_and_dries_at_once():
    doc = nib.loads(SRC % "")
    s = build(doc, quality="draft")
    assert s.dpi == render.DRAFT_DPI and s.quality == "draft"
    assert float(s.field("film").max()) == 0.0          # nothing left standing wet
    assert float(s.field("dep_pig").max()) > 0.5
    img = s.render(gray=True)
    s.close()
    assert img.min() < 60 and np.median(img) > 200


def test_render_lock_excludes_other_processes(tmp_path, monkeypatch):
    lock = str(tmp_path / "lock")
    monkeypatch.setattr(render, "LOCK_PATH", lock)
    monkeypatch.delenv("INKWELL_NO_LOCK", raising=False)
    probe = ("import fcntl, os, sys\n"
             "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)\n"
             "try:\n    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); print('free')\n"
             "except BlockingIOError:\n    print('held')\n")
    with render.render_lock("test", quiet=True):
        with render.render_lock("nested", quiet=True):          # re-entrant in-process
            held = subprocess.run([sys.executable, "-c", probe, lock], capture_output=True, text=True)
    free = subprocess.run([sys.executable, "-c", probe, lock], capture_output=True, text=True)
    assert held.stdout.strip() == "held" and free.stdout.strip() == "free"
