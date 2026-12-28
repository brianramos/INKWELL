"""SVG path data -> dense polyline in mm (paper frame).  OWNER: Team A.

Supports M L H V C S Q T A Z, absolute and relative, implicit command
repetition, packed numbers ("10-5.5.5") and packed arc flags ("0 0110,10").
Arcs are true elliptical arcs (SVG 1.1 F.6.5 endpoint -> centre conversion,
with F.6.6 out-of-range radius correction).

    sample(d, step=0.25) -> [(x, y), ...]
    sample_ex(d, step)   -> (points, corners)   corners: indices of tangent breaks

Errors raise PathError (a ValueError) whose `.offset` is the character index
in `d` where the problem is, so callers can point at the exact column.
"""
from __future__ import annotations

import math
import re

MAX_POINTS = 400_000          # 100 m of path at 0.25 mm
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CMDS = "MmLlHhVvCcSsQqTtAaZz"
_NARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


class PathError(ValueError):
    def __init__(self, msg, offset=0):
        super().__init__(msg)
        self.offset = offset


def _scan(d: str):
    """-> list of (kind, value, offset): kind 'C' command or 'N' number."""
    out, i, n = [], 0, len(d)
    while i < n:
        c = d[i]
        if c in " \t\r\n,":
            i += 1
            continue
        if c in _CMDS:
            out.append(("C", c, i))
            i += 1
            continue
        m = _NUM.match(d, i)
        if m:
            out.append(("N", m.group(), i))
            i = m.end()
            continue
        hint = ""
        if c.isalpha():
            hint = f" (path commands are {' '.join(_CMDS[::2])}, and their lowercase relative forms)"
        raise PathError(f"unexpected {c!r} in path data{hint}", i)
    return out


