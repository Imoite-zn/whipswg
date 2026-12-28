"""Step 5: tidy the shape and colour it from the photos."""
import cv2
import numpy as np
import trimesh

from .camera import sample
from .errors import ReconstructionError

MAX_FACES = 120_000


def tidy(verts, faces) -> trimesh.Trimesh:
    mesh = trimesh.Trimesh(verts, faces, process=True)
    parts = mesh.split(only_watertight=False)
    if len(parts) == 0:
        raise ReconstructionError("No solid shape was found in the photos.")
    mesh = max(parts, key=lambda m: len(m.faces))
    trimesh.smoothing.filter_taubin(mesh, lamb=0.5, nu=0.53, iterations=12)
    if len(mesh.faces) > MAX_FACES:
        mesh = mesh.simplify_quadric_decimation(face_count=MAX_FACES)
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def colour(mesh, cams, photos, masks):
    """Give each vertex the average of the 3 photos that see it best.

    A photo counts only if it faces the surface, nothing blocks the view and
    the pixel is on the subject.
    """
    v, n = mesh.vertices, mesh.vertex_normals
    eps = mesh.scale * 2e-3
    weights, colours = [], []
    for cam, photo, mask in zip(cams, photos, masks):
        to_cam = cam.center - v
        dist = np.linalg.norm(to_cam, axis=1)
        d = to_cam / dist[:, None]
        w = np.clip((n * d).sum(1), 0, None) ** 2
        cand = np.flatnonzero(w > 0.02)
        blocked = mesh.ray.intersects_any(v[cand] + n[cand] * eps, d[cand])
        w[cand[blocked]] = 0
        w[(n * d).sum(1) <= 0.14] = 0
        x, y, _ = cam.project(v)
        rgb = sample(photo.rgb, x, y)
        on = sample(cv2.erode(mask.astype(np.uint8), np.ones((5, 5))), x, y)
        weights.append(w * (on > 0))
        colours.append(rgb)
    weights, colours = np.stack(weights, 1), np.stack(colours, 1).astype(np.float32)
    k = min(3, weights.shape[1])
    best = np.argsort(-weights, 1)[:, :k]
    w = np.take_along_axis(weights, best, 1)
    c = np.take_along_axis(colours, best[:, :, None], 1)
    total = w.sum(1)
    seen = total > 1e-4
    out = np.full((len(v), 3), 90.0, np.float32)
    out[seen] = (c[seen] * w[seen, :, None]).sum(1) / total[seen, None]
    # Unseen spots (the underside, mostly) take the colour of their neighbours.
    if seen.any() and not seen.all():
        from scipy.spatial import cKDTree

        out[~seen] = out[seen][cKDTree(v[seen]).query(v[~seen])[1]]
    rgba = np.concatenate([out.clip(0, 255), np.full((len(v), 1), 255)], 1).astype(np.uint8)
    mesh.visual = trimesh.visual.ColorVisuals(mesh, vertex_colors=rgba)
    return float(seen.mean())


def to_metres(mesh, length_m, front_known, kind):
    """Final frame: metres, y up, +Z front, resting on y = 0, centred."""
    if kind == "car":
        # A car is longest from nose to tail. The "front" photo is only roughly
        # in front, so it decides which end is the nose, not the exact angle.
        long = np.linalg.svd(mesh.vertices[:, [0, 2]] - mesh.vertices[:, [0, 2]].mean(0), full_matrices=False)[2][0]
        long = long if long[1] >= 0 else -long
        turn = np.arctan2(long[0], long[1])
        if not front_known or abs(turn) < np.radians(25):
            mesh.apply_transform(trimesh.transformations.rotation_matrix(-turn, [0, 1, 0]))
    ext = mesh.extents
    mesh.apply_scale(length_m / max(ext[0], ext[2]))
    lo, hi = mesh.bounds
    mesh.apply_translation([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])


SPARE = 1.03  # leave a little to stretch back, so the cut is not a hard edge at the true size
# How tall for its length a scan may look, against the real car, before we think
# it is another car. Right cars measured 0.94 to 1.11 in our tests, and a coupe
# entered as a large SUV 0.83 to 0.89.
LOOKS_RIGHT = (0.9, 1.18)


def looks_like(height, length, true) -> bool:
    return LOOKS_RIGHT[0] <= height / length / (true[1] / true[2]) <= LOOKS_RIGHT[1]


def body_size(mesh):
    """Width, height and length of a car resting on y = 0, nose to +Z.

    Mirrors sit above half the height. Makers leave them out of the width.
    """
    ext = mesh.extents
    low = mesh.vertices[mesh.vertices[:, 1] < ext[1] / 2]
    return np.array([np.ptp(low[:, 0]) if len(low) else ext[0], ext[1], ext[2]])


def trim(mesh, half):
    """Cuts off whatever sticks out of a box round the origin."""
    mesh.vertices = np.clip(mesh.vertices, -half * SPARE, half * SPARE)


def correct_size(mesh, true):
    """Gives a car in its final frame its true width, height and length.

    An outline can leave too much clay standing, never too little. So first cut
    off what sticks out of the real car, and only then stretch the rest. Only
    stretching gives the right size but squeezes the good parts too.
    """
    w, h, length = true
    mesh.apply_scale(length / mesh.extents[2])
    mesh.vertices = np.clip(mesh.vertices, [-w / 2 * SPARE, 0, -length], [w / 2 * SPARE, h * SPARE, length])
    mesh.apply_scale(np.array(true) / body_size(mesh))
    lo, hi = mesh.bounds
    mesh.apply_translation([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])
