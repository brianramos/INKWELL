"""inkwell.draw.figures: a poseable 3D figure kit (bodies, hands, heads).  NEW MODULE.

Agents draw poor freehand anatomy but handle numbers well. Pose a 3D figure with joint
angles, point a camera at it, and the kit projects it into correct 2D shapes in panel mm.

    from inkwell.draw import figures as fg
    body = fg.Body("female", build=0.4, clothes=("tshirt", "trousers")).pose("walk")
    cam = fg.Camera.orbit(body, azimuth=35, elevation=8, frame=(0, 0, p.w, p.h), fill=0.85)
    v = body.view(cam, light=(1, 1.4, 0.8))           # ray-casts once; everything else is cheap
    p.spot(v.shadow(), tool="brush", outline_tool="pen", F=0.4, outline_F=0.3)
    fg.ink(p, v.contours())                            # swelling G-pen contour + overlaps
    p.reserve(v.silhouette())                          # keep later hatching off the figure

World units are metres; x is the figure's LEFT, y is up, z is the way the figure faces.
Volumes are tapered capsules ("round cones", optionally elliptic in section) and
ellipsoids; a view ray-casts them exactly (depth, normal, part per cell), so occlusion,
silhouettes, overlap lines and terminators come out right in any perspective.

Pieces: Camera (perspective or orthographic, subclass of perspective.Camera), Body
(skeleton, poses, volumes, clothing), Hand (palm, thumb, 4 x 3 phalanges, grips), Head
(cranium, jaw, nose, brow, cheekbones, ears, hair; eyes, brows, mouth as feature lines),
View (silhouette / shadow / part regions, contour lines with per-vertex weights), ink()
(lines -> pressure-swelling strokes), Preview (fast PIL raster for iteration).
"""
from __future__ import annotations

import math
import os as _os
from dataclasses import dataclass, field

import numpy as np

from . import geom
from .geom import Mask, Region
from .perspective import Camera as _PCamera

DEG = math.pi / 180.0
_INF = np.inf


# ============================================================================ small math
def _rx(a):
    c, s = math.cos(a * DEG), math.sin(a * DEG)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])


def _ry(a):
    c, s = math.cos(a * DEG), math.sin(a * DEG)
    return np.array([[c, 0, s], [0, 1.0, 0], [-s, 0, c]])


def _rz(a):
    c, s = math.cos(a * DEG), math.sin(a * DEG)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def _rot_axis(axis, a):
    """Rotation matrix about a unit axis by a degrees (Rodrigues)."""
    k = _unit(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    s, c = math.sin(a * DEG), math.cos(a * DEG)
    return np.eye(3) + s * K + (1 - c) * K @ K


def _perp(u):
    a = np.array([1.0, 0, 0]) if abs(u[0]) < 0.9 else np.array([0, 1.0, 0])
    return _unit(a - (a @ u) * u)


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


# ============================================================================ primitives
class Prim:
    """One convex volume. kind 'cone': a round cone (two spheres of radius ra, rb at local
    points pa, pb and the cone tangent to both); kind 'ell': the unit sphere. Local -> world
    is x_w = M @ x_l + c (M may scale anisotropically: elliptic limbs, flat palms).
    clip: half-spaces (n, d) in world, keep n.p + d >= 0 (hems, hairlines, open sleeves)."""

    __slots__ = ("kind", "M", "Minv", "c", "pa", "pb", "ra", "rb", "part", "clip", "size",
                 "split", "tag")

    def __init__(self, kind, M, c, part, pa=None, pb=None, ra=0.0, rb=0.0, clip=(), size=0.05,
                 split=False, tag=""):
        self.kind, self.M, self.c, self.part = kind, np.asarray(M, float), np.asarray(c, float), part
        self.Minv = np.linalg.inv(self.M)
        self.pa = None if pa is None else np.asarray(pa, float)
        self.pb = None if pb is None else np.asarray(pb, float)
        self.ra, self.rb = float(ra), float(rb)
        self.clip = [(np.asarray(n, float), float(d)) for n, d in clip]
        self.size, self.split, self.tag = float(size), split, tag

    # -- placement ------------------------------------------------------------------
    def moved(self, A, b, part=None, prefix=""):
        """The same volume under world' = A @ world + b (A may scale or mirror)."""
        A = np.asarray(A, float)
        b = np.asarray(b, float)
        Ainv_T = np.linalg.inv(A).T
        clip = []
        for n, d in self.clip:
            n2 = Ainv_T @ n
            clip.append((n2, d - n2 @ b))
        s = abs(np.linalg.det(A)) ** (1 / 3)
        return Prim(self.kind, A @ self.M, A @ self.c + b, part or (prefix + self.part), self.pa,
                    self.pb, self.ra, self.rb, clip, self.size * s, self.split, self.tag)

    def inflated(self, e, part, clip=(), split=False):
        """A shell around this volume, e (world m) thicker: clothing, hair caps."""
        if self.kind == "ell":
            # radii grow by e: rebuild M from its singular vectors
            U, S, Vt = np.linalg.svd(self.M)
            M = U @ np.diag(S + e) @ Vt
            return Prim("ell", M, self.c, part, clip=list(self.clip) + list(clip),
                        size=self.size + e, split=split)
        sc = np.linalg.svd(self.M, compute_uv=False)
        el = e / max(sc.max(), 1e-9)
        return Prim("cone", self.M, self.c, part, self.pa, self.pb, self.ra + el, self.rb + el,
                    list(self.clip) + list(clip), self.size + e, split, self.tag)

    # -- geometry -------------------------------------------------------------------
    def corners(self):
        if self.kind == "ell":
            L = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
        else:
            r = max(self.ra, self.rb)
            lo = np.minimum(self.pa, self.pb) - r
            hi = np.maximum(self.pa, self.pb) + r
            L = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                          for z in (lo[2], hi[2])], float)
        return L @ self.M.T + self.c

    def samples(self, n=14):
        """Points on the surface (for framing and grounding)."""
        g = np.linspace(0, math.pi, 7)[1:-1]
        dirs = [(0, 0, 1.0), (0, 0, -1.0)]
        for th in g:
            for ph in np.linspace(0, 2 * math.pi, n, endpoint=False):
                dirs.append((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)))
        D = np.array(dirs)
        if self.kind == "ell":
            L = D
        else:
            L = np.vstack([self.pa + D * self.ra, self.pb + D * self.rb])
        P = L @ self.M.T + self.c
        if self.clip:
            keep = np.ones(len(P), bool)
            for nn, d in self.clip:
                keep &= P @ nn + d >= -1e-9
            P = P[keep] if keep.any() else P[:1]
        return P

    # -- ray casting ----------------------------------------------------------------
    def _local_hit(self, ro, rd):
        """ro, rd local (rd not normalised); returns t along the given ray and local normal."""
        if self.kind == "ell":
            a = _dot(rd, rd)
            b = _dot(ro, rd)
            c = _dot(ro, ro) - 1.0
            h = b * b - a * c
            t = np.full(len(ro), _INF)
            ok = h >= 0
            with np.errstate(invalid="ignore"):
                tt = (-b - np.sqrt(np.where(ok, h, 0))) / a
            ok &= tt > 1e-9
            t[ok] = tt[ok]
            n = ro + rd * np.where(np.isfinite(t), t, 0)[:, None]
            return t, n
        s = np.sqrt(_dot(rd, rd))
        rdn = rd / s[:, None]
        t, n = _round_cone(ro, rdn, self.pa, self.pb, self.ra, self.rb)
        return t / s, n

    def hit(self, ro, rd):
        """World rays -> (t, world unit normal); t = inf where missed."""
        rol = (ro - self.c) @ self.Minv.T
        rdl = rd @ self.Minv.T
        t, nl = self._local_hit(rol, rdl)
        flip = np.zeros(len(t), bool)
        if self.clip:
            P = ro + rd * np.where(np.isfinite(t), t, 0)[:, None]
            bad = np.isfinite(t) & ~self._keep(P)
            if bad.any():
                # look for the exit point (inside of an open sleeve / hem): reverse ray
                ext = float(np.abs(self.M).sum()) * 2 + 1.0
                ib = np.flatnonzero(bad)
                dist = np.linalg.norm(ro[ib] - self.c, axis=1)
                T = (dist + ext) / np.linalg.norm(rd[ib], axis=1)
                ro2 = rol[ib] + rdl[ib] * T[:, None]
                t2, n2 = self._local_hit(ro2, -rdl[ib])
                te = T - t2
                P2 = ro[ib] + rd[ib] * np.where(np.isfinite(te), te, 0)[:, None]
                good = np.isfinite(t2) & (te > 1e-9) & self._keep(P2)
                t[ib] = np.where(good, te, _INF)
                nl[ib] = np.where(good[:, None], n2, nl[ib])
                flip[ib] = good
        nw = nl @ self.Minv
        nw /= np.maximum(np.linalg.norm(nw, axis=1), 1e-12)[:, None]
        nw[flip] *= -1
        return t, nw

    def _keep(self, P):
        k = np.ones(len(P), bool)
        for n, d in self.clip:
            k &= P @ n + d >= 0
        return k


def _round_cone(ro, rd, pa, pb, ra, rb):
    """Ray / round-cone intersection (after I. Quilez), vectorised. rd unit."""
    N = len(ro)
    t = np.full(N, _INF)
    nrm = np.zeros((N, 3))
    ba = pb - pa
    m0 = float(ba @ ba)
    rr = ra - rb
    if m0 - rr * rr <= 1e-14:                       # one sphere swallows the other
        c, r = (pa, ra) if ra >= rb else (pb, rb)
        oc = ro - c
        b = _dot(oc, rd)
        h = b * b - (_dot(oc, oc) - r * r)
        ok = h >= 0
        tt = -b - np.sqrt(np.where(ok, h, 0))
        ok &= tt > 1e-9
        t[ok] = tt[ok]
        nrm[ok] = oc[ok] + rd[ok] * tt[ok, None]
        return t, nrm
    oa = ro - pa
    ob = ro - pb
    m1 = oa @ ba
    m2 = rd @ ba
    m3 = _dot(rd, oa)
    m5 = _dot(oa, oa)
    m6 = _dot(ob, rd)
    m7 = _dot(ob, ob)
    d2 = m0 - rr * rr
    k2 = d2 - m2 * m2
    k1 = d2 * m3 - m1 * m2 + m2 * rr * ra
    k0 = d2 * m5 - m1 * m1 + m1 * rr * ra * 2.0 - m0 * ra * ra
    h = k1 * k1 - k0 * k2
    ok = h >= 0
    with np.errstate(invalid="ignore", divide="ignore"):
        tb = (-np.sqrt(np.where(ok, h, 0)) - k1) / k2
    y = m1 - ra * rr + tb * m2
    body = ok & (y > 0) & (y < d2) & (tb > 1e-9) & np.isfinite(tb)
    t[body] = tb[body]
    nrm[body] = d2 * (oa[body] + tb[body, None] * rd[body]) - ba[None, :] * y[body, None]
    rest = ok & ~body
    if rest.any():
        h1 = m3 * m3 - m5 + ra * ra
        h2 = m6 * m6 - m7 + rb * rb
        t1 = np.where(h1 > 0, -m3 - np.sqrt(np.maximum(h1, 0)), _INF)
        t2 = np.where(h2 > 0, -m6 - np.sqrt(np.maximum(h2, 0)), _INF)
        t1 = np.where(t1 > 1e-9, t1, _INF)
        t2 = np.where(t2 > 1e-9, t2, _INF)
        u1 = rest & (t1 <= t2) & np.isfinite(t1)
        u2 = rest & (t2 < t1) & np.isfinite(t2)
        t[u1] = t1[u1]
        nrm[u1] = oa[u1] + rd[u1] * t1[u1, None]
        t[u2] = t2[u2]
        nrm[u2] = ob[u2] + rd[u2] * t2[u2, None]
    return t, nrm