def sample_ex(d: str, step: float = 0.25):
    toks = _scan(d)
    if not toks:
        raise PathError("path data is empty", 0)
    pts: list = []
    corners: list = []
    i, cmd, cmd_off = 0, None, 0
    x = y = sx = sy = 0.0
    lc = None                  # last control point for S/T
    lcmd = ""
    tan_in = None              # direction arriving at the current point

    def nums(k, flags=()):
        nonlocal i
        out = []
        for j in range(k):
            if i >= len(toks) or toks[i][0] != "N":
                off = toks[i][2] if i < len(toks) else len(d)
                raise PathError(f"path command {cmd} needs {k} numbers, found {j}", off)
            s = toks[i][1]
            if j in flags:
                # arc flags are single characters and may be packed: "0110,10"
                if s[0] not in "01":
                    raise PathError(f"arc flag must be 0 or 1, found {s!r}", toks[i][2])
                if len(s) > 1:
                    rest = s[1:]
                    toks[i] = ("N", s[0], toks[i][2])
                    toks.insert(i + 1, ("N", rest, toks[i][2] + 1))
                    s = s[0]
            try:
                v = float(s)
            except ValueError:
                raise PathError(f"bad number {s!r}", toks[i][2])
            if not math.isfinite(v) or abs(v) > 1e6:
                raise PathError(f"number {s!r} out of range (|v| <= 1e6 mm)", toks[i][2])
            out.append(v)
            i += 1
        return out

    def push(p):
        if len(pts) >= MAX_POINTS:
            raise PathError(f"path too long (more than {MAX_POINTS * step / 1000:.0f} m of line)", cmd_off)
        pts.append(p)

    def mark_corner(direction):
        nonlocal tan_in
        if direction is None:
            return
        if tan_in is not None and pts:
            c = tan_in[0] * direction[0] + tan_in[1] * direction[1]
            if c < math.cos(math.radians(2.0)):
                if not corners or corners[-1] != len(pts) - 1:
                    corners.append(len(pts) - 1)

    def unit(dx, dy):
        L = math.hypot(dx, dy)
        return (dx / L, dy / L) if L > 1e-12 else None

    def line_to(nx, ny):
        nonlocal tan_in
        dvec = unit(nx - x, ny - y)
        mark_corner(dvec)
        n = max(1, int(math.hypot(nx - x, ny - y) / step))
        for k in range(1, n + 1):
            push((x + (nx - x) * k / n, y + (ny - y) * k / n))
        if dvec is not None:
            tan_in = dvec

    def cubic(c1, c2, p):
        nonlocal tan_in
        d0 = unit(c1[0] - x, c1[1] - y) or unit(c2[0] - x, c2[1] - y) or unit(p[0] - x, p[1] - y)
        mark_corner(d0)
        L = math.dist((x, y), c1) + math.dist(c1, c2) + math.dist(c2, p)
        n = max(2, int(L / step))
        if len(pts) + n > MAX_POINTS:
            raise PathError("path too long", cmd_off)
        for k in range(1, n + 1):
            t = k / n
            a, b, c, e = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
            push((a * x + b * c1[0] + c * c2[0] + e * p[0], a * y + b * c1[1] + c * c2[1] + e * p[1]))
        d1 = unit(p[0] - c2[0], p[1] - c2[1]) or unit(p[0] - c1[0], p[1] - c1[1]) or unit(p[0] - x, p[1] - y)
        if d1 is not None:
            tan_in = d1

    def arc(rx, ry, phi_deg, large, sweep, px, py):
        nonlocal tan_in
        rx, ry = abs(rx), abs(ry)
        if (abs(px - x) < 1e-12 and abs(py - y) < 1e-12):
            return
        if rx < 1e-12 or ry < 1e-12:
            line_to(px, py)
            return
        phi = math.radians(phi_deg % 360.0)
        cp, sp = math.cos(phi), math.sin(phi)
        dx2, dy2 = (x - px) / 2, (y - py) / 2
        x1p = cp * dx2 + sp * dy2
        y1p = -sp * dx2 + cp * dy2
        lam = (x1p / rx) ** 2 + (y1p / ry) ** 2
        if lam > 1:
            s = math.sqrt(lam)
            rx, ry = rx * s, ry * s
        num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
        den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
        co = math.sqrt(max(0.0, num / den)) if den > 0 else 0.0
        if large == sweep:
            co = -co
        cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
        cx = cp * cxp - sp * cyp + (x + px) / 2
        cy = sp * cxp + cp * cyp + (y + py) / 2

        def ang(ux, uy, vx, vy):
            a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
            return a
        th1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
        dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
        if not sweep and dth > 0:
            dth -= 2 * math.pi
        elif sweep and dth < 0:
            dth += 2 * math.pi
        L = abs(dth) * max(rx, ry)
        n = max(2, int(L / step), int(abs(dth) / math.radians(5)))
        if len(pts) + n > MAX_POINTS:
            raise PathError("path too long", cmd_off)

        def at(th):
            ct, st_ = math.cos(th), math.sin(th)
            return (cx + rx * ct * cp - ry * st_ * sp, cy + rx * ct * sp + ry * st_ * cp)

        def tangent(th):
            ct, st_ = math.cos(th), math.sin(th)
            sg = 1 if dth > 0 else -1
            return unit(sg * (-rx * st_ * cp - ry * ct * sp), sg * (-rx * st_ * sp + ry * ct * cp))
        mark_corner(tangent(th1))
        for k in range(1, n + 1):
            push(at(th1 + dth * k / n))
        pts[-1] = (px, py)            # land exactly on the endpoint
        t1 = tangent(th1 + dth)
        if t1 is not None:
            tan_in = t1

    while i < len(toks):
        kind, val, off = toks[i]
        if kind == "C":
            cmd, cmd_off = val, off
            i += 1
            if cmd in "Zz":
                if (x, y) != (sx, sy):
                    line_to(sx, sy)
                x, y = sx, sy
                lc, lcmd = None, "Z"
                continue
        elif cmd is None:
            raise PathError("path data must start with M (moveto), e.g. \"M 10 10 L 40 10\"", off)
        elif cmd in "Zz":
            raise PathError("numbers after Z: start a new command (Z takes no numbers)", off)
        rel = cmd.islower()
        C = cmd.upper()
        if i >= len(toks) or toks[i][0] != "N":
            if _NARGS[C]:
                raise PathError(f"path command {cmd} needs {_NARGS[C]} numbers", toks[i][2] if i < len(toks) else len(d))
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if C == "M":
            if pts:
                raise PathError("a path is one continuous pen-down stroke: only one M (moveto) is allowed",
                                cmd_off if toks[i - 1][0] == "C" else off)
            nx, ny = nums(2)
            x, y = nx + ox, ny + oy
            sx, sy = x, y
            pts.append((x, y))
            cmd = "l" if rel else "L"
            lc = None
        elif C == "L":
            nx, ny = nums(2)
            line_to(nx + ox, ny + oy)
            x, y = nx + ox, ny + oy
            lc = None
        elif C == "H":
            (nx,) = nums(1)
            nx = nx + ox
            line_to(nx, y)
            x = nx
            lc = None
        elif C == "V":
            (ny,) = nums(1)
            ny = ny + oy
            line_to(x, ny)
            y = ny
            lc = None
        elif C in "CS":
            if C == "C":
                a = nums(6)
                c1 = (a[0] + ox, a[1] + oy)
                c2, p = (a[2] + ox, a[3] + oy), (a[4] + ox, a[5] + oy)
            else:
                a = nums(4)
                c1 = (2 * x - lc[0], 2 * y - lc[1]) if lc and lcmd in "CS" else (x, y)
                c2, p = (a[0] + ox, a[1] + oy), (a[2] + ox, a[3] + oy)
            cubic(c1, c2, p)
            x, y = p
            lc = c2
        elif C in "QT":
            if C == "Q":
                a = nums(4)
                q, p = (a[0] + ox, a[1] + oy), (a[2] + ox, a[3] + oy)
            else:
                a = nums(2)
                q = (2 * x - lc[0], 2 * y - lc[1]) if lc and lcmd in "QT" else (x, y)
                p = (a[0] + ox, a[1] + oy)
            c1 = (x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y))
            c2 = (p[0] + 2 / 3 * (q[0] - p[0]), p[1] + 2 / 3 * (q[1] - p[1]))
            cubic(c1, c2, p)
            x, y = p
            lc = q
        elif C == "A":
            a = nums(7, flags=(3, 4))
            arc(a[0], a[1], a[2], int(a[3]) != 0, int(a[4]) != 0, a[5] + ox, a[6] + oy)
            x, y = a[5] + ox, a[6] + oy
            lc = None
        lcmd = C
    if not pts:
        raise PathError("path data has no moveto", 0)
    return pts, corners


def sample(d: str, step: float = 0.25):
    """Dense polyline (about `step` mm apart) along the path."""
    return sample_ex(d, step)[0]
