"""Perspective helpers: vanishing points (1/2/3-point) and a pinhole Camera.  OWNER: Team F.

Two ways to work:

1. **Vanishing points** (how inkers rule backgrounds):
       P = Perspective.two_point(horizon=40, left=-80, right=260)
       P.ray(cv, (60, 70), vp=0, length=40)          # ruled line toward VP 0
       P.grid(cv, region, vp=1, count=24)            # fan of lines from VP 1
2. **Camera** (model in metres, draw in mm; 1/2/3-point emerge from the view):
       cam = Camera(eye=(0, 1.6, -8), look=(0, 1.2, 0), focal=28, frame=(0, 0, 150, 80))
       cam.box(cv, (-2, 0, 0), (1.8, 1.4, 4.2), yaw=20)      # car-sized box, hidden faces culled
       cam.ground_grid(cv, (-10, 10), (0, 60), step=2)       # road / floor grid
       cam.line3d(cv, (0, 0, 0), (0, 0, 60))                 # depth-weighted ruled line
"""
from __future__ import annotations

import math

import numpy as np

from . import geom


class Perspective:
    def __init__(self, vps, horizon=None):
        self.vps = [np.asarray(v, float) for v in vps]
        self.horizon = horizon

    @classmethod
    def one_point(cls, vp):
        return cls([vp], horizon=vp[1])

    @classmethod
    def two_point(cls, horizon, left, right):
        return cls([(left, horizon), (right, horizon)], horizon)

    @classmethod
    def three_point(cls, horizon, left, right, vertical):
        """vertical = (x, y) of the third VP (above for worm's eye, below for bird's eye)."""
        return cls([(left, horizon), (right, horizon), vertical], horizon)

    def toward(self, p, vp, t=None, length=None, to_x=None, to_y=None):
        """Point on the line from p toward VP `vp`: fraction t, distance, or reaching x / y."""
        p, v = np.asarray(p, float), self.vps[vp]
        d = v - p
        if t is not None:
            return p + d * t
        if length is not None:
            return p + d / max(np.hypot(*d), 1e-9) * length
        if to_x is not None:
            return p + d * ((to_x - p[0]) / d[0] if abs(d[0]) > 1e-9 else 0)
        if to_y is not None:
            return p + d * ((to_y - p[1]) / d[1] if abs(d[1]) > 1e-9 else 0)
        return v.copy()

    def vertical(self, p, length):
        """A 'vertical' edge from p: toward VP 2 in 3-point, otherwise plumb up (negative length = down)."""
        p = np.asarray(p, float)
        if len(self.vps) >= 3:
            v = self.vps[2]
            d = (v - p) / max(np.hypot(*(v - p)), 1e-9)
            if d[1] < 0 and length < 0 or d[1] > 0 and length > 0:
                d = -d
            return p + d * abs(length)
        return p + np.array([0.0, -length])

    def ray(self, cv, p, vp, length=None, t=None, tool="fine", F=0.4, **kw):
        q = self.toward(p, vp, t=t, length=length)
        cv.ruler(p, q, tool=tool, F=F, **kw)
        return q

    def grid(self, cv, region, vp, count=24, spread=None, tool="fine", F=0.3, **kw):
        """Fan of ruled lines from VP `vp` across region (clipped)."""
        v = self.vps[vp]
        x0, y0, x1, y1 = region.bbox()
        corners = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) - v
        ang = np.arctan2(corners[:, 1], corners[:, 0])
        a0, a1 = (ang.min(), ang.max()) if spread is None else spread
        if a1 - a0 > math.pi:
            ang = np.where(ang < 0, ang + 2 * math.pi, ang)
            a0, a1 = ang.min(), ang.max()
        R = max(np.hypot(*c) for c in corners) + 5
        for a in np.linspace(a0, a1, count):
            d = np.array([math.cos(a), math.sin(a)])
            for piece in geom.clip_polyline([v, v + d * R], region, 0.25):
                if geom.length(piece) > 0.8:
                    cv.ruler(piece[0], piece[-1], tool=tool, F=F, **kw)
        return cv