def cone(a, b, ra, rb, part, wdir=None, sw=1.0, sd=1.0, su=1.0, clip=(), split=False):
    """Tapered capsule from a (radius ra) to b (radius rb), world metres. Elliptic section:
    sw scales the width (along wdir), sd the depth; su squashes the round end caps."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u = b - a
    L = np.linalg.norm(u)
    u = u / L if L > 1e-12 else np.array([0, 1.0, 0])
    w = _perp(u) if wdir is None else _unit(np.asarray(wdir, float) - (np.asarray(wdir, float) @ u) * u)
    if np.linalg.norm(w) < 1e-9:
        w = _perp(u)
    d = np.cross(u, w)
    F = np.column_stack([w, d, u])
    M = F @ np.diag([sw, sd, su]) @ F.T
    pb = np.linalg.solve(M, b - a)
    return Prim("cone", M, a, part, np.zeros(3), pb, ra, rb, clip,
                size=max(ra, rb) * max(sw, sd), split=split)


def ell(center, radii, R=None, part="", clip=(), split=False):
    """Ellipsoid with semi-axes `radii` along the columns of rotation R."""
    R = np.eye(3) if R is None else np.asarray(R, float)
    r = np.asarray(radii, float)
    return Prim("ell", R @ np.diag(r), center, part, clip=clip, size=float(np.median(r)), split=split)


def plane_keep(point, normal):
    """Half-space (n, d) keeping the side `normal` points to, through `point`."""
    n = _unit(normal)
    return (n, -float(n @ np.asarray(point, float)))


# ============================================================================ camera
class Camera(_PCamera):
    """Pinhole (focal in mm for a 36 mm-wide frame, 35 mm equivalent) or orthographic
    camera (ortho = width of the view in metres). World metres, image = canvas mm.
    It is a perspective.Camera, so cam.box / ground_grid / line3d still work."""

    def __init__(self, eye=(0, 1.6, -10), look=(0, 1.6, 0), focal=35.0, frame=(0, 0, 150, 100),
                 roll=0.0, ortho=None, handed=None):
        super().__init__(eye, look, focal, frame, roll)
        # The kit's world is right-handed: a figure facing +z has its LEFT at +x, y up. The base
        # perspective.Camera builds a left-handed frame (right = up x forward), which mirrored every
        # kit view (a left hand drew as a right hand, a left-cheek mole landed on the right cheek).
        # Fixed 27 Dec 2026: right = forward x up. Issue 1 was drawn with the mirrored camera and pins
        # it with handed="legacy" or INKWELL_FG_HANDEDNESS=legacy, so its pages rebuild unchanged.
        self.handed = handed or _os.environ.get("INKWELL_FG_HANDEDNESS", "right")
        if self.handed != "legacy":
            r, u, f = self.R
            self.R = np.vstack([-r, u, f])
        self.focal, self.ortho, self.look = focal, ortho, np.asarray(look, float)
        if ortho:
            self.scale = frame[2] / float(ortho)

    def project(self, P):
        if not self.ortho:
            return super().project(P)
        C = self.cam(P)
        return np.column_stack([self.c[0] + self.scale * C[:, 0], self.c[1] - self.scale * C[:, 1]])

    def rays(self, X, Y):
        """Canvas mm -> world rays (ro, rd); t along rd is the camera depth."""
        dx = (np.asarray(X, float) - self.c[0]) / self.scale
        dy = -(np.asarray(Y, float) - self.c[1]) / self.scale
        r, u, f = self.R
        if self.ortho:
            ro = self.eye + dx[:, None] * r + dy[:, None] * u
            rd = np.broadcast_to(f, ro.shape).copy()
            return ro, rd
        rd = dx[:, None] * r + dy[:, None] * u + f
        ro = np.broadcast_to(self.eye, rd.shape).copy()
        return ro, rd

    def key_light(self, right=-0.55, up=0.75, toward=0.4):
        """A world light direction given relative to this camera: by default from the
        upper left and a little from the camera's side (a portrait key light)."""
        r, u, f = self.R
        return _unit(right * r + up * u - toward * f)

    def mm_per_m(self, depth=1.0):
        """Canvas mm per world metre at a camera depth (for line weights and thresholds)."""
        return self.scale if self.ortho else self.scale / max(depth, 1e-6)

    def fit(self, points, box=None, fill=0.9, align=(0.5, 0.5)):
        """Zoom (focal or ortho width) and shift the picture so world `points` (or a model)
        fill `fill` of box (x, y, w, h, default the frame). Perspective is unchanged."""
        P = points.samples() if hasattr(points, "samples") else np.asarray(points, float)
        box = box or self.frame
        q = self.project(P)
        q = q[~np.isnan(q).any(1)]
        x0, y0 = q.min(0)
        x1, y1 = q.max(0)
        k = fill * min(box[2] / max(x1 - x0, 1e-9), box[3] / max(y1 - y0, 1e-9))
        cx = (x0 + x1) / 2 - self.c[0]
        cy = (y0 + y1) / 2 - self.c[1]
        self.scale *= k
        if not self.ortho:
            self.focal *= k
        else:
            self.ortho /= k
        bx = box[0] + align[0] * (box[2] - (x1 - x0) * k) + 0.5 * (x1 - x0) * k
        by = box[1] + align[1] * (box[3] - (y1 - y0) * k) + 0.5 * (y1 - y0) * k
        self.c = np.array([bx - cx * k, by - cy * k])
        return self

    @classmethod
    def orbit(cls, target, azimuth=30.0, elevation=10.0, distance=4.0, focal=50.0,
              frame=(0, 0, 150, 100), ortho=False, roll=0.0, fill=None, look_height=None, handed=None):
        """Camera on a sphere around target (a point or a model). azimuth 0 = in front of
        the figure (+z side), +90 = at its left (+x), 180 = behind; elevation in degrees.
        fill: also fit the model into the frame. ortho=True: orthographic."""
        model = target if hasattr(target, "samples") else None
        if model is not None:
            P = model.samples()
            c = (P.min(0) + P.max(0)) / 2
        else:
            c = np.asarray(target, float)
        if look_height is not None:
            c = np.array([c[0], look_height, c[2]])
        a, e = azimuth * DEG, elevation * DEG
        eye = c + distance * np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
        cam = cls(eye, c, focal, frame, roll, ortho=(2.0 if ortho else None), handed=handed)
        if fill and model is not None:
            cam.fit(model, fill=fill)
        return cam


# ============================================================================ raster
class _Raster:
    def __init__(self, x0, y0, res, W, H):
        self.x0, self.y0, self.res, self.W, self.H = x0, y0, res, W, H
        self.depth = np.full((H, W), _INF)
        self.pid = np.full((H, W), -1, np.int32)
        self.nrm = np.zeros((H, W, 3), np.float32)

    def xy(self, i, j):
        return self.x0 + (j + 0.5) * self.res, self.y0 + (i + 0.5) * self.res


def _rasterise(prims, cam, x0, y0, res, W, H, normals=True):
    R = _Raster(x0, y0, res, W, H)
    for k, P in enumerate(prims):
        C = P.corners()
        dep = cam.depth(C)
        if np.all(dep <= 0.02):
            continue
        if np.any(dep <= 0.02):
            j0, j1, i0, i1 = 0, W, 0, H
        else:
            q = cam.project(C)
            j0 = max(0, int(math.floor((q[:, 0].min() - x0) / res)) - 1)
            j1 = min(W, int(math.ceil((q[:, 0].max() - x0) / res)) + 1)
            i0 = max(0, int(math.floor((q[:, 1].min() - y0) / res)) - 1)
            i1 = min(H, int(math.ceil((q[:, 1].max() - y0) / res)) + 1)
        if j1 <= j0 or i1 <= i0:
            continue
        xs = x0 + (np.arange(j0, j1) + 0.5) * res
        ys = y0 + (np.arange(i0, i1) + 0.5) * res
        X, Y = np.meshgrid(xs, ys)
        ro, rd = cam.rays(X.ravel(), Y.ravel())
        t, n = P.hit(ro, rd)
        t = t.reshape(i1 - i0, j1 - j0)
        sub = R.depth[i0:i1, j0:j1]
        upd = t < sub
        if not upd.any():
            continue
        sub[upd] = t[upd]
        R.pid[i0:i1, j0:j1][upd] = k
        if normals:
            R.nrm[i0:i1, j0:j1][upd] = n.reshape(i1 - i0, j1 - j0, 3)[upd]
    return R


def _gauss(a, sigma):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(a.astype(np.float32), sigma) if sigma > 0 else a.astype(np.float32)


def _contours(field, x0, y0, res, level=0.5, min_pts=4):
    import contourpy
    gen = contourpy.contour_generator(z=field, line_type=contourpy.LineType.Separate)
    out = []
    for ln in gen.lines(level):
        if len(ln) < min_pts:
            continue
        out.append(np.column_stack([x0 + (ln[:, 0] + 0.5) * res, y0 + (ln[:, 1] + 0.5) * res]))
    return out


def _sample(a, x0, y0, res, P, default=0):
    j = np.floor((P[:, 0] - x0) / res).astype(int)
    i = np.floor((P[:, 1] - y0) / res).astype(int)
    H, W = a.shape[:2]
    ok = (i >= 0) & (i < H) & (j >= 0) & (j < W)
    out = np.full((len(P),) + a.shape[2:], default, dtype=a.dtype)
    out[ok] = a[i[ok], j[ok]]
    return out, ok


