"""Step 4: carve the shape (visual hull).

Picture a block of clay. Every photo is a cookie cutter: whatever falls outside
the subject's outline is cut away. What survives every cut is the shape.

Instead of a yes/no per cell we keep a signed distance to the outline, which
gives smooth surfaces from a small grid.
"""
import cv2
import numpy as np
from skimage.measure import marching_cubes

from .camera import sample
from .errors import ReconstructionError


def signed_distance(mask: np.ndarray) -> np.ndarray:
    m = mask.astype(np.uint8)
    inside = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    return (inside - outside).astype(np.float32)


def _grid(lo, hi, n):
    step = float((hi - lo).max()) / n
    axes = [np.arange(a, b + step, step) for a, b in zip(lo, hi)]
    return step, axes


def _points(axes):
    return np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)


def _field(axes, cams, sdfs, ground_y=None, forgive=0):
    """Distance inside (+) or outside (-) the subject for every grid cell.

    `forgive` ignores that many disagreeing photos per cell. It is only for
    finding bad photos: it makes the shape too fat for the final carve.
    """
    pts = _points(axes)
    worst = np.full((len(pts), forgive + 1), np.inf, np.float32)
    for cam, sdf in zip(cams, sdfs):
        u, v, z = cam.project(pts)
        h, w = sdf.shape
        d = sample(sdf, u, v, cv2.BORDER_REPLICATE)
        d = d * z / cam.f  # pixels -> world units
        seen = (z > 1e-6) & (u >= 0) & (v >= 0) & (u <= w - 1) & (v <= h - 1)
        d = np.where(seen, d, np.inf).astype(np.float32)
        worst = np.sort(np.concatenate([worst, d[:, None]], 1), 1)[:, : forgive + 1]
    f = worst[:, -1]
    f[~np.isfinite(f)] = -1.0  # never seen well enough: not subject
    if ground_y is not None:
        f = np.minimum(f, pts[:, 1] - ground_y)
    return f.reshape([len(a) for a in axes])


def drop_outliers(cams, masks, half, ground_y=None):
    """Indices of photos to keep.

    One bad outline cuts away good clay. So carve once letting each cell ignore
    one photo, then ask every photo: how much of that shape do you deny? A photo
    that denies far more than its peers has a bad outline or camera.
    """
    keep = list(range(len(cams)))
    if len(cams) < 7:
        return keep  # too few to tell who is wrong
    sdfs = [signed_distance(m) for m in masks]
    _, axes = _grid(-np.asarray(half) * 1.35, np.asarray(half) * 1.35, 72)
    pts = _points(axes)
    while len(keep) > max(6, len(cams) * 3 // 4):
        f = _field(axes, [cams[i] for i in keep], [sdfs[i] for i in keep], ground_y, forgive=1).ravel()
        inside = pts[f > 0]
        if len(inside) < 30:
            break
        denied = []
        for i in keep:
            u, v, z = cams[i].project(inside)
            h, w = masks[i].shape
            seen = (z > 0) & (u >= 0) & (v >= 0) & (u < w) & (v < h)
            denied.append((sample(sdfs[i], u, v)[seen] < 0).mean() if seen.any() else 1.0)
        worst = int(np.argmax(denied))
        if denied[worst] < 0.10 + 2.5 * np.median(denied):
            break
        keep.pop(worst)
    return keep


def carve(cams, masks, half, ground_y=None, resolution=176):
    """Returns vertices and faces in world units."""
    sdfs = [signed_distance(m) for m in masks]
    lo, hi = -np.asarray(half) * 1.35, np.asarray(half) * 1.35
    for n in (64, resolution):
        step, axes = _grid(lo, hi, n)
        f = _field(axes, cams, sdfs, ground_y)
        inside = np.argwhere(f > (-step if n == 64 else 0))
        if len(inside) < 30:
            raise ReconstructionError(
                "The photos do not agree on one shape. Keep the subject still, and take each photo from the position shown."
            )
        if n == 64:
            base = np.array([a[0] for a in axes])
            lo, hi = base + (inside.min(0) - 2) * step, base + (inside.max(0) + 2) * step
    f = np.pad(f, 1, constant_values=-step)
    verts, faces, _, _ = marching_cubes(f, 0.0, spacing=(step,) * 3, gradient_direction="ascent")
    return verts + np.array([a[0] for a in axes]) - step, faces


def outline(cam, verts, faces, shape, scale=1.0) -> np.ndarray:
    """The model's outline as this camera sees it, `scale` times the photo's size."""
    u, v, _ = cam.project(verts)
    # Pixel centres: OpenCV draws pixel (0, 0) around the point (0, 0).
    tri = ((np.stack([u, v], 1).clip(-1e5, 1e5) * scale - 0.5) * 16).round().astype(np.int32)[faces]
    drawn = np.zeros(shape, np.uint8)
    # Half the triangles face away and cover the same area, so skip them.
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    turn = a[:, 0].astype(np.int64) * b[:, 1] - a[:, 1].astype(np.int64) * b[:, 0]
    for t in tri[turn > 0] if (turn > 0).sum() < (turn < 0).sum() else tri[turn < 0]:
        cv2.fillConvexPoly(drawn, t, 1, shift=4)
    return drawn > 0


def agreement(cams, masks, verts, faces) -> float:
    """Mean overlap (IoU) between each photo's outline and the finished model's."""
    scores = []
    for cam, mask in zip(cams, masks):
        s = 400 / max(mask.shape)
        small = cv2.resize(mask.astype(np.uint8), None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST).astype(bool)
        drawn = outline(cam, verts, faces, small.shape, s)
        scores.append((small & drawn).sum() / max((small | drawn).sum(), 1))
    return float(np.mean(scores))
