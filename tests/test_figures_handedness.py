"""The figure kit's camera must not mirror: a figure facing the camera shows its LEFT side on
the viewer's right. Issue 1 pins the old mirrored camera with handed="legacy"."""
import numpy as np

from inkwell.draw import figures as fg


def _cheeks(handed):
    h = fg.Head.preset("alicia")
    cam = fg.Camera.orbit(h, azimuth=0, elevation=0, distance=1.2, focal=50,
                          frame=(0, 0, 100, 100), handed=handed)
    P = h.samples()
    c = (P.min(0) + P.max(0)) / 2
    left, right = cam.project(np.vstack([c + [0.08, 0, 0.05], c + [-0.08, 0, 0.05]]))
    return left[0], right[0]


def test_left_side_on_viewers_right():
    left_x, right_x = _cheeks("right")
    assert left_x > right_x


def test_legacy_camera_still_mirrors():
    left_x, right_x = _cheeks("legacy")
    assert left_x < right_x


def test_default_is_right_handed(monkeypatch):
    monkeypatch.delenv("INKWELL_FG_HANDEDNESS", raising=False)
    assert fg.Camera().handed == "right"


def test_mole_lands_on_her_left_cheek():
    h = fg.Head.preset("alicia")
    cam = fg.Camera.orbit(h, azimuth=-25, elevation=5, distance=1.0, focal=60,
                          frame=(0, 0, 60, 60), handed="right", fill=0.8)
    v = h.view(cam)
    marks = [l for l in v.contours() if getattr(l, "kind", "") == "mark"]
    assert marks, "the mole should be visible from her left front"
    x0, _, x1, _ = v.silhouette().bbox()
    mx = np.mean(np.vstack([np.asarray(m.pts) for m in marks])[:, 0])
    assert mx > (x0 + x1) / 2