class Camera:
    """Pinhole camera. World: metres, x right, y up, z forward. Image: canvas mm.

    eye, look      camera position and target (metres)
    focal          focal length in mm for a 36 mm-wide film frame (28 wide, 50 normal)
    frame          (x, y, w, h) of the picture on the canvas (mm)
    roll           camera roll (deg), for dutch angles
    """

    def __init__(self, eye=(0, 1.6, -10), look=(0, 1.6, 0), focal=35.0, frame=(0, 0, 150, 100),
                 roll=0.0):
        self.eye = np.asarray(eye, float)
        self.frame = frame
        f = np.asarray(look, float) - self.eye
        f /= np.linalg.norm(f)
        up = np.array([0.0, 1.0, 0.0])
        r = np.cross(up, f)
        if np.linalg.norm(r) < 1e-6:
            r = np.array([1.0, 0, 0])
        r /= np.linalg.norm(r)
        u = np.cross(f, r)
        if roll:
            c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))
            r, u = c * r + s * u, -s * r + c * u
        self.R = np.vstack([r, u, f])
        x, y, w, h = frame
        self.scale = w / 36.0 * focal         # mm on canvas per unit of x/z
        self.c = np.array([x + w / 2, y + h / 2])

    def cam(self, P):
        return (np.atleast_2d(np.asarray(P, float)) - self.eye) @ self.R.T

    def project(self, P):
        """World points (N,3) -> canvas mm (N,2); points behind the camera give NaN."""
        C = self.cam(P)
        z = np.where(C[:, 2] > 1e-6, C[:, 2], np.nan)
        return np.column_stack([self.c[0] + self.scale * C[:, 0] / z,
                                self.c[1] - self.scale * C[:, 1] / z])

    def depth(self, P):
        return self.cam(P)[:, 2]

    def vp(self, direction):
        """Vanishing point (canvas mm) of a world direction, or None if parallel to the image."""
        d = self.R @ np.asarray(direction, float)
        if abs(d[2]) < 1e-9:
            return None
        return np.array([self.c[0] + self.scale * d[0] / d[2], self.c[1] - self.scale * d[1] / d[2]])

    @property
    def horizon_y(self):
        v = self.vp((0, 0, 1)) if abs((self.R @ [0, 0, 1])[2]) > 1e-9 else None
        return None if v is None else float(v[1])

    def line3d(self, cv, A, B, tool="fine", F=0.4, ruler=True, depth_weight=True, near=None, **kw):
        """Straight world segment, near-clipped, drawn with a ruler. Farther = lighter."""
        A, B = np.asarray(A, float), np.asarray(B, float)
        za, zb = self.depth(A)[0], self.depth(B)[0]
        zn = 0.05
        if za < zn and zb < zn:
            return cv
        if za < zn:
            A = A + (B - A) * (zn - za) / (zb - za)
        elif zb < zn:
            B = B + (A - B) * (zn - zb) / (za - zb)
        pa, pb = self.project([A, B])
        if depth_weight:
            zr = near or 6.0
            zm = 0.5 * (max(za, zn) + max(zb, zn))
            F = F * float(np.clip((zr / zm) ** 0.35, 0.55, 1.3))
        if geom.length([pa, pb]) < 0.15:
            return cv
        if ruler:
            cv.ruler(pa, pb, tool=tool, F=F, **kw)
        else:
            cv.line(pa, pb, tool=tool, F=F, **kw)
        return cv

    def polyline3d(self, cv, P, closed=False, tool="fine", F=0.4, **kw):
        P = np.asarray(P, float)
        Q = self.project(P)
        if closed:
            Q = np.vstack([Q, Q[:1]])
        Q = Q[~np.isnan(Q).any(1)]
        if len(Q) >= 2:
            cv.stroke(geom.resample(Q, 0.25), tool=tool, F=F, **kw)
        return cv

    def circle3d(self, cv, center, radius, normal=(0, 1, 0), tool="fine", F=0.4, guide=True, **kw):
        """A world circle (wheel, manhole, tabletop) -> its perspective ellipse."""
        n = np.asarray(normal, float)
        n /= np.linalg.norm(n)
        a = np.cross(n, [1, 0, 0] if abs(n[0]) < 0.9 else [0, 0, 1])
        a /= np.linalg.norm(a)
        b = np.cross(n, a)
        t = np.linspace(0, 2 * math.pi, 181)
        P = np.asarray(center, float) + radius * (np.outer(np.cos(t), a) + np.outer(np.sin(t), b))
        Q = self.project(P)
        Q = Q[~np.isnan(Q).any(1)]
        if len(Q) > 3:
            cv.stroke(geom.resample(Q, 0.25), tool=tool, F=F, mode="guide" if guide else "free", **kw)
        return cv

    def box(self, cv, origin, size, yaw=0.0, tool="fine", F=0.45, hidden=False, **kw):
        """Axis box (sx, sy, sz) with its min corner at origin, turned by yaw (deg) about y.
        Back faces are culled unless hidden=True."""
        o = np.asarray(origin, float)
        sx, sy, sz = size
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        Ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        V = np.array([[x, y, z] for x in (0, sx) for y in (0, sy) for z in (0, sz)], float)
        V = V @ Ry.T + o
        faces = {(-1, 0, 0): [0, 1, 3, 2], (1, 0, 0): [4, 6, 7, 5], (0, -1, 0): [0, 4, 5, 1],
                 (0, 1, 0): [2, 3, 7, 6], (0, 0, -1): [0, 2, 6, 4], (0, 0, 1): [1, 5, 7, 3]}
        edges = set()
        for nrm, f in faces.items():
            nw = Ry @ np.array(nrm, float)
            cen = V[f].mean(0)
            if hidden or nw @ (self.eye - cen) > 0:
                for i in range(4):
                    a_, b_ = f[i], f[(i + 1) % 4]
                    edges.add((min(a_, b_), max(a_, b_)))
        for a_, b_ in sorted(edges):
            self.line3d(cv, V[a_], V[b_], tool=tool, F=F, **kw)
        return V

    def ground_grid(self, cv, xr, zr, step=1.0, y=0.0, tool="fine", F=0.3, **kw):
        for x in np.arange(xr[0], xr[1] + 1e-9, step):
            self.line3d(cv, (x, y, zr[0]), (x, y, zr[1]), tool=tool, F=F, **kw)
        for z in np.arange(zr[0], zr[1] + 1e-9, step):
            self.line3d(cv, (xr[0], y, z), (xr[1], y, z), tool=tool, F=F, **kw)
        return cv