def _runs(keep):
    d = np.diff(np.concatenate([[0], keep.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


@dataclass
class Line:
    """A contour or feature polyline in canvas mm. w: per-vertex weight 0 (light, thin)
    .. 1 (shadow side, swollen). kind: 'outer' | 'inner' | 'fold' | 'feature' | 'lid' |
    'lash' | 'brow' | 'iris' | 'mouth' | 'nose' | 'hair' | 'mark'. part: owning part."""
    pts: np.ndarray
    w: np.ndarray
    kind: str = "outer"
    part: str = ""
    closed: bool = False

    def __len__(self):
        return len(self.pts)

    @property
    def length(self):
        return geom.length(self.pts)


@dataclass
class Feature:
    """A 3D polyline drawn on a surface (eyes, brows, mouth, folds). pts (N, 3) world.
    parts: the parts it may show on; weight: constant 0..1 or None (from the light)."""
    pts: np.ndarray
    kind: str
    parts: tuple
    weight: float | None = None
    tol: float = 0.01
    closed: bool = False


# ============================================================================ view
class View:
    """A model seen by a camera, ray-cast once onto a grid of `res` mm cells.

    silhouette()   Region of the whole figure (union of the projected volumes)
    shadow(light)  Region on the shadow side of the terminators (+ cast shadows)
    part(names)    Region where the named parts are visible ('hair', 'shirt', 'l_hand' ...)
    contours()     Lines: outer contour, interior overlaps, feature lines, with weights
    """

    def __init__(self, model, cam, light=(0.55, 0.9, 0.65), res=None, margin=1.5, prims=None,
                 features=None, adjacency=None):
        self.model, self.cam = model, cam
        self.light = _unit(light)
        self.prims = list(prims if prims is not None else model.prims())
        self.features = list(features if features is not None else
                             (model.features() if hasattr(model, "features") else []))
        adj = adjacency if adjacency is not None else (model.adjacency() if hasattr(model, "adjacency") else set())
        S = np.vstack([p.samples(10) for p in self.prims])
        q = cam.project(S)
        q = q[~np.isnan(q).any(1)]
        bx0, by0 = q.min(0) - margin
        bx1, by1 = q.max(0) + margin
        if res is None:
            res = max(0.012, max(bx1 - bx0, by1 - by0) / 1500.0)
        self.res = float(res)
        W = int(math.ceil((bx1 - bx0) / res))
        H = int(math.ceil((by1 - by0) / res))
        self.x0, self.y0 = float(bx0), float(by0)
        self.R = _rasterise(self.prims, cam, self.x0, self.y0, self.res, W, H)
        self.occ = self.R.pid >= 0
        # part table
        names = sorted({p.part for p in self.prims})
        self.part_names = names
        idx = {n: i for i, n in enumerate(names)}
        self.prim_part = np.array([idx[p.part] for p in self.prims] + [-1], np.int32)
        self.pbuf = self.prim_part[self.R.pid]           # -1 -> background (index -1 = last)
        A = np.zeros((len(names), len(names)), bool)
        np.fill_diagonal(A, True)
        for a, b in adj:
            if a in idx and b in idx:
                A[idx[a], idx[b]] = A[idx[b], idx[a]] = True
        self.adj = A
        # world positions of visible cells
        ii, jj = np.nonzero(self.occ)
        X, Y = self.R.xy(ii, jj)
        ro, rd = cam.rays(X, Y)
        self._ij = (ii, jj)
        self._pos = ro + rd * self.R.depth[ii, jj][:, None]
        self._shadow_cache = {}

    # -- regions -----------------------------------------------------------------
    def _mask(self, m):
        return Mask(m, self.x0, self.y0, self.res)

    def bbox(self):
        ii, jj = np.nonzero(self.occ)
        if not len(ii):
            return (self.x0, self.y0, self.x0, self.y0)
        return (self.x0 + jj.min() * self.res, self.y0 + ii.min() * self.res,
                self.x0 + (jj.max() + 1) * self.res, self.y0 + (ii.max() + 1) * self.res)

    def silhouette(self, parts=None, grow=0.0):
        """Region covered by the figure (or by `parts`: names or name prefixes)."""
        m = self.occ if parts is None else self._parts_mask(parts)
        if grow:
            m = _grow(m, grow / self.res)
        return self._mask(m)

    def part(self, parts):
        return self.silhouette(parts)

    def _parts_mask(self, parts):
        if isinstance(parts, str):
            parts = (parts,)
        sel = [i for i, n in enumerate(self.part_names) if any(n == p or n.startswith(p) for p in parts)]
        if not sel:
            return np.zeros_like(self.occ)
        return np.isin(self.pbuf, sel) & self.occ

    def shade(self):
        """n . light per cell (nan off the figure), after the model's normal tweaks."""
        nd = (self.R.nrm @ self.light.astype(np.float32)).astype(float)
        if hasattr(self.model, "shade_tweak"):
            nd = self.model.shade_tweak(self, nd)
        nd[~self.occ] = np.nan
        return nd

    def shadow(self, threshold=-0.04, cast=True, parts=None, clean=None, raw=False):
        """Shadow side: cells whose surface turns away from the light (the terminator per
        volume), plus shadows cast by other volumes (cast=True). clean: remove specks and
        pinholes smaller than this (mm). Returns a Region (raw=True: bool array)."""
        if clean is None:
            bx = self.bbox()
            clean = max(0.1, 0.0065 * max(bx[2] - bx[0], bx[3] - bx[1]))
        key = (threshold, cast, clean)
        m = self._shadow_cache.get(key)
        if m is None:
            nd = self.shade()
            m = self.occ & (nd < threshold)
            if cast:
                m |= self.cast_shadow()
            if clean:
                m = _clean(m, clean / self.res)
            m &= self.occ
            self._shadow_cache[key] = m
        if parts is not None:
            m = m & self._parts_mask(parts)
        return m if raw else self._mask(m)

    def lit(self, threshold=0.0, cast=True):
        return self._mask(self.occ & ~self.shadow(threshold, cast, raw=True))

    def cast_shadow(self, res_frac=1 / 700.0, bias=None):
        """Cells hidden from the light by another volume (shadow map)."""
        if not len(self._pos):
            return np.zeros_like(self.occ)
        S = np.vstack([p.samples(8) for p in self.prims])
        ctr = (S.min(0) + S.max(0)) / 2
        ext = float(np.linalg.norm(S.max(0) - S.min(0)))
        lc = Camera(eye=ctr + self.light * (ext * 4 + 1), look=ctr, frame=(0, 0, 100, 100), ortho=ext * 1.2)
        q = lc.project(S)
        x0, y0 = q.min(0) - 1
        x1, y1 = q.max(0) + 1
        res = max(x1 - x0, y1 - y0) * res_frac
        W, H = int(math.ceil((x1 - x0) / res)), int(math.ceil((y1 - y0) / res))
        LR = _rasterise(self.prims, lc, x0, y0, res, W, H, normals=False)
        qp = lc.project(self._pos)
        dp = lc.depth(self._pos)
        dl, ok = _sample(LR.depth, x0, y0, res, qp, default=_INF)
        b = bias if bias is not None else 3.0 * res / lc.scale
        # widen the test a little: take the max depth of the 2x2 neighbourhood (less acne)
        sh = ok & (dp > dl + b)
        out = np.zeros_like(self.occ)
        out[self._ij] = sh
        return out

    # -- lines ---------------------------------------------------------------------
    def _labels(self):
        """Contour labels: part index, or a per-volume label for 'split' volumes."""
        n = len(self.part_names)
        split = np.array([p.split for p in self.prims] + [False])
        lab = np.where(split[self.R.pid], n + self.R.pid, self.pbuf)
        lab[~self.occ] = -1
        return lab

    def _weights(self, pts, inward, kind_gain=1.0):
        P = pts + inward * self.res * 1.6
        nr, ok = _sample(self.R.nrm, self.x0, self.y0, self.res, P, default=0)
        sh = nr.astype(float) @ self.light
        w = np.clip(0.5 - 0.75 * sh, 0.0, 1.0) * kind_gain
        if len(w) > 5:
            k = np.ones(5) / 5
            w = np.convolve(np.pad(w, 2, mode="edge"), k, mode="valid")
        return w

    def contours(self, outer=True, inner=True, features=True, min_len=None, jump=0.6,
                 smooth=0.9):
        """Contour polylines (Line objects, canvas mm) with per-vertex weights.

        outer     the silhouette, as closed rings
        inner     overlap lines: where a volume passes in front of another one that it is
                  not jointed to (arm across the torso, legs crossing, finger over finger),
                  or in front of anything with a depth jump > jump x its own thickness
        features  the model's surface lines (eyes, brows, mouth, garment folds ...)
        min_len   drop lines shorter than this (mm); default 3 cells"""
        lines = []
        res = self.res
        min_len = 3 * res if min_len is None else min_len
        if outer:
            f = _gauss(self.occ, smooth)
            gy, gx = np.gradient(f)
            for ring in _contours(f, self.x0, self.y0, res):
                if geom.length(ring) < min_len:
                    continue
                g = np.column_stack([_sample(gx, self.x0, self.y0, res, ring)[0],
                                     _sample(gy, self.x0, self.y0, res, ring)[0]])
                inward = g / np.maximum(np.linalg.norm(g, axis=1), 1e-9)[:, None]
                closed = np.allclose(ring[0], ring[-1])
                lines.append(Line(ring, self._weights(ring, inward), "outer", "", closed))
        if inner:
            lines += self._inner(jump, smooth, min_len)
        if features:
            lines += self._features(min_len)
        return lines

    def _inner(self, jump, smooth, min_len):
        lab = self._labels()
        D = self.R.depth
        pid = self.R.pid
        size = np.array([p.size for p in self.prims] + [1.0])
        own = np.zeros(lab.shape, bool)
        nparts = len(self.part_names)
        lab_part = np.concatenate([np.arange(nparts), self.prim_part[:-1]])  # label -> part
        res_w = self.res / self.cam.mm_per_m(1.0)            # world size of a cell at depth 1
        S_ = slice
        pairs = [((S_(None), S_(None, -1)), (S_(None), S_(1, None))),
                 ((S_(None, -1), S_(None)), (S_(1, None), S_(None))),
                 ((S_(None, -1), S_(None, -1)), (S_(1, None), S_(1, None))),
                 ((S_(None, -1), S_(1, None)), (S_(1, None), S_(None, -1)))]
        for a_sl, b_sl in pairs:
            A, B = lab[a_sl], lab[b_sl]
            both = (A >= 0) & (B >= 0) & (A != B)
            if not both.any():
                continue
            pa, pb = lab_part[np.maximum(A, 0)], lab_part[np.maximum(B, 0)]
            nonadj = ~self.adj[pa, pb]
            dA, dB = D[a_sl], D[b_sl]
            near_a = dA <= dB
            sz = np.where(near_a, size[pid[a_sl]], size[pid[b_sl]])
            dn = np.where(both, np.minimum(dA, dB), 1.0)
            px = res_w * (1.0 if self.cam.ortho else dn)
            thr = np.maximum(jump * sz, 2.5 * px)
            with np.errstate(invalid="ignore"):
                edge = both & (nonadj | (np.abs(dA - dB) > thr))
            oa = own[a_sl]
            oa |= edge & near_a
            ob = own[b_sl]
            ob |= edge & ~near_a
        if not own.any():
            return []
        out = []
        from scipy.ndimage import find_objects
        boxes = find_objects(lab + 1)
        for L in np.unique(lab[own]):
            if L < 0 or L >= len(boxes) or boxes[L] is None:
                continue
            si, sj = boxes[L]
            i0, i1 = max(0, si.start - 3), min(lab.shape[0], si.stop + 3)
            j0, j1 = max(0, sj.start - 3), min(lab.shape[1], sj.stop + 3)
            m = lab[i0:i1, j0:j1] == L
            f = _gauss(m, smooth)
            gy, gx = np.gradient(f)
            ox, oy = self.x0 + j0 * self.res, self.y0 + i0 * self.res
            keepm = _grow(own[i0:i1, j0:j1] & m, 2.0)
            name = self.part_names[lab_part[L]]
            for ring in _contours(f, ox, oy, self.res):
                keep = _sample(keepm, ox, oy, self.res, ring, False)[0]
                if not keep.any():
                    continue
                g = np.column_stack([_sample(gx, ox, oy, self.res, ring)[0], _sample(gy, ox, oy, self.res, ring)[0]])
                inward = g / np.maximum(np.linalg.norm(g, axis=1), 1e-9)[:, None]
                outside = ring - inward * self.res * 2.0
                keep &= _sample(self.occ, self.x0, self.y0, self.res, outside, False)[0]
                for r0, r1 in _runs(keep):
                    seg = ring[r0:r1]
                    if len(seg) < 3 or geom.length(seg) < min_len:
                        continue
                    out.append(Line(seg, self._weights(seg, inward[r0:r1], 0.85), "inner", name))
        return out

    def _features(self, min_len):
        out = []
        idx = {n: i for i, n in enumerate(self.part_names)}
        for ft in self.features:
            P = np.asarray(ft.pts, float)
            if len(P) < 2:
                continue
            q = self.cam.project(P)
            dp = self.cam.depth(P)
            good = ~np.isnan(q).any(1)
            qq = np.where(good[:, None], q, 0)
            db, ok = _sample(self.R.depth, self.x0, self.y0, self.res, qq, default=_INF)
            pb, _ = _sample(self.pbuf, self.x0, self.y0, self.res, qq, default=-1)
            allowed = [idx[p] for p in idx if any(p == a or p.startswith(a) for a in ft.parts)]
            vis = good & ok & (dp <= db + ft.tol) & np.isin(pb, allowed)
            for r0, r1 in _runs(vis):
                seg = q[r0:r1]
                if len(seg) < 2 or geom.length(seg) < min_len:
                    continue
                if ft.weight is None:
                    w = self._weights(seg, np.zeros_like(seg), 1.0)
                else:
                    w = np.full(len(seg), float(ft.weight))
                out.append(Line(seg, w, ft.kind, ",".join(ft.parts), False))
        return out


def _grow(m, r):
    from scipy.ndimage import distance_transform_edt
    if r <= 0:
        return m
    return distance_transform_edt(~m) <= r


def _clean(m, r):
    """Open then close by radius r cells, then drop specks smaller than ~r^2."""
    from scipy.ndimage import distance_transform_edt, label
    if r < 0.6:
        return m
    a = distance_transform_edt(m) > r                     # erode
    a = distance_transform_edt(~a) <= r                    # dilate  (open)
    b = distance_transform_edt(~a) <= r                    # dilate
    b = distance_transform_edt(b) > r                      # erode   (close)
    lab, n = label(b)
    if n:
        cnt = np.bincount(lab.ravel())
        small = cnt < max(4, math.pi * r * r * 2)
        small[0] = False
        b[small[lab]] = False
    return b


# ============================================================================ inking
DEFAULT_F = {"outer": (0.28, 0.85), "inner": (0.2, 0.62), "fold": (0.1, 0.3), "feature": (0.12, 0.4),
             "lid": (0.2, 0.5), "lash": (0.15, 0.3), "brow": (0.3, 0.6), "iris": (0.12, 0.3),
             "mouth": (0.15, 0.4), "nose": (0.12, 0.35), "hair": (0.1, 0.3), "mark": (0.2, 0.4),
             "ear": (0.1, 0.3)}


def ink(cv, lines, tool="pen", F=None, taper=(0.65, 0.85), max_len=26.0, min_len=0.5, kinds=None,
        tools=None, scale=1.0, clip=None, speed=None, note="figure"):
    """Ink Lines as pressure-swelling strokes: force runs from F[kind][0] where the weight
    is 0 (light side) to F[kind][1] where it is 1 (shadow side). Closed rings start at
    their thinnest point and long lines are drawn in overlapping pieces of <= max_len.
    tools: {kind: tool} overrides (e.g. {'fold': 'crow', 'lash': 'crow'}). scale multiplies F."""
    Fd = dict(DEFAULT_F)
    if isinstance(F, dict):
        Fd.update(F)
    elif F is not None:
        Fd = {k: tuple(F) for k in Fd}
    n = 0
    for ln in lines:
        if kinds and ln.kind not in kinds:
            continue
        P, w = np.asarray(ln.pts, float), np.asarray(ln.w, float)
        if len(P) < 2 or geom.length(P) < min_len:
            continue
        if ln.closed and len(P) > 4:
            k = int(np.argmin(w[:-1]))
            P = np.vstack([P[k:-1], P[:k + 1]])
            w = np.concatenate([w[k:-1], w[:k + 1]])
        f0, f1 = Fd.get(ln.kind, Fd["inner"])
        Fs = (f0 + (f1 - f0) * w) * scale
        t = (tools or {}).get(ln.kind, tool)
        s = geom.cumlen(P)
        L = s[-1]
        m = max(1, int(math.ceil(L / max_len)))
        cuts = np.linspace(0, L, m + 1)
        for i in range(m):
            a, b = cuts[i] - (0.8 if i else 0), cuts[i + 1] + (0.8 if i < m - 1 else 0)
            sel = (s >= a) & (s <= b)
            if sel.sum() < 2:
                continue
            q, fq = P[sel], Fs[sel]
            u = geom.cumlen(q)
            u = u / max(u[-1], 1e-9)
            pk = float(fq.max())
            if pk <= 1e-4:
                continue
            step = max(1, len(q) // 24)
            prof = [(float(u[j]), float(fq[j] / pk)) for j in range(0, len(q), step)]
            if prof[-1][0] < 1.0:
                prof.append((1.0, float(fq[-1] / pk)))
            cv.stroke(q, tool=t, F=pk, F_profile=prof, taper=taper, clip=clip, speed=speed, note=note)
            n += 1
    return n


# ============================================================================ preview
class Preview:
    """Fast PIL raster of regions and lines (no ink engine), for iterating on poses.

    pv = Preview(170, 260, dpi=150); pv.region(view.silhouette(), 225); pv.region(view.shadow(), 0)
    pv.lines(view.contours()); pv.text("WALK", (10, 10)); pv.save("/tmp/x.png")"""

    def __init__(self, w_mm, h_mm, dpi=150, offset=(0.0, 0.0)):
        from PIL import Image, ImageDraw
        self.k = dpi / 25.4
        self.w, self.h = w_mm, h_mm
        self.im = Image.new("L", (int(w_mm * self.k), int(h_mm * self.k)), 255)
        self.d = ImageDraw.Draw(self.im)
        self.off = np.asarray(offset, float)

    def at(self, offset):
        self.off = np.asarray(offset, float)
        return self

    def region(self, R, gray=0):
        x0, y0, x1, y1 = R.bbox()
        x0, y0 = x0 + self.off[0], y0 + self.off[1]
        x1, y1 = x1 + self.off[0], y1 + self.off[1]
        j0, j1 = max(0, int(x0 * self.k)), min(self.im.width, int(x1 * self.k) + 1)
        i0, i1 = max(0, int(y0 * self.k)), min(self.im.height, int(y1 * self.k) + 1)
        if j1 <= j0 or i1 <= i0:
            return self
        xs = (np.arange(j0, j1) + 0.5) / self.k - self.off[0]
        ys = (np.arange(i0, i1) + 0.5) / self.k - self.off[1]
        X, Y = np.meshgrid(xs, ys)
        m = R.contains(np.column_stack([X.ravel(), Y.ravel()])).reshape(X.shape)
        a = np.array(self.im)
        a[i0:i1, j0:j1][m] = gray
        from PIL import Image, ImageDraw
        self.im = Image.fromarray(a)
        self.d = ImageDraw.Draw(self.im)
        return self

    def lines(self, lines, wmm=(0.12, 0.5), gray=0, kinds=None):
        for ln in lines:
            if kinds and ln.kind not in kinds:
                continue
            P = (np.asarray(ln.pts) + self.off) * self.k
            w0, w1 = wmm
            if ln.kind not in ("outer", "inner"):
                w0, w1 = w0 * 0.6, w1 * 0.6
            for i in range(len(P) - 1):
                ww = (w0 + (w1 - w0) * 0.5 * (ln.w[i] + ln.w[i + 1])) * self.k
                self.d.line([tuple(P[i]), tuple(P[i + 1])], fill=gray, width=max(1, int(round(ww))))
        return self

    def text(self, s, at, gray=0):
        p = (np.asarray(at, float) + self.off) * self.k
        self.d.text(tuple(p), s, fill=gray)
        return self

    def rect(self, box, gray=0):
        x, y, w, h = box
        p0 = (np.asarray([x, y]) + self.off) * self.k
        p1 = (np.asarray([x + w, y + h]) + self.off) * self.k
        self.d.rectangle([tuple(p0), tuple(p1)], outline=gray)
        return self

    def save(self, path):
        self.im.save(path)
        return path


def view_figure(pv, view, shadow=True, lines=True, fill=235):
    """Preview helper: grey silhouette, black shadow, contour lines."""
    pv.region(view.silhouette(), fill)
    if shadow:
        pv.region(view.shadow(), 70)
    if lines:
        pv.lines(view.contours())
    return pv


# ============================================================================ models
class _Model:
    """Shared by Body, Hand and Head: prims() in world, samples(), view()."""

    def samples(self):
        return np.vstack([p.samples(10) for p in self.prims()])

    def view(self, cam, light=(0.55, 0.9, 0.65), res=None, **kw):
        return View(self, cam, light=light, res=res, **kw)

    def features(self):
        return []

    def adjacency(self):
        return set()


# ============================================================================ hands
FINGERS = ("index", "middle", "ring", "little")
# hand-local units: hand length (wrist crease -> middle fingertip) = 1. Canonical LEFT hand:
# x toward the thumb (radial), y toward the fingertips (distal), z out of the back (dorsal).
_KNUCKLE = {"index": (0.155, 0.530), "middle": (0.050, 0.555), "ring": (-0.050, 0.535),
            "little": (-0.140, 0.490)}
_FLEN = {"index": 0.40, "middle": 0.445, "ring": 0.415, "little": 0.33}
_FRAD = {"index": (0.049, 0.039), "middle": (0.051, 0.041), "ring": (0.047, 0.038),
         "little": (0.041, 0.033)}
_PHAL = (0.47, 0.29, 0.24)
_SPREAD = {"index": 6.0, "middle": 0.0, "ring": -5.0, "little": -12.0}
_FIST = {"index": (85, 100, 55), "middle": (88, 102, 55), "ring": (90, 104, 55), "little": (90, 104, 55)}

GRIPS = {
    # f: per finger (MCP, PIP, DIP) flexion in degrees; spread: x the natural fan;
    # thumb: (radial spread, palmar abduction, MCP flex, IP flex); target: where the thumb curls to
    "relaxed": dict(f={"index": (16, 26, 12), "middle": (22, 34, 15), "ring": (28, 40, 17),
                       "little": (34, 44, 19)}, spread=0.7, thumb=(30, 28, 12, 14)),
    "flat-press": dict(f={k: (-3, 2, 0) for k in FINGERS}, spread=1.9, thumb=(46, 6, 4, -4),
                       target=(-0.1, 0.5, -0.05)),
    "fist": dict(f=dict(_FIST), spread=0.1, thumb=(8, 40, 40, 30), target=(-0.1, 0.52, -0.25)),
    "point": dict(f=dict(_FIST, index=(2, 4, 2)), spread=0.3, thumb=(10, 40, 40, 30),
                  target=(-0.05, 0.52, -0.25)),
    "pen-grip": dict(f={"index": (30, 28, 8), "middle": (40, 52, 22), "ring": (60, 76, 40),
                        "little": (70, 84, 46)}, spread=0.35, thumb=(36, 48, 16, 10),
                     target=(0.12, 0.75, -0.2)),
    "open-reach": dict(f={"index": (6, 10, 5), "middle": (8, 12, 6), "ring": (10, 14, 7),
                          "little": (13, 16, 8)}, spread=1.35, thumb=(44, 34, 8, 6)),
    "cylinder": None,          # computed from r
}


class Hand(_Model):
    """A hand: palm (with thenar and hypothenar pads and the knuckle arc), a thumb of
    three segments and four fingers of three phalanges, true lengths, as volumes.

    Hand('right', grip='pen-grip', length=0.19)          standalone close-up (metres)
    grips: relaxed, flat-press, fist, point, pen-grip, open-reach, cylinder (r=radius m)
    curl={'index': 0.0, 'little': 1.0}  0 = straight .. 1 = fist, per finger
    fingers={'index': (mcp, pip, dip)}  exact angles; thumb=(spread, abd, mcp, ip)
    Standalone pose: at=(x, y, z), yaw/pitch/roll (deg). At rest the fingers point up and
    the palm faces +z (a camera on the +z side sees the palm)."""

    def __init__(self, side="right", grip="relaxed", length=0.19, r=0.02, curl=None, fingers=None,
                 thumb=None, spread=None, forearm=0.35, prop=True, at=(0, 0, 0), yaw=0.0, pitch=0.0,
                 roll=0.0, width=1.0, prefix=""):
        self.side, self.length, self.r, self.forearm, self.prop = side, length, r, forearm, prop
        self.width = width
        self.at, self.yaw, self.pitch, self.roll = np.asarray(at, float), yaw, pitch, roll
        self.prefix = prefix
        self.grip(grip, r=r, curl=curl, fingers=fingers, thumb=thumb, spread=spread)

    # -- grip ---------------------------------------------------------------------------
    def grip(self, name, r=None, curl=None, fingers=None, thumb=None, spread=None):
        self.grip_name = name
        if r is not None:
            self.r = r
        if name == "cylinder":
            g = self._cylinder(self.r / self.length)
        else:
            g = GRIPS[name]
        self.f = {k: tuple(v) for k, v in g["f"].items()}
        self.spread = g.get("spread", 1.0) if spread is None else spread
        self.thumb = tuple(g["thumb"]) if thumb is None else tuple(thumb)
        self.target = np.asarray(g.get("target", (-0.02, 0.42, -0.16)), float)
        for k, c in (curl or {}).items():
            self.f[k] = tuple(c * a for a in _FIST[k])
        for k, v in (fingers or {}).items():
            self.f[k] = tuple(v)
        return self

    def _cylinder(self, rl):
        f = {}
        for k in FINGERS:
            Rc = rl + _FRAD[k][0] * 0.9
            ls = [_FLEN[k] * p for p in _PHAL]
            th = [2 * math.degrees(math.asin(min(1.0, l / (2 * Rc)))) for l in ls]
            f[k] = (min(90, th[0] * 0.5 + 12), min(105, (th[0] + th[1]) * 0.5),
                    min(80, (th[1] + th[2]) * 0.5))
        return dict(f=f, spread=0.15, thumb=(14, 58, 26, 22), target=(-0.1, 0.5, -(0.06 + rl)))

    # -- structure (hand-local, canonical left) -----------------------------------------
    def joints_local(self):
        out = {}
        for k in FINGERS:
            mcp, pip, dip = self.f[k]
            K = np.array([_KNUCKLE[k][0] * self.width, _KNUCKLE[k][1], -0.004])
            R0 = _rz(-_SPREAD[k] * self.spread)
            ls = [_FLEN[k] * p for p in _PHAL]
            R1 = R0 @ _rx(-mcp)
            P1 = K + R1 @ np.array([0, ls[0], 0])
            R2 = R1 @ _rx(-pip)
            P2 = P1 + R2 @ np.array([0, ls[1], 0])
            R3 = R2 @ _rx(-dip)
            P3 = P2 + R3 @ np.array([0, ls[2], 0])
            out[k] = ([K, P1, P2, P3], [R1, R2, R3])
        sp, ab, mc, ip = self.thumb
        C = np.array([0.105 * self.width, 0.13, -0.04])
        d = _unit([math.sin(sp * DEG) * math.cos(ab * DEG), math.cos(sp * DEG) * math.cos(ab * DEG),
                   -math.sin(ab * DEG)])
        Mt = C + d * 0.22
        tgt = self.target - Mt
        kax = np.cross(d, tgt)
        kax = _unit(kax) if np.linalg.norm(kax) > 1e-9 else _perp(d)
        d1 = _rot_axis(kax, mc) @ d
        P1 = Mt + d1 * 0.16
        d2 = _rot_axis(kax, ip) @ d1
        T = P1 + d2 * 0.14
        out["thumb"] = ([C, Mt, P1, T], [d, d1, d2, kax])
        return out

    def local_prims(self):
        P = []
        J = self.joints_local()
        wd = self.width
        X = np.array([1.0, 0, 0])
        # palm block, flattened and squashed so its end caps stop at the knuckles and wrist
        P.append(cone((0.0, 0.14, -0.012), (0.0, 0.465, -0.01), 0.165 * wd, 0.19 * wd, "palm", wdir=X,
                      sw=1.0, sd=0.30, su=0.33))
        P.append(ell((-0.115 * wd, 0.27, -0.032), (0.07 * wd, 0.17, 0.052), part="palm"))      # hypothenar
        P.append(cone((0.0, -0.03, -0.004), (0.0, 0.14, -0.01), 0.135 * wd, 0.15 * wd, "palm", wdir=X,
                      sw=1.0, sd=0.52, su=0.6))                                                 # wrist
        for k in FINGERS:
            (K, P1, P2, P3), (R1, R2, R3) = J[k]
            r0, r3 = _FRAD[k]
            r1 = r0 * 0.93 + r3 * 0.07
            r2 = r0 * 0.6 + r3 * 0.4
            P.append(ell(K + np.array([0, -0.012, 0.004]), (r0 * 1.12, r0 * 1.05, r0 * 1.0), part="palm"))
            P.append(cone(K, P1, r0, r1, k, wdir=R1 @ X, sd=0.86, split=True))
            P.append(cone(P1, P2, r1 * 0.96, r2, k, wdir=R2 @ X, sd=0.86, split=True))
            P.append(cone(P2, P3 - (R3 @ np.array([0, 1.0, 0])) * r3 * 0.8, r2 * 0.95, r3, k, wdir=R3 @ X,
                          sd=0.84, split=True))
        (C, Mt, P1, T), (d, d1, d2, kax) = J["thumb"]
        e3 = _unit(np.cross(kax, d))
        Rt = np.column_stack([kax, d, e3])
        P.append(ell(C + d * 0.13 + np.array([-0.01, 0.0, -0.028]), (0.085 * wd, 0.15, 0.062),
                     Rt, part="palm"))                                                          # thenar
        P.append(cone(C, Mt, 0.068, 0.056, "thumb", wdir=kax, sd=0.9, split=True))
        Ki = J["index"][0][0]
        uw = _unit(Ki - Mt)
        ww = np.cross(np.array([0, 0, 1.0]), uw)
        P.append(cone(Mt - d * 0.05, Ki + np.array([-0.03, -0.05, -0.01]), 0.06, 0.05, "palm",
                      wdir=ww, sw=1.0, sd=0.42))                                                # thumb web
        P.append(cone(Mt, P1, 0.056, 0.05, "thumb", wdir=kax, sd=0.86, split=True))
        P.append(cone(P1, T - d2 * 0.035, 0.05, 0.043, "thumb", wdir=kax, sd=0.84, split=True))
        if self.forearm:
            P.append(cone((0.0, -self.forearm, 0.0), (0.0, -0.02, -0.004), 0.16 * wd, 0.135 * wd, "forearm",
                          wdir=X, sd=0.7))
        if self.prop and self.grip_name == "pen-grip":
            ti = J["index"][0][3]
            tt = J["thumb"][0][3]
            c = (ti + tt) / 2 + np.array([0.0, 0.0, -0.035])
            web = J["index"][0][0] + np.array([-0.02, -0.05, 0.11])
            u = _unit(web - c)
            P.append(cone(c - u * 0.13, c + u * 0.62, 0.008, 0.022, "prop"))
        if self.prop and self.grip_name == "cylinder":
            rl = self.r / self.length
            ax = _unit([1.0, -0.22, 0.0])
            cc = np.array([0.0, 0.5, -(0.06 + rl)])
            P.append(cone(cc - ax * 0.42, cc + ax * 0.5, rl, rl, "prop", su=0.25))
        return P

    def basis(self):
        """Columns: world directions of hand-local x (thumb side), y (fingers), z (back)."""
        sgn = 1.0 if self.side.startswith("l") else -1.0
        B = np.column_stack([[-sgn, 0, 0], [0, 1.0, 0], [0, 0, -1.0]])
        return _ry(self.yaw) @ _rx(self.pitch) @ _rz(self.roll) @ B

    def prims(self, A=None, b=None, prefix=None):
        """World volumes. A, b: hand-local -> world (default: standalone placement)."""
        if A is None:
            A = self.basis() * self.length
            b = self.at
        pre = self.prefix if prefix is None else prefix
        return [p.moved(A, b, prefix=pre) for p in self.local_prims()]

    def adjacency(self, prefix=None):
        pre = self.prefix if prefix is None else prefix
        s = {(pre + "palm", pre + k) for k in FINGERS + ("thumb", "forearm")}
        s.add((pre + "palm", pre + "prop"))
        return s


# ============================================================================ heads
class Head(_Model):
    """A head built as volumes: cranium, midface, jaw and chin, cheekbones, brow ridge,
    nose wedge (bump optional), lips, ears, and hair masses. Units: head height (crown to
    chin) = 1 locally; `height` sets it in metres. Features (eyes open/closed with lash
    arcs, brows, nose wings, mouth, ear) are 3D lines on the surface.

    Head('female', hair='long', yaw=30, pitch=-10, eyes='closed')
    Head.preset('alicia' | 'brian' | 'brian_held' | 'alicia_held' | 'alicia_46', ...)
    hair: None | 'short' | 'buzz' | 'long' | 'tied' | 'cropped'
    sockets: 'normal' | 'deep' | 'black' (the socket dish turns to shadow / solid black)"""

    def __init__(self, sex="male", age=30, hair="short", yaw=0.0, pitch=0.0, roll=0.0, eyes="open",
                 height=None, at=(0, 0, 0), sockets="normal", jaw=None, chin=None, cheek=None,
                 eye_gap=None, nose_bump=False, ears_out=0.0, mole=False, cowlick=False, smile=0.0,
                 gaze=(0.0, 0.0), brow_gap=None, brow_arch=0.0, lids="normal", mouth_w=None,
                 hair_swing=0.0, neck=True, prefix=""):
        f = sex.startswith("f")
        self.female, self.age, self.hair = f, age, hair
        self.yaw, self.pitch, self.roll = yaw, pitch, roll
        self.eyes, self.sockets, self.smile, self.gaze = eyes, sockets, smile, gaze
        self.HH = height if height is not None else (0.22 if f else 0.24)
        self.at = np.asarray(at, float)
        self.jaw = jaw if jaw is not None else (0.20 if f else 0.235)
        self.chin = chin if chin is not None else (0.068 if f else 0.095)
        self.cheek = cheek if cheek is not None else (0.215 if f else 0.2)
        self.eye_gap = eye_gap if eye_gap is not None else 0.15
        self.nose_bump, self.ears_out, self.mole, self.cowlick = nose_bump, ears_out, mole, cowlick
        self.brow_gap = brow_gap if brow_gap is not None else 0.065
        self.brow_arch, self.lids = brow_arch, lids
        self.mouth_w = mouth_w if mouth_w is not None else (0.12 if f else 0.115)
        self.hair_swing, self.neck, self.prefix = hair_swing, neck, prefix
        self._A = None

    PRESETS = {
        "alicia": dict(sex="female", age=25, hair="long", cheek=0.225, jaw=0.19, chin=0.06,
                       eye_gap=0.16, brow_arch=-0.4, lids="heavy", mouth_w=0.128, mole=True),
        "alicia_46": dict(sex="female", age=46, hair="tied", cheek=0.225, jaw=0.19, chin=0.06,
                          eye_gap=0.16, brow_arch=-0.4, lids="heavy", mouth_w=0.128, mole=True),
        "alicia_held": dict(sex="female", age=43, hair="tied", cheek=0.225, jaw=0.19, chin=0.06,
                            eye_gap=0.16, brow_arch=-0.4, lids="heavy", mouth_w=0.128, mole=True),
        "alicia_stayed": dict(sex="female", age=46, hair="cropped", cheek=0.225, jaw=0.19, chin=0.06,
                              eye_gap=0.16, brow_arch=-0.4, lids="heavy", mouth_w=0.128, mole=True),
        "brian": dict(sex="male", age=26, hair="short", jaw=0.245, chin=0.1, nose_bump=True,
                      ears_out=18.0, cowlick=True, sockets="deep", brow_gap=0.035, brow_arch=-0.5,
                      smile=0.35),
        "brian_held": dict(sex="male", age=44, hair="buzz", jaw=0.265, chin=0.11, nose_bump=True,
                           ears_out=18.0, cowlick=True, sockets="deep", brow_gap=0.03, brow_arch=-0.6),
    }

    @classmethod
    def preset(cls, name, **kw):
        d = dict(cls.PRESETS[name])
        d.update(kw)
        return cls(**d)

    # -- frame -------------------------------------------------------------------------
    def frame(self):
        """(A, b): head-local units -> world. Standalone unless a Body has set it."""
        if self._A is not None:
            return self._A, self._b
        R = _ry(self.yaw) @ _rx(self.pitch) @ _rz(-self.roll)
        return R * self.HH, self.at

    def attach(self, A, b):
        self._A, self._b = A, b
        return self

    # -- volumes (local) ---------------------------------------------------------------
    def local_prims(self, with_neck=None):
        f = self.female
        P = []
        cw = 0.33 if f else 0.338
        P.append(ell((0, 0.12, -0.06), (cw, 0.385, 0.435), part="head"))                      # cranium
        P.append(ell((0, -0.04, 0.13), (0.25 if f else 0.265, 0.27, 0.26), part="head"))         # midface
        g = self.jaw
        chin = np.array([0, -0.445 if f else -0.44, 0.255 if f else 0.27])
        for s in (1, -1):
            gon = np.array([s * g, -0.27 if not f else -0.25, -0.07])
            P.append(cone(gon, chin, 0.05 if f else 0.058, 0.05 if f else 0.068, "head"))
            P.append(cone((s * (g + 0.012), 0.0, -0.11), gon, 0.06, 0.05 if f else 0.056, "head"))
            P.append(ell((s * self.cheek, 0.0, 0.2), (0.1, 0.06, 0.09), part="head"))          # cheekbone
        P.append(ell((0, -0.2, 0.08), (g - 0.015, 0.2, 0.2), part="head"))                      # lower face
        P.append(ell((0, -0.27, 0.22), (0.14, 0.1, 0.13), part="head"))                         # dental arch
        P.append(ell(chin + np.array([0, 0.03, -0.02]), (self.chin, 0.075, 0.072), part="head"))
        P.append(ell((0, 0.17, 0.3), (0.27, 0.05 if f else 0.062, 0.07 if f else 0.082), part="head"))
        P.append(cone((0, 0.12, 0.345), (0, -0.105, 0.452), 0.028, 0.04 if f else 0.043, "nose"))
        for s in (1, -1):
            P.append(ell((s * 0.045, -0.115, 0.405), (0.038, 0.032, 0.038), part="nose"))
        if self.nose_bump:
            P.append(ell((0, 0.035, 0.408), (0.03, 0.038, 0.024), part="nose"))
        P.append(ell((0, -0.205, 0.35), (0.11, 0.03, 0.05), part="head"))                       # upper lip
        P.append(ell((0, -0.266, 0.335), (0.1, 0.038 if f else 0.034, 0.05), part="head"))      # lower lip
        for s, nm in ((1, "ear_l"), (-1, "ear_r")):
            R = _ry(s * self.ears_out) @ _rx(-14)
            P.append(ell((s * 0.33, 0.0, -0.065), (0.036, 0.14, 0.085), R, part=nm))
        neck = self.neck if with_neck is None else with_neck
        if neck:
            P.append(cone((0, -0.22, -0.1), (0, -0.8, -0.13), 0.15 if f else 0.17, 0.155 if f else 0.18, "neck"))
        P += self._hair()
        return P

    def _hair(self):
        h = self.hair
        if not h:
            return []
        P = []
        line = plane_keep((0, 0.3, 0.3), (0, 0.75, -0.66))
        grow = {"short": 0.035, "buzz": 0.014, "long": 0.04, "tied": 0.022, "cropped": 0.02}.get(h, 0.03)
        P.append(ell((0, 0.12, -0.06), (0.338 + grow, 0.385 + grow, 0.435 + grow), part="hair", clip=[line]))
        Rs = _rx(-self.hair_swing)
        piv = np.array([0, 0.3, -0.1])
        if h == "long":
            a = piv + Rs @ (np.array([0, 0.05, -0.2]) - piv)
            b = piv + Rs @ (np.array([0, -1.6, -0.42]) - piv)
            P.append(cone(a, b, 0.33, 0.29, "hair", wdir=(1, 0, 0), sw=1.05, sd=0.48, su=0.55))
            for s in (1, -1):
                a = piv + Rs @ (np.array([s * 0.28, 0.12, -0.04]) - piv)
                b = piv + Rs @ (np.array([s * 0.3, -0.78, -0.16]) - piv)
                P.append(cone(a, b, 0.08, 0.09, "hair", sd=0.6))
        if h == "tied":
            P.append(ell((0, -0.1, -0.5), (0.13, 0.11, 0.1), part="hair_bun"))
        return P

    # -- world ---------------------------------------------------------------------------
    def prims(self):
        A, b = self.frame()
        P = self.local_prims()
        if self._A is None:                       # standalone: cut the neck and hair off flat
            cut = plane_keep((0, -0.72, 0), (0, 1.0, 0))
            P = [Prim(p.kind, p.M, p.c, p.part, p.pa, p.pb, p.ra, p.rb, list(p.clip) + [cut], p.size,
                      p.split, p.tag) for p in P]
        return [p.moved(A, b, prefix=self.prefix) for p in P]

    def adjacency(self):
        p = self.prefix
        return {(p + "head", p + "nose"), (p + "head", p + "ear_l"), (p + "head", p + "ear_r"),
                (p + "head", p + "neck")}

    def _surf(self, xy, z0=2.0):
        """z of the front skin surface at head-local (x, y) (ray cast toward -z)."""
        xy = np.asarray(xy, float)
        ro = np.column_stack([xy, np.full(len(xy), z0)])
        rd = np.tile([0, 0, -1.0], (len(xy), 1))
        best = np.full(len(xy), _INF)
        for p in self.local_prims(with_neck=False):
            if p.part not in ("head", "nose"):
                continue
            t, _ = p.hit(ro, rd)
            best = np.minimum(best, t)
        return z0 - np.where(np.isfinite(best), best, z0 + 0.5)

    def _lift(self, xy, out=0.006):
        xy = np.asarray(xy, float)
        z = self._surf(xy) + out
        return np.column_stack([xy, z])

    def local_features(self):
        """[(points (N,3) head-local, kind, parts, weight)]"""
        F = []
        sp = lambda pts, n=0.012: geom.spline(pts, step=n)   # noqa: E731
        f = self.female
        for s in (1, -1):
            ex, ey = s * self.eye_gap, 0.055
            inner, outer = ex - s * 0.068, ex + s * 0.074
            if self.eyes == "closed":
                lid = sp([(inner, ey - 0.004), (ex - s * 0.03, ey - 0.02), (ex + s * 0.012, ey - 0.026),
                          (outer, ey - 0.006)])
                F.append((lid, "lid", 0.9))
                for u in (0.3, 0.45, 0.6, 0.75, 0.88):
                    i = int(u * (len(lid) - 1))
                    p0 = lid[i]
                    tdir = np.array([s * (0.4 + u * 0.6), -1.0])
                    tdir = tdir / np.linalg.norm(tdir)
                    F.append((np.array([p0, p0 + tdir * (0.022 + 0.01 * u)]), "lash", 0.6))
            else:
                up = sp([(inner, ey - 0.004), (ex - s * 0.012, ey + 0.033), (outer, ey + 0.004)])
                lo = sp([(inner + s * 0.01, ey - 0.008), (ex + s * 0.01, ey - 0.026), (outer - s * 0.006, ey - 0.002)])
                F.append((up, "lid", 0.95))
                F.append((lo, "lid", 0.35))
                if self.lids == "heavy" or self.age > 35:
                    F.append((sp([(inner + s * 0.012, ey + 0.012), (ex, ey + 0.05), (outer - s * 0.006, ey + 0.022)]),
                              "lid", 0.3))
                gx, gy = self.gaze
                ic = np.array([ex + gx * 0.03, ey + 0.002 + gy * 0.015])
                ang = np.linspace(0, 2 * math.pi, 28)
                circ = ic + 0.03 * np.column_stack([np.cos(ang), np.sin(ang)])
                yu = np.interp(circ[:, 0] * s, np.sort(up[:, 0] * s), up[np.argsort(up[:, 0] * s), 1])
                yl = np.interp(circ[:, 0] * s, np.sort(lo[:, 0] * s), lo[np.argsort(lo[:, 0] * s), 1])
                inside = (circ[:, 1] < yu - 0.004) & (circ[:, 1] > yl + 0.002)
                for r0, r1 in _runs(inside):
                    if r1 - r0 >= 3:
                        F.append((circ[r0:r1], "iris", 0.5))
                F.append((ic + 0.011 * np.column_stack([np.cos(ang), np.sin(ang)]), "mark", 1.0))
            # brows: low, level strokes (brow_arch < 0 flattens)
            bi = s * self.brow_gap
            arch = 0.016 * (1 + self.brow_arch)
            F.append((sp([(bi, ey + 0.085), (ex - s * 0.005, ey + 0.095 + arch),
                          (ex + s * 0.095, ey + 0.082 + arch * 0.4)]), "brow", 1.0))
            # nose wing crease
            F.append((sp([(s * 0.055, -0.072), (s * 0.084, -0.105), (s * 0.074, -0.138), (s * 0.04, -0.15)]),
                      "nose", None))
            if self.age > 38:
                F.append((sp([(outer + s * 0.012, ey + 0.004), (outer + s * 0.05, ey + 0.016)]), "feature", 0.4))
                F.append((sp([(outer + s * 0.012, ey - 0.012), (outer + s * 0.048, ey - 0.03)]), "feature", 0.4))
                F.append((sp([(s * 0.085, -0.13), (s * 0.11, -0.19), (s * 0.12, -0.235)]), "feature", None))
        mw, sm = self.mouth_w, self.smile * 0.018
        F.append((sp([(-mw, -0.233 + sm), (-mw * 0.45, -0.238), (0, -0.236), (mw * 0.45, -0.238),
                       (mw, -0.233 + sm)]), "mouth", 0.85))
        F.append((sp([(-0.045, -0.305), (0, -0.31), (0.045, -0.305)]), "mouth", 0.35))
        out = []
        for pts, kind, w in F:
            out.append((self._lift(pts, 0.006), kind, ("head", "nose"), w))
        if self.mole:
            ang = np.linspace(0, 2 * math.pi, 14)
            c = np.array([0.205, 0.035])
            out.append((self._lift(c + 0.011 * np.column_stack([np.cos(ang), np.sin(ang)]), 0.008), "mark",
                        ("head",), 1.0))
        for s, nm in ((1, "ear_l"), (-1, "ear_r")):
            R = _ry(s * self.ears_out) @ _rx(-14)
            ph = np.linspace(-1.2, 3.6, 24)
            loc = np.column_stack([np.full(len(ph), s * 0.04), 0.1 * np.sin(ph), 0.058 * np.cos(ph)])
            out.append((loc @ R.T + np.array([s * 0.33, 0.0, -0.065]), "ear", (nm,), 0.5))
        if self.cowlick and self.hair:
            for dx, lean in ((-0.03, -0.25), (0.0, 0.05), (0.03, 0.3)):
                base = np.array([dx, 0.535, -0.12])
                out.append((np.array([base, base + np.array([lean * 0.05, 0.03, 0.02]),
                                      base + np.array([lean * 0.09, 0.075, 0.03])]), "mark", ("hair",), 1.0))
        return out

    def features(self):
        A, b = self.frame()
        out = []
        for pts, kind, parts, w in self.local_features():
            P = np.asarray(pts, float) @ A.T + b
            tol = 0.03 * self.HH if kind not in ("mark", "ear") else 0.06 * self.HH
            out.append(Feature(P, kind, tuple(self.prefix + p for p in parts), w, tol))
        return out

    def shade_tweak(self, view, nd):
        """Eye sockets as concave dishes: the half facing away from the light goes dark."""
        A, b = self.frame()
        Ainv = np.linalg.inv(A)
        R = A / self.HH
        ii, jj = view._ij
        loc = (view._pos - b) @ Ainv.T
        pidx = [i for i, n in enumerate(view.part_names) if n in (self.prefix + "head", self.prefix + "nose")]
        onp = np.isin(view.pbuf[ii, jj], pidx)
        depth = {"normal": 1.1, "deep": 2.2, "black": 2.2}.get(self.sockets, 1.1)
        rx, ry = (0.088, 0.066) if self.sockets == "black" else (0.105, 0.085)
        for s in (1, -1):
            ex, ey = s * self.eye_gap, 0.06
            dx = (loc[:, 0] - ex) / rx
            dy = (loc[:, 1] - ey) / ry
            rr = dx * dx + dy * dy
            m = onp & (rr < 1.0) & (loc[:, 2] > 0.12)
            if not m.any():
                continue
            if self.sockets == "black":
                nd[ii[m], jj[m]] = -1.0
                continue
            nl = np.column_stack([-dx[m] * depth * 0.8, -dy[m] * depth * 1.2, np.ones(m.sum())])
            nw = nl @ R.T
            nw /= np.linalg.norm(nw, axis=1)[:, None]
            sh = nw @ view.light
            fade = np.clip((1 - rr[m]) * 3, 0, 1)
            cur = nd[ii[m], jj[m]]
            nd[ii[m], jj[m]] = np.minimum(cur, cur * (1 - fade) + sh * fade)
        return nd


# ============================================================================ bodies
# skeleton: name, parent, rest offset from the parent (x = figure's left, y up, z front),
# in units of the figure's height H. Joint heights: pelvis .555, chest .745, neck .82,
# head pivot .89 (eyes .935), shoulders .80, elbows .615, wrists .47, hips .52, knees .275,
# ankles .037: a 7.5-head adult.
_SKEL = [
    ("pelvis", None, (0, 0.555, 0)),
    ("spine1", "pelvis", (0, 0.06, -0.005)),
    ("spine2", "spine1", (0, 0.07, -0.003)),
    ("chest", "spine2", (0, 0.06, 0.0)),
    ("neck", "chest", (0, 0.075, -0.008)),
    ("head", "neck", (0, 0.07, 0.01)),
    ("l_clav", "chest", (0.012, 0.062, 0.012)),
    ("l_shoulder", "l_clav", ("SW", -0.004, -0.014)),
    ("l_elbow", "l_shoulder", (0, -0.186, 0)),
    ("l_wrist", "l_elbow", (0, -0.146, 0)),
    ("r_clav", "chest", (-0.012, 0.062, 0.012)),
    ("r_shoulder", "r_clav", ("-SW", -0.004, -0.014)),
    ("r_elbow", "r_shoulder", (0, -0.186, 0)),
    ("r_wrist", "r_elbow", (0, -0.146, 0)),
    ("l_hip", "pelvis", (0.05, -0.035, 0.0)),
    ("l_knee", "l_hip", (0, -0.245, 0.004)),
    ("l_ankle", "l_knee", (0, -0.238, -0.01)),
    ("r_hip", "pelvis", (-0.05, -0.035, 0.0)),
    ("r_knee", "r_hip", (0, -0.245, 0.004)),
    ("r_ankle", "r_knee", (0, -0.238, -0.01)),
]
JOINTS = [s[0] for s in _SKEL]
_SPINE = {"pelvis", "spine1", "spine2", "chest", "neck", "head"}


def _jrot(name, a):
    """Joint rotation in its parent frame from (flex, side, twist) degrees.
    spine/neck/head: flex + bends forward, side + toward the figure's left, twist + turns left.
    shoulder/hip: flex + swings the limb forward, side + out to the side (abduction),
    twist + external rotation. elbow: flex + bends; twist + supinates (palm turns forward).
    knee: flex + bends. wrist: flex + toward the palm, side + toward the thumb.
    ankle: flex + toes up. clav: flex + forward, side + shrug."""
    fl, sd, tw = (tuple(a) + (0, 0, 0))[:3]
    if name in _SPINE:
        return _rz(-sd) @ _rx(fl) @ _ry(tw)
    s = 1.0 if name.startswith("l_") else -1.0
    j = name[2:]
    if j in ("shoulder", "hip"):
        return _rz(s * sd) @ _rx(-fl) @ _ry(s * tw)
    if j == "elbow":
        return _rx(-fl) @ _ry(s * tw)
    if j == "knee":
        return _rx(fl) @ _ry(s * tw)
    if j == "wrist":
        return _rz(-s * fl) @ _rx(-sd)
    if j == "ankle":
        return _rx(-fl) @ _rz(s * sd)
    if j == "clav":
        return _rz(s * sd) @ _ry(-s * fl)
    return np.eye(3)


class Body(_Model):
    """A poseable adult figure.

    Body('male' | 'female', height=None (1.83 / 1.65 m), build=0.5 (0 slight .. 1 massive),
         heads=7.5, head=Head(...) or a Head preset name, clothes=('tshirt', 'trousers'))
    .pose(name, **kw)   named pose (POSES); returns self
    .set(l_elbow=(90, 0, 0), ...)   joint angles (flex, side, twist) in degrees
    .place(at=(x, y, z), yaw=0, pitch=0, roll=0, ground=True)
    .grips(left='relaxed', right='fist')  hand grips (see Hand)
    .joints()   world joint positions; .view(cam, light) -> View"""

    def __init__(self, sex="male", height=None, build=0.5, heads=7.5, head=None, clothes=(),
                 hands=True, shoulders=None, hips=None, bust=1.0, neck=1.0, hand_len=None, prefix=""):
        self.female = sex.startswith("f")
        f = self.female
        self.H = height if height is not None else (1.65 if f else 1.83)
        self.build, self.heads, self.bust, self.neck_len = build, heads, bust, neck
        self.sw = shoulders if shoulders is not None else (0.083 if f else 0.095) + 0.016 * (build - 0.5)
        self.hipw = hips if hips is not None else (1.0 if not f else 1.08)
        if head is None:
            head = Head("female" if f else "male", hair="long" if f else "short")
        elif isinstance(head, str):
            head = Head.preset(head)
        self.head = head
        self.head.HH = self.H / heads
        self.hand_len = hand_len if hand_len is not None else (0.111 if f else 0.108)
        self.hands = {"l": Hand("left", forearm=0, prefix=prefix + "l_"),
                      "r": Hand("right", forearm=0, prefix=prefix + "r_")} if hands else {}
        self.clothes = list(clothes)
        self.angles = {j: (0.0, 0.0, 0.0) for j in JOINTS}
        self.angles["l_shoulder"] = self.angles["r_shoulder"] = (0.0, 7.0 if f else 6.0, 0.0)
        self.at, self.yaw, self.pitch, self.roll, self.ground = np.zeros(3), 0.0, 0.0, 0.0, True
        self.pose_name = "rest"
        self.prefix = prefix
        self._cache = None

    # -- posing ------------------------------------------------------------------------
    def set(self, **angles):
        for k, v in angles.items():
            if k not in self.angles:
                raise KeyError(f"unknown joint {k!r}; joints: {JOINTS}")
            self.angles[k] = tuple((tuple(v) + (0, 0, 0))[:3])
        self._cache = None
        return self

    def grips(self, left=None, right=None, **kw):
        if left and "l" in self.hands:
            self.hands["l"].grip(left, **kw)
        if right and "r" in self.hands:
            self.hands["r"].grip(right, **kw)
        self._cache = None
        return self

    def place(self, at=(0, 0, 0), yaw=None, pitch=None, roll=None, ground=None):
        """Put the figure in the world: at = the point under the pelvis on the floor (with
        ground=True the lowest point of the figure rests at at[1]); yaw turns it (deg about
        up; 0 faces +z), pitch / roll tip it (lying down)."""
        self.at = np.asarray(at, float)
        if yaw is not None:
            self.yaw = self._user_yaw = yaw
        if pitch is not None:
            self.pitch = pitch
        if roll is not None:
            self.roll = roll
        if ground is not None:
            self.ground = ground
        self._cache = None
        return self

    def pose(self, name, mirror=False, **kw):
        """Apply a named pose (POSES) on top of rest; kw go to the pose (e.g. phase=)."""
        fn = POSES[name]
        self.angles = {j: (0.0, 0.0, 0.0) for j in JOINTS}
        self.angles["l_shoulder"] = self.angles["r_shoulder"] = (0.0, 7.0 if self.female else 6.0, 0.0)
        self.pitch = self.roll = 0.0
        self.yaw = getattr(self, "_user_yaw", 0.0)
        if "l" in self.hands:
            self.grips("relaxed", "relaxed")
        fn(self, **kw)
        if mirror:
            self.mirror()
        self.pose_name = name
        self._cache = None
        return self

    def mirror(self):
        """Swap left and right (sideways angles change sign)."""
        new = {}
        for j, (fl, sd, tw) in self.angles.items():
            if j.startswith("l_") or j.startswith("r_"):
                o = ("r_" if j.startswith("l_") else "l_") + j[2:]
                new[o] = (fl, sd, tw)
            else:
                new[j] = (fl, -sd, -tw)
        self.angles = new
        if "l" in self.hands:
            gl, gr = self.hands["l"].grip_name, self.hands["r"].grip_name
            fl, fr = dict(self.hands["l"].f), dict(self.hands["r"].f)
            self.hands["l"].grip(gr)
            self.hands["r"].grip(gl)
            self.hands["l"].f, self.hands["r"].f = fr, fl
        self._cache = None
        return self

    # -- kinematics --------------------------------------------------------------------
    def _fk(self, shift=None):
        H = self.H
        R0 = _ry(self.yaw) @ _rx(self.pitch) @ _rz(-self.roll)
        J, W = {}, {}
        for name, parent, off in _SKEL:
            off = tuple(self.sw if o == "SW" else (-self.sw if o == "-SW" else o) for o in off)
            o = np.array(off, float) * H
            if name in ("l_hip", "r_hip"):
                o[0] *= self.hipw
            if name == "head":
                o *= self.neck_len
            if parent is None:
                J[name] = np.zeros(3) + o
                W[name] = R0 @ _jrot(name, self.angles[name])
                J[name] = R0 @ o
            else:
                J[name] = J[parent] + W[parent] @ o
                W[name] = W[parent] @ _jrot(name, self.angles[name])
        base = self.at + (shift if shift is not None else 0)
        return {k: v + base for k, v in J.items()}, W

    def joints(self):
        return self._solve()[0]

    def frames(self):
        return self._solve()[1]

    def _solve(self):
        if self._cache is not None:
            return self._cache
        J, W = self._fk()
        shift = np.zeros(3)
        shift[0], shift[2] = -J["pelvis"][0] + self.at[0], -J["pelvis"][2] + self.at[2]
        if self.ground:
            self._cache = (J, W, [])
            P = self._body_prims(J, W, clothes=False)
            lo = min(p.samples(8)[:, 1].min() for p in P)
            shift[1] = self.at[1] - lo
        J = {k: v + shift for k, v in J.items()}
        self._cache = (J, W, None)
        return self._cache

    # -- volumes -----------------------------------------------------------------------
    def prims(self):
        J, W, P = self._solve()
        if P is None:
            P = self._body_prims(J, W, clothes=True)
            self._cache = (J, W, P)
        return P

    def _head_frame(self, J, W):
        HH = self.H / self.heads
        piv_local = np.array([0, -0.29, -0.11])
        A = W["head"] * HH
        return A, J["head"] - A @ piv_local

    def _body_prims(self, J, W, clothes=True):
        H, f, b = self.H, self.female, self.build
        g = 0.86 + 0.3 * b                       # soft-tissue scale
        pre = self.prefix
        X, Y, Z = np.eye(3)

        def at(j, off):
            return J[j] + W[j] @ (np.asarray(off, float) * H)

        P = []
        # ---- torso: pelvis bowl + abdomen + rib-cage egg + shoulder girdle (one mass)
        P.append(ell(at("pelvis", (0, -0.004, 0.004)), np.array([0.088 * self.hipw, 0.06, 0.052]) * H * g,
                     W["pelvis"], part=pre + "pelvis"))
        for s in (1, -1):
            P.append(ell(at("pelvis", (s * 0.04 * self.hipw, -0.03, -0.026)),
                         np.array([0.048, 0.054, 0.04]) * H * g * (1.06 if f else 1.0), W["pelvis"], part=pre + "pelvis"))
        wa = (0.07 if f else 0.077) * g ** 1.4
        P.append(cone(at("pelvis", (0, 0.035, 0.01)), at("spine2", (0, -0.005, 0.01)), wa * H,
                      wa * H * (1.02 if f else 1.06), pre + "torso", wdir=W["spine1"] @ X, sw=1.0,
                      sd=0.66 + 0.12 * b, su=0.9))
        rib = np.array([0.079 if f else 0.088, 0.1, 0.06 if f else 0.066]) * H
        P.append(ell(at("chest", (0, -0.008, 0.006)), rib * np.array([g, 1, g]), W["chest"], part=pre + "torso"))
        P.append(ell(at("chest", (0, 0.036, -0.004)), np.array([self.sw + 0.004, 0.05, 0.06]) * H *
                     np.array([1.0, 1.0, g]), W["chest"], part=pre + "torso"))
        for s in (1, -1):
            if f:
                P.append(ell(at("chest", (s * 0.044, -0.008, 0.043)), np.array([0.04, 0.038, 0.037]) * H *
                             self.bust * (0.9 + 0.2 * b), W["chest"] @ _ry(s * 12), part=pre + "torso"))
            else:
                P.append(ell(at("chest", (s * 0.05, 0.02, 0.042)), np.array([0.056, 0.042, 0.03]) * H * g,
                             W["chest"], part=pre + "torso"))
            sh = J[("l_" if s > 0 else "r_") + "shoulder"]
            tp = cone(at("neck", (s * 0.006, -0.008, -0.014)), sh + W["chest"] @ np.array([0, 0.012, -0.01]) * H,
                      (0.037 if f else 0.044) * H * g, (0.028 if f else 0.032) * H * g, pre + "torso")
            tp.tag = "trap"
            P.append(tp)
        # ---- neck and head
        nr = (0.03 if f else 0.036) * H * (0.9 + 0.2 * b)
        P.append(cone(at("neck", (0, -0.025, 0.004)), at("head", (0, 0.012, 0.004)), nr, nr * 0.93, pre + "neck"))
        if self.head is not None:
            A, bb = self._head_frame(J, W)
            self.head.attach(A, bb)
            for p in self.head.local_prims(with_neck=False):
                P.append(p.moved(A, bb, prefix=pre))
        # ---- arms
        for side, s in (("l", 1.0), ("r", -1.0)):
            sh, el, wr = J[side + "_shoulder"], J[side + "_elbow"], J[side + "_wrist"]
            Wu, Wf, Ww = W[side + "_shoulder"], W[side + "_elbow"], W[side + "_wrist"]
            ua, fa = pre + side + "_uarm", pre + side + "_farm"
            P.append(ell(sh + Wu @ np.array([s * 0.007, -0.012, 0.0]) * H,
                         np.array([0.036, 0.047, 0.038]) * H * g * (0.86 if f else 1.0), Wu, part=ua))
            P.append(cone(sh, el, (0.029 if f else 0.032) * H * g, (0.02 if f else 0.022) * H * g, ua))
            P.append(ell(sh + (el - sh) * 0.45 + Wu @ np.array([0, 0, 0.006]) * H,
                         np.array([0.026, 0.066, 0.028]) * H * g * (0.85 if f else 1.0), Wu, part=ua))
            P.append(ell(el, np.array([0.021, 0.021, 0.021]) * H * g * (0.9 if f else 1.0), part=ua))
            thumb_dir = Ww @ Z
            P.append(cone(el, wr, (0.024 if f else 0.026) * H * g, (0.014 if f else 0.0155) * H,
                          fa, wdir=thumb_dir, sw=1.12, sd=0.78))
            P.append(ell(el + (wr - el) * 0.27, np.array([0.027, 0.062, 0.024]) * H * g * (0.86 if f else 1.0),
                         Wf, part=fa))
            if side in self.hands:
                hb = np.column_stack([[0, 0, 1.0], [0, -1.0, 0], [s, 0, 0]])
                A = Ww @ hb * (self.hand_len * H)
                hp = self.hands[side].prims(A, wr + Ww @ np.array([0, -0.004, 0]) * H)
                P += hp
        # ---- legs
        for side, s in (("l", 1.0), ("r", -1.0)):
            hp, kn, an = J[side + "_hip"], J[side + "_knee"], J[side + "_ankle"]
            Wt, Ws, Wa = W[side + "_hip"], W[side + "_knee"], W[side + "_ankle"]
            th, sn, ft = pre + side + "_thigh", pre + side + "_shin", pre + side + "_foot"
            P.append(cone(hp + Wt @ np.array([s * 0.008, 0.012, 0.0]) * H, kn,
                          (0.06 if f else 0.056) * H * g, 0.031 * H * g, th))
            P.append(ell(hp + (kn - hp) * 0.42 + Wt @ np.array([0, 0, 0.01]) * H,
                         np.array([0.05, 0.12, 0.05]) * H * g, Wt, part=th))
            P.append(ell(kn + Ws @ np.array([0, 0.006, 0.016]) * H, np.array([0.021, 0.024, 0.018]) * H, Ws, part=th))
            P.append(cone(kn, an, 0.031 * H * g, (0.017 if f else 0.019) * H, sn))
            P.append(ell(kn + (an - kn) * 0.3 + Ws @ np.array([0, 0, -0.012]) * H,
                         np.array([0.033, 0.074, 0.033]) * H * g * (0.94 if f else 1.0), Ws, part=sn))
            P.append(ell(an + Wa @ np.array([0, -0.018, -0.012]) * H, np.array([0.017, 0.019, 0.026]) * H, Wa, part=ft))
            P.append(cone(an + Wa @ np.array([0, 0.0, 0.004]) * H, an + Wa @ np.array([0, -0.021, 0.07]) * H,
                          0.019 * H, 0.011 * H, ft, wdir=Wa @ X, sw=1.25, sd=0.95))
            P.append(ell(an + Wa @ np.array([0, -0.026, 0.084]) * H, np.array([0.026, 0.0105, 0.033]) * H,
                         Wa, part=ft))
        if clothes and self.clothes:
            P += self._garments(J, W, P)
        return P

    # -- clothing ----------------------------------------------------------------------
    def _garments(self, J, W, body):
        H = self.H
        out = []
        X, Y, Z = np.eye(3)
        pre = self.prefix

        def at(j, off):
            return J[j] + W[j] @ (np.asarray(off, float) * H)

        def parts(*names):
            return [p for p in body if p.part in tuple(pre + n for n in names)]

        for gname in self.clothes:
            if gname in ("tshirt", "jacket", "shirt"):
                e = {"tshirt": 0.009, "shirt": 0.007, "jacket": 0.017}[gname] * H
                hem_y = {"tshirt": -0.035, "shirt": -0.04, "jacket": -0.085}[gname]
                hem = plane_keep(at("pelvis", (0, hem_y, 0)), W["pelvis"] @ Y)
                dip = 0.75 if gname == "jacket" else 0.4
                neckc = plane_keep(at("chest", (0, 0.062, 0.02)), W["chest"] @ _unit([0, -1.0, dip]))
                for p in parts("torso"):
                    if p.tag == "trap":
                        a = p.c
                        u = _unit(p.M @ p.pb)
                        L = float(np.linalg.norm(p.M @ p.pb))
                        out.append(p.inflated(e, pre + gname, clip=[plane_keep(a + u * L * 0.38, u)]))
                    else:
                        out.append(p.inflated(e, pre + gname, clip=[hem, neckc]))
                for p in parts("pelvis"):
                    out.append(p.inflated(e + 0.006 * H, pre + gname, clip=[hem]))
                for side in ("l", "r"):
                    sh, el, wr = J[side + "_shoulder"], J[side + "_elbow"], J[side + "_wrist"]
                    if gname == "tshirt":
                        cut = sh + (el - sh) * 0.42
                        u = _unit(el - sh)
                        for p in parts(side + "_uarm"):
                            out.append(p.inflated(e * 1.25, pre + gname, clip=[plane_keep(cut, -u)]))
                    else:
                        u = _unit(wr - el)
                        cuff = plane_keep(wr - u * 0.018 * H, -u)
                        for p in parts(side + "_uarm"):
                            out.append(p.inflated(e * 0.8, pre + gname))
                        for p in parts(side + "_farm"):
                            out.append(p.inflated(e * 0.75, pre + gname, clip=[cuff]))
            elif gname in ("trousers", "jeans"):
                waist = plane_keep(at("pelvis", (0, 0.045, 0)), -(W["pelvis"] @ Y))
                for p in parts("pelvis"):
                    out.append(p.inflated(0.011 * H, pre + "trousers", clip=[waist]))
                for side in ("l", "r"):
                    an, kn = J[side + "_ankle"], J[side + "_knee"]
                    u = _unit(an - kn)
                    hem = plane_keep(an - u * 0.012 * H, -u)
                    for p in parts(side + "_thigh"):
                        out.append(p.inflated(0.008 * H, pre + "trousers", clip=[waist]))
                    for p in parts(side + "_shin"):
                        out.append(p.inflated(0.011 * H, pre + "trousers", clip=[hem]))
            elif gname == "skirt":
                top = at("pelvis", (0, 0.04, 0.0))
                d = W["pelvis"] @ _unit([0, -1.0, 0.05])
                out.append(cone(top, top + d * 0.27 * H, 0.08 * H * self.hipw, 0.13 * H, pre + "skirt",
                                wdir=W["pelvis"] @ X, sw=1.0, sd=0.8, su=0.12))
        return out

    def _folds(self):
        """Fold lines at bent joints of the garments (3D arcs on the concave side)."""
        if not self.clothes:
            return []
        J, W = self.joints(), self.frames()
        H = self.H
        F = []
        pre = self.prefix

        def arcs(Jc, ua, ub, r, n, part, spread=70, offs=(-0.6, 0.0, 0.6)):
            bend = _unit(ub - (ub @ ua) * ua) if np.linalg.norm(ub - (ub @ ua) * ua) > 1e-6 else None
            if bend is None:
                return
            side = np.cross(ua, bend)
            for k, o in enumerate(offs[:n]):
                ph = np.linspace(-spread, spread, 15) * DEG
                c = Jc + (ua if o < 0 else ub) * o * r
                pts = c[None, :] + r * (np.cos(ph)[:, None] * bend[None, :] + np.sin(ph)[:, None] * side[None, :])
                pts += ua[None, :] * (np.sin(ph * 1.7)[:, None] * r * 0.25)
                F.append(Feature(pts, "fold", (pre + part,), None, tol=r * 0.6))

        for g in self.clothes:
            for side in ("l", "r"):
                if g in ("jacket", "shirt"):
                    sh, el, wr = J[side + "_shoulder"], J[side + "_elbow"], J[side + "_wrist"]
                    ua, ub = _unit(el - sh), _unit(wr - el)
                    ang = math.degrees(math.acos(np.clip(ua @ ub, -1, 1)))
                    n = int(np.clip(ang / 28, 0, 3))
                    if n:
                        arcs(el, -ua, ub, 0.03 * H, n, g)
                if g in ("trousers", "jeans"):
                    hp, kn, an = J[side + "_hip"], J[side + "_knee"], J[side + "_ankle"]
                    ua, ub = _unit(kn - hp), _unit(an - kn)
                    ang = math.degrees(math.acos(np.clip(ua @ ub, -1, 1)))
                    n = int(np.clip(ang / 28, 0, 3))
                    if n:
                        arcs(kn, -ua, ub, 0.04 * H, n, "trousers")
                    down = W["pelvis"] @ np.array([0, -1.0, 0])
                    ang = math.degrees(math.acos(np.clip(down @ ua, -1, 1)))
                    n = int(np.clip(ang / 35, 0, 2))
                    if n:
                        arcs(hp + W["pelvis"] @ np.array([0, 0, 0.02]) * H, -down, ua, 0.06 * H, n, "trousers",
                             spread=40)
        return F

    # -- outputs -----------------------------------------------------------------------
    def features(self):
        self.prims()
        F = []
        if self.head is not None:
            hf = self.head.features()
            for ft in hf:
                ft.parts = tuple(self.prefix + p if not p.startswith(self.prefix) else p for p in ft.parts)
            F += hf
        F += self._folds()
        return F

    def adjacency(self):
        p = self.prefix
        s = {("pelvis", "torso"), ("torso", "neck"), ("neck", "head"), ("head", "nose"),
             ("head", "ear_l"), ("head", "ear_r"), ("torso", "l_uarm"), ("torso", "r_uarm"),
             ("l_uarm", "l_farm"), ("r_uarm", "r_farm"), ("l_farm", "l_palm"), ("r_farm", "r_palm"),
             ("pelvis", "l_thigh"), ("pelvis", "r_thigh"), ("l_thigh", "l_shin"), ("r_thigh", "r_shin"),
             ("l_shin", "l_foot"), ("r_shin", "r_foot"), ("torso", "pelvis")}
        s = {(p + a, p + b) for a, b in s}
        for side in ("l", "r"):
            if side in self.hands:
                s |= self.hands[side].adjacency(p + side + "_")
        return s

    def shade_tweak(self, view, nd):
        return self.head.shade_tweak(view, nd) if self.head is not None else nd


# ============================================================================ poses
def _p(**kw):
    def fn(b, **_):
        ang = {k: v for k, v in kw.items() if k in JOINTS}
        b.set(**ang)
        if "grips" in kw:
            b.grips(*kw["grips"])
        if "pitch" in kw:
            b.pitch = kw["pitch"]
        if "roll" in kw:
            b.roll = kw["roll"]
        if "yaw" in kw:
            b.yaw = kw["yaw"]
    return fn


def _walk(b, phase=0.0):
    """Contact position (left heel strikes forward); phase=0.5 is the mirror image."""
    s = 1 if (phase % 1.0) < 0.5 else -1
    L, R = ("l_", "r_") if s > 0 else ("r_", "l_")
    b.set(**{L + "hip": (24, 2, 4), L + "knee": (4, 0, 0), L + "ankle": (8, 0, 0),
             R + "hip": (-14, 2, 4), R + "knee": (14, 0, 0), R + "ankle": (-16, 0, 0),
             R + "shoulder": (22, 6, 0), R + "elbow": (24, 0, 10), L + "shoulder": (-22, 7, 0),
             L + "elbow": (10, 0, 8), "pelvis": (0, 0, s * 5), "chest": (2, 0, -s * 8),
             "spine1": (3, 0, 0), "neck": (4, 0, 0), "head": (-2, 0, s * 3)})


def _run(b, phase=0.0):
    """phase 0: drive (left knee forward and high, right leg pushing off behind);
    phase 0.5: flight (legs folded, both feet off the ground)."""
    if (phase % 1.0) < 0.25 or (phase % 1.0) >= 0.75:
        b.set(l_hip=(72, 4, 6), l_knee=(98, 0, 0), l_ankle=(10, 0, 0),
              r_hip=(-24, 3, 4), r_knee=(22, 0, 0), r_ankle=(-34, 0, 0),
              r_shoulder=(58, 10, 0), r_elbow=(96, 0, 20), l_shoulder=(-46, 10, 0), l_elbow=(78, 0, 20),
              spine1=(10, 0, 0), spine2=(4, 0, 0), chest=(2, 0, -10), pelvis=(4, 0, 8), neck=(-4, 0, 0),
              head=(-6, 0, 4))
    else:
        b.set(l_hip=(30, 4, 4), l_knee=(62, 0, 0), l_ankle=(4, 0, 0),
              r_hip=(2, 3, 4), r_knee=(112, 0, 0), r_ankle=(-30, 0, 0),
              r_shoulder=(16, 10, 0), r_elbow=(92, 0, 20), l_shoulder=(-14, 10, 0), l_elbow=(92, 0, 20),
              spine1=(10, 0, 0), spine2=(4, 0, 0), chest=(2, 0, -4), pelvis=(4, 0, 3), neck=(-4, 0, 0),
              head=(-6, 0, 2))
    b.grips("fist", "fist")
    b.hands["l"].grip("fist", curl={k: 0.75 for k in FINGERS}) if b.hands else None
    b.hands["r"].grip("fist", curl={k: 0.75 for k in FINGERS}) if b.hands else None


def _run_back(b, phase=0.0):
    b.set(l_hip=(-30, 4, 2), l_knee=(26, 0, 0), l_ankle=(-30, 0, 0),
          r_hip=(40, 4, 2), r_knee=(60, 0, 0), r_ankle=(8, 0, 0),
          l_shoulder=(48, 16, 0), l_elbow=(70, 0, 10), r_shoulder=(-10, 14, 0), r_elbow=(84, 0, 10),
          spine1=(-6, 0, 0), spine2=(-4, 0, 0), chest=(-2, 0, 6), neck=(10, 0, 0), head=(6, 0, -6))
    b.grips("open-reach", "relaxed")


POSES = {
    "stand": _p(pelvis=(0, 4, 0), spine1=(2, -2, 0), chest=(-2, -2, 4), neck=(4, 0, 0), head=(-2, 0, 8),
                l_shoulder=(4, 8, 0), r_shoulder=(-3, 7, 0), l_elbow=(14, 0, 10), r_elbow=(8, 0, 10),
                l_hip=(8, 1, 8), r_hip=(-2, -3, 4), l_knee=(18, 0, 0), r_knee=(2, 0, 0), l_ankle=(-6, 0, 0),
                r_ankle=(2, 0, 0)),
    "at-attention": _p(chest=(-6, 0, 0), neck=(-2, 0, 0), head=(-6, 0, 0), l_shoulder=(2, 3, 0),
                       r_shoulder=(2, 3, 0), l_elbow=(4, 0, 0), r_elbow=(4, 0, 0), l_hip=(0, 0, 18),
                       r_hip=(0, 0, 18), l_wrist=(0, 0, 0), grips=("fist", "fist")),
    "walk": _walk,
    "run": _run,
    "run-backwards": _run_back,
    "sit-car-seat": _p(pelvis=(-24, 0, 0), spine1=(4, 0, 0), spine2=(2, 0, 0), chest=(6, 0, 0),
                       neck=(6, 0, 0), head=(-16, 0, 16), l_hip=(76, 7, 10), r_hip=(78, 7, 10),
                       l_knee=(66, 0, 0), r_knee=(74, 0, 0), l_ankle=(6, 0, 0), r_ankle=(2, 0, 0),
                       l_shoulder=(26, 12, 0), r_shoulder=(32, 10, 0), l_elbow=(52, 0, 30),
                       r_elbow=(44, 0, 30), l_wrist=(8, 0, 0), r_wrist=(8, 0, 0)),
    "lie-on-side": _p(roll=-90, pitch=0, yaw=60, l_hip=(28, 0, 0), r_hip=(42, 0, 0), l_knee=(46, 0, 0),
                      r_knee=(62, 0, 0), l_ankle=(-20, 0, 0), r_ankle=(-20, 0, 0), spine1=(8, 0, 0),
                      chest=(6, 0, 0), neck=(6, 8, 0), head=(4, 14, 0), r_shoulder=(20, 2, 0),
                      r_elbow=(28, 0, 20), l_shoulder=(86, 6, 0), l_elbow=(70, 0, 10), l_clav=(0, 10, 0)),
    "kneel": _p(r_hip=(90, 6, 4), r_knee=(92, 0, 0), r_ankle=(4, 0, 0), l_hip=(-6, 4, 2),
                l_knee=(98, 0, 0), l_ankle=(-30, 0, 0), spine1=(4, 0, 0), neck=(4, 0, 0),
                r_shoulder=(30, 4, 0), r_elbow=(60, 0, 20), l_shoulder=(4, 8, 0), l_elbow=(10, 0, 0)),
    "reach-forward": _p(spine1=(10, 0, 0), spine2=(6, 0, -6), chest=(4, 0, -6), neck=(-6, 0, 0),
                        head=(-8, 0, 0), r_shoulder=(84, 4, 0), r_elbow=(8, 0, -30), r_clav=(14, 4, 0),
                        l_shoulder=(-20, 14, 0), l_elbow=(24, 0, 0), l_hip=(-8, 2, 4), l_knee=(10, 0, 0),
                        l_ankle=(-24, 0, 0), r_hip=(26, 3, 4), r_knee=(22, 0, 0), r_ankle=(8, 0, 0),
                        grips=("relaxed", "open-reach")),
    "hands-flat-on-glass": _p(spine1=(4, 0, 0), chest=(2, 0, 0), neck=(-2, 0, 0), head=(-4, 0, 0),
                              l_shoulder=(70, 4, 0), r_shoulder=(70, 4, 0), l_elbow=(28, 0, -90),
                              r_elbow=(28, 0, -90), l_wrist=(-70, 6, 0), r_wrist=(-70, 6, 0),
                              l_hip=(2, 3, 4), r_hip=(-4, 3, 4), r_knee=(6, 0, 0),
                              grips=("flat-press", "flat-press")),
    "write-at-desk": _p(l_hip=(88, 6, 6), r_hip=(88, 6, 6), l_knee=(88, 0, 0), r_knee=(84, 0, 0),
                        l_ankle=(2, 0, 0), r_ankle=(2, 0, 0), spine1=(12, 0, 0), spine2=(8, 0, 0),
                        chest=(6, 0, -4), neck=(12, 0, 0), head=(16, 0, 6),
                        r_shoulder=(34, 14, 0), r_elbow=(96, 0, -70), r_wrist=(-18, 0, 0),
                        l_shoulder=(28, 18, 0), l_elbow=(100, 0, -84), l_wrist=(-6, 0, 0),
                        grips=("flat-press", "pen-grip")),
    "float-upright": _p(l_shoulder=(10, 34, 10), r_shoulder=(6, 30, 10), l_elbow=(38, 0, 40),
                        r_elbow=(46, 0, 40), l_wrist=(12, 0, 0), r_wrist=(16, 0, 0), l_hip=(14, 5, 6),
                        r_hip=(4, 4, 6), l_knee=(30, 0, 0), r_knee=(20, 0, 0), l_ankle=(-34, 0, 0),
                        r_ankle=(-30, 0, 0), neck=(6, 0, 0), head=(-10, 0, 4), spine1=(2, 0, 0),
                        grips=("relaxed", "relaxed")),
}
POSE_NAMES = list(POSES)
