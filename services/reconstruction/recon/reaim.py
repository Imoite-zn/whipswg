"""Step 3b: re-aim the photos whose position is unsure.

A shape carved from the photos we trust is held up in front of each unsure
camera, and the camera is nudged until its photo's outline fits that shape.
"""
import cv2
import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation

from . import hull
from .camera import Camera

FITS = 0.02  # share of the outline that may stick out of the trusted shape
SPILL = 0.2


def reaim(cams, masks, trusted, half, ground_y, side=200):
    """Returns (cameras, indices worth keeping)."""
    trusted = list(trusted)
    unsure = [i for i in range(len(cams)) if i not in trusted]
    if not unsure or len(trusted) < 8:
        return cams, list(range(len(cams)))
    verts, faces = hull.carve([cams[i] for i in trusted], [masks[i] for i in trusted], half, ground_y, 72)
    cams, keep = list(cams), list(trusted)
    for i in unsure:
        s = side / max(masks[i].shape)
        small = cv2.resize(masks[i].astype(np.uint8), None, fx=s, fy=s, interpolation=cv2.INTER_AREA) > 0
        c0 = cams[i]
        reach = np.linalg.norm(c0.center)

        def moved(d):
            """Turn by d[:3] (degrees), and slide by d[3:] (percent of the distance)."""
            turn = Rotation.from_rotvec(np.radians(d[:3])).as_matrix()
            return Camera(c0.f, c0.cx, c0.cy, turn @ c0.R, turn @ (c0.t - c0.R @ (d[3:] / 100 * reach)), c0.k1)

        def misfit(d):
            drawn = hull.outline(moved(d), verts, faces, small.shape, s)
            gap, spill = (small & ~drawn).sum(), (drawn & ~small).sum()
            # The trusted shape is a little too big, never too small. So a gap
            # is a clear error, and a spill only a hint.
            return gap / small.sum(), (gap + SPILL * spill) / small.sum() + 1e-4 * (d @ d)

        if misfit(np.zeros(6))[0] < FITS:
            keep.append(i)
            continue

        best = minimize(lambda d: misfit(d)[1], np.zeros(6), method="Powell", options={"maxfev": 700, "xtol": 0.02, "ftol": 1e-4},
                        bounds=[(-8, 8)] * 6)
        cams[i] = moved(best.x)
        if misfit(best.x)[0] < 1.5 * FITS:
            keep.append(i)
    return cams, sorted(keep)
