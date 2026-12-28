"""Step 3, few photos: work out where the phone was from the guided positions.

Each guided photo has a rough known direction ("front left"). We start from a
stand-in shape: a plain box for a part, a low body with a narrower cabin on top
for a car. Its size and the cameras are nudged until the stand-in, seen from
every camera, fills the same rectangle as the subject does in the photo.

The cabin matters. From the front, a car's roof is far behind its bumper. A
single box puts them level, reads the car as too low, and makes it too wide.
"""
import numpy as np
from scipy.optimize import least_squares

from .camera import Camera, look_at
from .errors import ReconstructionError
from .slots import SLOTS

AZ_SIGMA, EL_SIGMA = np.radians(8), np.radians(6)  # how far people stray
BOX_START = {"car": (0.42, 0.33, 1.0), "part": (1.0, 0.35, 0.35)}  # x, y, z


def _box(x, y0, y1, z0, z1):
    return [[a, b, c] for a in (-x, x) for b in (y0, y1) for c in (z0, z1)]


STAND_IN = {  # in units of the full width, height and length
    "part": np.array(_box(.5, -.5, .5, -.5, .5)),
    "car": np.array(_box(.5, -.4, .1, -.48, .48) + _box(.44, -.5, .1, -.4, .4) + _box(.36, .1, .5, -.28, .06)),
}


def _camera(photo, az, el, dist, tx, ty) -> Camera:
    """Camera on a sphere round the origin. tx, ty slide the subject in frame."""
    eye = dist * np.array([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)])
    w, h = photo.size
    cam = look_at(eye, np.zeros(3), photo.focal_px, w / 2, h / 2)
    # Turning the phone slightly: rotate so the subject sits off centre.
    a, b = np.arctan(tx), np.arctan(ty)
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), np.sin(b)], [0, -np.sin(b), np.cos(b)]])
    R = rx @ ry @ cam.R
    return Camera(cam.f, cam.cx, cam.cy, R, -R @ eye)


def solve(photos, masks, kind: str, true=None):
    """Returns the cameras and the half-size of the stand-in shape.

    `true` is the car's real width, height and length, if known. The stand-in
    then has the right proportions from the start and only the cameras move.
    """
    if any(p.slot not in SLOTS for p in photos):
        raise ReconstructionError("Guided photos need a position such as front or left.")
    if len({round(SLOTS[p.slot][0] / 45) for p in photos}) < 4:
        raise ReconstructionError("Take guided photos from at least 4 different sides, such as front, rear, left and right.")
    rects, priors = [], []
    for p, m in zip(photos, masks):
        xs, ys = np.flatnonzero(m.any(0)), np.flatnonzero(m.any(1))
        rects.append((xs[0], xs[-1] + 1, ys[0], ys[-1] + 1))
        priors.append(np.radians(SLOTS[p.slot]))
    rects, priors = np.array(rects, float), np.array(priors)
    scale = np.array([max(r[1] - r[0], r[3] - r[2]) for r in rects])
    points = STAND_IN[kind]
    start = np.array(BOX_START[kind]) if true is None else np.array(true) / true[2]

    def unpack(v):
        if true is not None:
            return start, v[2:].reshape(-1, 5)
        box = start * np.exp(v[:2].tolist() + [0.0]) if kind == "car" else start * np.exp([0.0, *v[:2]])
        return box, v[2:].reshape(-1, 5)

    def cams(per):
        return [_camera(p, priors[i][0] + a[0], priors[i][1] + a[1], np.exp(a[2]), a[3], a[4])
                for i, (p, a) in enumerate(zip(photos, per))]

    def rect_error(v):
        box, per = unpack(v)
        rows = []
        for i, cam in enumerate(cams(per)):
            u, w, _ = cam.project(points * box)
            rows.append((np.array([u.min(), u.max(), w.min(), w.max()]) - rects[i]) / scale[i])
        return np.array(rows)

    def residual(v):
        _, per = unpack(v)
        prior = np.concatenate([per[:, 0] / AZ_SIGMA, per[:, 1] / EL_SIGMA, v[:2] / 0.35]) * 0.02
        return np.concatenate([rect_error(v).ravel(), prior])

    v0 = [0.0, 0.0]
    for i, p in enumerate(photos):
        cx, cy = (rects[i][0] + rects[i][1]) / 2, (rects[i][2] + rects[i][3]) / 2
        w, h = p.size
        v0 += [0, 0, np.log(max(p.focal_px / scale[i], 1.2)), (cx - w / 2) / p.focal_px, (cy - h / 2) / p.focal_px]
    fit = least_squares(residual, v0, loss="soft_l1", f_scale=0.05, max_nfev=60)
    box, per = unpack(fit.x)
    return cams(per), box / 2
