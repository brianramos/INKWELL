"""The hand model: turns a geometric path into a timed, pressured, trembling pen
performance (dense samples), then into a compact set of NIB keyframes.
OWNER: Team F.

Physics of the hand that it models:
  * speed from curvature by the **2/3 power law** (v = K * kappa^(-1/3)), capped
    by the artist's cruise speed and by finite acceleration (minimum-jerk-like
    smooth speed-up and slow-down; the pen stalls at corners, which is where
    real lines get their little blobs);
  * **pressure** as attack / sustain / release over arc length, heavier on
    pulled strokes (toward the body) and on slow ones, with slow 1/f drift;
  * **tremor** (physiological 8-12 Hz, 10-40 um) and slow hand **wobble**,
    perpendicular to the path. Ruler and ellipse-guide modes suppress the
    perpendicular component: the pen rides the guide edge;
  * **flicks**: tapered ends keep moving while the pen lifts, so the line
    **overshoots** a little; optional entry **hooks**;
  * handedness (azimuth), tilt drift, and **fatigue** (tremor and slowness grow
    with the session clock).

    h = Hand(style="crisp")
    S = h.perform(path_pts, F=0.7, taper=(True, True))   # (N, 6) t x y F tilt az
    keys = h.keys(S)                                      # list of dict keyframes
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from . import geom

# columns of dense performance samples
T, X, Y, F, TILT, AZ = range(6)


def _hash01(*a) -> float:
    """Deterministic hash of ints/floats -> [0, 1)."""
    h = 1469598103934665603
    for v in a:
        h ^= int(v * 1000003) & 0xFFFFFFFFFFFF if isinstance(v, float) else int(v) & 0xFFFFFFFFFFFF
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        h ^= h >> 29
    return (h & 0xFFFFFFFFFFFF) / float(1 << 48)


@dataclass
class Hand:
    """Per-artist hand settings. All lengths mm, speeds mm/s, forces N, angles deg."""
    name: str = "inker"
    handed: str = "right"          # right | left
    tilt: float = 38.0             # pen axis from vertical
    az: float | None = None        # desk azimuth; default 30 (right) / 150 (left)
    speed: float = 85.0            # cruise speed on gentle curves
    accel: float = 2200.0          # max tangential acceleration
    v_min: float = 6.0             # speed floor at sharp corners
    curve_radius: float = 7.0      # radius above which the hand reaches cruise speed
    pressure: float = 0.55         # default peak force
    pressure_var: float = 0.07     # slow pressure drift (fraction)
    pull_bias: float = 0.22        # extra force on strokes pulled toward the body
    attack: float = 1.2            # mm of pressure build-up on tapered starts
    release: float = 2.6           # mm of pressure release on tapered ends
    tremor: float = 0.014          # mm, physiological tremor amplitude
    tremor_hz: float = 10.0
    wobble: float = 0.05           # mm, slow hand drift on long free lines
    overshoot: float = 0.5         # mm of travel past a flicked end while lifting
    hook: float = 0.0              # 0..1 chance/size of entry hooks
    fatigue: float = 0.0           # tremor grows by (1+fatigue) per 10 minutes of session
    travel_speed: float = 260.0    # pen-up travel between strokes
    key_dt: float = 0.022          # target keyframe spacing (s)
    seed: int = 1
    providence: object = None

    def __post_init__(self):
        if self.az is None:
            self.az = 30.0 if self.handed == "right" else 150.0

    def but(self, **kw) -> "Hand":
        """Copy with some settings changed: hand.but(tremor=0.03)."""
        return replace(self, **kw)

    @property
    def pull_dir(self):
        # strokes pulled toward the body: down and toward the hand's side
        a = math.radians(115.0 if self.handed == "right" else 65.0)
        return np.array([math.cos(a), math.sin(a)])

    # ------------------------------------------------------------ perform
    def perform(self, path, F=None, taper=(True, True), mode="free", speed=None,
                F_profile=None, t0_session=0.0, sid=0, start_speed=None, end_speed=None,
                tilt=None, az=None, overshoot=None, hook=None, dwell=0.0) -> np.ndarray:
        """Dense samples (N, 6): t, x, y, F, tilt, az for one pen-down stroke.

        path       polyline (mm). It is resampled; give dense points for curves.
        F          peak force (N). Default: hand.pressure.
        taper      (start, end) booleans or floats 0..1: how much each end tapers.
                   1 = flicked hairline end, 0 = blunt (pen set down / stopped).
        mode       'free' | 'ruler' | 'guide' (ruler and ellipse guides: no
                   perpendicular tremor or wobble).
        speed      cruise speed override (mm/s).
        F_profile  callable u -> factor (u = normalised arc length) or list of
                   (u, factor) points, multiplied into the pressure.
        dwell      seconds the pen rests at the start before moving (dots, blobs).
        """
        from ..providence import resolve
        seed = self.seed if self.providence == "fixed" else resolve(self.providence).seed(self.seed, "hand")
        rng = np.random.default_rng((seed * 7919 + sid * 104729) & 0x7FFFFFFF)
        P = geom.resample(path, 0.2)
        if len(P) < 2:
            P = np.vstack([P, P + [0.05, 0]])
        tin, tout = (float(taper[0]), float(taper[1])) if isinstance(taper, (tuple, list)) \
            else (float(taper), float(taper))
        Fp = float(self.pressure if F is None else F)
        vc = float(speed or self.speed)
        guided = mode in ("ruler", "guide")
        L0 = geom.length(P)

        # ---- overshoot past flicked ends, entry hook ------------------------
        osh = self.overshoot if overshoot is None else overshoot
        if tout > 0.3 and osh > 0 and L0 > 1.0 and not guided:
            d = P[-1] - P[-min(len(P), 6)]
            d /= max(np.hypot(*d), 1e-9)
            ext = osh * tout * min(1.0, vc / 80.0) * (0.6 + 0.8 * rng.random())
            if ext > 0.05:
                P = np.vstack([P, P[-1] + d * np.linspace(0.2, ext, max(2, int(ext / 0.2)))[:, None]])
        hk = self.hook if hook is None else hook
        if hk > 0 and not guided and tin > 0.3 and rng.random() < hk and L0 > 3:
            d = P[min(len(P) - 1, 5)] - P[0]
            d /= max(np.hypot(*d), 1e-9)
            n = np.array([-d[1], d[0]]) * (1 if rng.random() < 0.5 else -1)
            hl = 0.25 + 0.5 * hk * rng.random()
            hook_pts = P[0] - d * hl * 0.4 + n * hl * np.linspace(1, 0, 4)[:, None] ** 2 * 0.8
            P = np.vstack([hook_pts[:-1], P])
        P = geom.resample(P, 0.2)
        s = geom.cumlen(P)
        L = max(s[-1], 1e-6)
        n = len(P)

        # ---- curvature -> speed (2/3 power law), acceleration limits ---------
        tang = np.gradient(P, axis=0)
        ang = np.unwrap(np.arctan2(tang[:, 1], tang[:, 0]))
        ds = np.maximum(np.gradient(s), 1e-6)
        kappa = np.abs(np.gradient(ang)) / ds
        k_ref = 1.0 / max(self.curve_radius, 0.1)
        v = vc * np.minimum(1.0, (k_ref / np.maximum(kappa, 1e-6)) ** (1.0 / 3.0))
        if guided:
            v = np.full(n, vc * 0.85)
        v = np.maximum(v, self.v_min)
        v0 = vc * (0.45 * tin + 0.10 * (1 - tin)) if start_speed is None else start_speed
        v1 = vc * (0.75 * tout + 0.08 * (1 - tout)) if end_speed is None else end_speed
        a = self.accel
        v[0] = min(v[0], max(v0, 1.0))
        for i in range(1, n):                                   # forward: speed up
            v[i] = min(v[i], math.sqrt(v[i - 1] ** 2 + 2 * a * (s[i] - s[i - 1])))
        v[-1] = min(v[-1], max(v1, 1.0))
        for i in range(n - 2, -1, -1):                          # backward: slow down
            v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * a * (s[i + 1] - s[i])))
        k = 5                                                    # jerk smoothing (~1 mm)
        w = np.exp(-0.5 * (np.arange(-2 * k, 2 * k + 1) / k) ** 2)
        v = np.convolve(np.pad(v, 2 * k, mode="edge"), w / w.sum(), mode="valid")
        fat = 1.0 + self.fatigue * t0_session / 600.0
        v = np.maximum(v / (1.0 + 0.15 * (fat - 1.0)), 0.5)
        dt = np.diff(s) / (0.5 * (v[1:] + v[:-1]))
        t = np.concatenate([[0.0], np.cumsum(dt)]) + dwell

        # ---- pressure ------------------------------------------------------
        u = s / L
        att = max(self.attack * (0.5 + 0.5 * tin), 0.15)
        rel = max(self.release * (0.4 + 0.6 * tout), 0.15)
        att, rel = min(att, 0.45 * L), min(rel, 0.55 * L)
        e_in = np.clip(s / att, 0, 1)
        e_out = np.clip((L - s) / rel, 0, 1)
        e_in = e_in * e_in * (3 - 2 * e_in)
        e_out = e_out * e_out * (3 - 2 * e_out)
        floor_in = 0.04 + 0.86 * (1 - tin)
        floor_out = 0.02 + 0.80 * (1 - tout)
        env = (floor_in + (1 - floor_in) * e_in) * (floor_out + (1 - floor_out) * e_out)
        ph = rng.random(3) * math.tau
        drift = 1.0 + self.pressure_var * (0.6 * np.sin(math.tau * 0.7 * t + ph[0])
                                           + 0.4 * np.sin(math.tau * 1.9 * t + ph[1]))
        dirv = tang / np.maximum(np.hypot(tang[:, 0], tang[:, 1])[:, None], 1e-9)
        pull = dirv @ self.pull_dir
        pull = np.convolve(np.pad(pull, 2 * k, mode="edge"), w / w.sum(), mode="valid")
        dirf = 1.0 + (0.0 if guided else self.pull_bias) * np.clip(pull, -1, 1)
        spf = np.clip((v / vc) ** -0.12, 0.85, 1.25)
        Fs = Fp * env * drift * dirf * spf
        if F_profile is not None:
            if callable(F_profile):
                Fs = Fs * np.asarray(F_profile(u), float)
            else:
                prof = np.asarray(F_profile, float).reshape(-1, 2)
                Fs = Fs * np.interp(u, prof[:, 0], prof[:, 1])
        Fs = np.maximum(Fs, 0.0)

        # ---- tremor and wobble ----------------------------------------------
        nrm = np.column_stack([-dirv[:, 1], dirv[:, 0]])
        A = self.tremor * fat
        f0 = self.tremor_hz
        trem = np.zeros(n)
        along = np.zeros(n)
        for j, (fr, wt) in enumerate(((0.83, 0.35), (1.0, 0.5), (1.17, 0.35), (1.45, 0.2))):
            p1, p2 = rng.random(2) * math.tau
            trem += wt * np.sin(math.tau * f0 * fr * t + p1)
            along += 0.5 * wt * np.sin(math.tau * f0 * fr * 1.07 * t + p2)
        trem *= A / 0.8
        along *= A / 0.8
        if not guided and self.wobble > 0:
            p1, p2 = rng.random(2) * math.tau
            amp = self.wobble * min(1.0, L / 40.0)
            wob = amp * (0.7 * np.sin(math.tau * 1.3 * t + p1) + 0.3 * np.sin(math.tau * 2.9 * t + p2))
            wob -= np.linspace(wob[0], wob[-1], n)              # endpoints stay put
            trem = trem + wob
        if guided:
            trem *= 0.08
        P = P + nrm * trem[:, None] + dirv * along[:, None]

        tl = (self.tilt if tilt is None else tilt) + 1.5 * np.sin(math.tau * 0.3 * t + ph[2])
        azv = np.full(n, self.az if az is None else az)
        S = np.column_stack([t, P[:, 0], P[:, 1], Fs, tl, azv])
        if dwell > 0:
            S = np.vstack([np.r_[0.0, P[0], Fs[0], tl[0], azv[0]], S])
        return S

    # ------------------------------------------------------------ keys
    def keys(self, S: np.ndarray, tol=0.012, ftol=0.03, max_gap_mm=2.5):
        """Pick the fewest keyframes that reproduce the dense samples.

        Starts from keys every `key_dt` seconds (enough to carry 10 Hz tremor)
        and refines where the chord deviates by more than `tol` mm or the force
        by more than `ftol` N, or where keys are further apart than max_gap_mm."""
        n = len(S)
        if n <= 2:
            return S.copy()
        t = S[:, T]
        sel = set(np.searchsorted(t, np.arange(0.0, t[-1], self.key_dt)).tolist())
        sel |= {0, n - 1}
        idx = sorted(i for i in sel if 0 <= i < n)
        for _ in range(4):
            new = []
            for a, b in zip(idx[:-1], idx[1:]):
                if b - a < 2:
                    continue
                seg = S[a:b + 1]
                p0, p1 = seg[0, 1:3], seg[-1, 1:3]
                d = p1 - p0
                L = math.hypot(*d)
                if L > 1e-9:
                    dev = np.abs((seg[:, 1] - p0[0]) * d[1] - (seg[:, 2] - p0[1]) * d[0]) / L
                else:
                    dev = np.hypot(seg[:, 1] - p0[0], seg[:, 2] - p0[1])
                fl = seg[0, F] + (seg[-1, F] - seg[0, F]) * np.linspace(0, 1, len(seg))
                fdev = np.abs(seg[:, F] - fl)
                if dev.max() > tol or fdev.max() > ftol or L > max_gap_mm:
                    new.append(a + int(np.argmax(dev + fdev * (tol / ftol))) if dev.max() > tol
                               or fdev.max() > ftol else (a + b) // 2)
            if not new:
                break
            idx = sorted(set(idx) | set(i for i in new if 0 < i < n - 1))
        K = S[idx].copy()
        K[:, T] -= K[0, T]
        # strictly increasing times at 0.1 ms resolution
        K[:, T] = np.round(K[:, T], 4)
        keep = np.concatenate([[True], np.diff(K[:, T]) > 0])
        K = K[keep]
        if len(K) < 2:
            K = np.vstack([K, K[-1] + [0.01, 0.01, 0, 0, 0, 0]])
        return K


# --------------------------------------------------------------- styles
STYLES = {
    # confident professional inker: fast, light tremor, flicked hatching
    "crisp": Hand(name="crisp"),
    # slower, heavier, a bit shaky: indie / raw
    "raw": Hand(name="raw", speed=55, tremor=0.03, wobble=0.12, pressure=0.65, hook=0.25,
                overshoot=0.8, pressure_var=0.12),
    # fast brush-like confidence, big pressure swings
    "bold": Hand(name="bold", speed=110, accel=3000, pressure=0.8, pull_bias=0.35,
                 attack=1.6, release=4.0, overshoot=0.9, tremor=0.010),
    # meticulous technical-pen hand: steady, slow, near-constant pressure
    "technical": Hand(name="technical", speed=45, tremor=0.008, wobble=0.02, pressure=0.5,
                      pressure_var=0.03, pull_bias=0.05, overshoot=0.15, attack=0.4, release=0.5),
    # lettering hand: medium speed, low tremor, small overshoot
    "letterer": Hand(name="letterer", speed=40, accel=1500, tremor=0.007, wobble=0.015,
                     pressure=0.45, pressure_var=0.04, pull_bias=0.08, overshoot=0.05,
                     attack=0.25, release=0.35, curve_radius=2.0, key_dt=0.03),
}


def style(name_or_hand=None, **kw) -> Hand:
    """STYLES lookup (or pass a Hand through), with overrides."""
    if isinstance(name_or_hand, Hand):
        h = name_or_hand
    else:
        h = STYLES[name_or_hand or "crisp"]
    return h.but(**kw) if kw else h
