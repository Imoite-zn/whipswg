"""A tiny photo studio: ray-traced photos of a known shape.

Because we know the true shape, we can measure how wrong a reconstruction is.
The scene copies what makes cars hard: glossy paint that reflects a patterned
surrounding, standing on speckled ground.
"""
import io

import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import gaussian_filter

from recon.camera import look_at
from recon.slots import SLOTS

_rng = np.random.default_rng(7)
_noise = sum(a * (lambda n: (n - n.mean()) / n.std())(gaussian_filter(_rng.normal(size=(2048, 2048, 3)), (s, s, 0), mode="wrap"))
             for s, a in ((1.2, 22), (4, 22), (14, 18)))


def _tex(a, b, scale):
    i, j = (a * scale).astype(int) % 2048, (b * scale).astype(int) % 2048
    return _noise[i, j]


def coupe() -> trimesh.Trimesh:
    """A simple 4.5 m coupe: long bonnet, cabin towards the rear, wheels."""
    side = np.array([[-2.25, .25], [2.2, .25], [2.25, .55], [2.1, .75], [.9, .92], [.2, 1.3],
                     [-.9, 1.32], [-1.7, 1.02], [-2.2, .98], [-2.25, .6]])
    from shapely.geometry import Polygon

    body = trimesh.creation.extrude_polygon(Polygon(side), 1.76)
    body.apply_translation([0, 0, -.88])
    body = body.subdivide_to_size(0.12)
    y = body.vertices[:, 1]  # the cabin leans inwards
    body.vertices[:, 2] *= np.where(y > .9, 1 - (y - .9) * .65, 1)
    parts = [body]
    for x in (-1.4, 1.4):
        for z in (-.8, .8):
            w = trimesh.creation.cylinder(radius=.33, height=.22, sections=40)
            w.apply_translation([x, .33, z])
            parts.append(w)
    car = trimesh.util.concatenate(parts)
    car.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [0, 1, 0]))  # nose to +Z
    return car


def _shade(d, p, hit, n, base, gloss, walls=False):
    """Colour for each ray. `walls` puts the car in a yard with 5 m walls; without
    them the backdrop is endlessly far away, which is harder than real life."""
    col = np.zeros((len(d), 3))
    sky = 150 + 60 * np.clip(d[:, 1:2], 0, 1) + _tex(np.arctan2(d[:, 0], d[:, 2]) + 4, d[:, 1] + 2, 330)
    col[:] = sky
    down = d[:, 1] < -1e-4
    t = np.where(down, -p[1] / np.where(down, d[:, 1], -1), 0)
    g = p + d * t[:, None]
    ground = down & (np.abs(g[:, [0, 2]]).max(1) < 14)
    col[ground] = 105 + _tex(g[ground, 0] + 20, g[ground, 2] + 20, 60)
    if walls:
        away = [np.where(np.abs(d[:, k]) > 1e-6, (np.sign(d[:, k]) * size - p[k]) / np.where(np.abs(d[:, k]) > 1e-6, d[:, k], 1), np.inf)
                for k, size in ((0, 13), (2, 11))]
        w = p + d * np.minimum(*away)[:, None]
        wall = (w[:, 1] > 0) & (w[:, 1] < 5)
        along = np.where(away[0] < away[1], w[:, 2], w[:, 0] + 37) + 40
        # Each wall gets its own strip of noise: twin walls would fool the solver.
        which = np.where(away[0] < away[1], np.where(d[:, 0] > 0, 0, 1), np.where(d[:, 2] > 0, 2, 3))
        col[wall] = 125 + _tex(along[wall], w[wall, 1] + 6 * which[wall], 45)
    if hit.any():
        r = d[hit] - 2 * (d[hit] * n).sum(1, keepdims=True) * n
        refl = 150 + 60 * np.clip(r[:, 1:2], 0, 1) + _tex(np.arctan2(r[:, 0], r[:, 2]) + 4, r[:, 1] + 2, 330)
        light = .45 + .55 * np.clip(n @ np.array([.4, .8, .45]), 0, 1)
        col[hit] = (1 - gloss) * base * light[:, None] + gloss * refl
    return col.clip(0, 255)


def shoot(mesh, eye, target, base=(190, 30, 35), gloss=.3, size=(960, 720), f35=26.0, walls=False):
    """Returns (rgb, true mask) as seen by a phone at `eye`."""
    w, h = size
    f = f35 / 43.27 * np.hypot(w, h)
    cam = look_at(eye, target, f, w / 2, h / 2)
    u, v = np.meshgrid(np.arange(w) + .5, np.arange(h) + .5)
    d = np.stack([(u - w / 2) / f, (v - h / 2) / f, np.ones_like(u)], -1).reshape(-1, 3) @ cam.R
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    tri = mesh.ray.intersects_first(np.tile(np.asarray(eye, float), (len(d), 1)), d)
    hit = tri >= 0
    n = mesh.face_normals[tri[hit]]
    n = np.where((n * d[hit]).sum(1, keepdims=True) > 0, -n, n)
    rgb = _shade(d, np.asarray(eye, float), hit, n, np.asarray(base, float), gloss, walls)
    return rgb.reshape(h, w, 3).astype(np.uint8), hit.reshape(h, w)


def orbit(mesh, az, el, dist, rng=None, **kw):
    """A photo from a direction in degrees. `rng` adds human wobble."""
    c = mesh.bounds.mean(0)
    if rng is not None:
        az, el, dist = az + rng.normal(0, 6), el + rng.normal(0, 3), dist * rng.uniform(.92, 1.08)
        c = c + rng.normal(0, .02 * mesh.scale, 3)
    a, e = np.radians(az), np.radians(el)
    eye = mesh.bounds.mean(0) + dist * np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)])
    return shoot(mesh, eye, c, **kw)


def guided_set(mesh, dist, slots=tuple(SLOTS), seed=0, **kw):
    rng = np.random.default_rng(seed)
    return [(s, *orbit(mesh, *SLOTS[s], dist, rng, **kw)) for s in slots]


def jpeg(rgb, f35=26) -> bytes:
    img, buf = Image.fromarray(rgb), io.BytesIO()
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0xA405] = int(f35)
    img.save(buf, "JPEG", quality=92, exif=exif)
    return buf.getvalue()


def _visible(mesh, n):
    """Surface points a person walking round could see (no wheel wells etc.).

    The lowest 7% is left out: from standing height the space under a car is
    hidden, so no outline can carve it away.
    """
    pts, tri = trimesh.sample.sample_surface(mesh, n, seed=0)
    seen, c, r = np.zeros(n, bool), mesh.bounds.mean(0), 3 * mesh.scale
    for el in (8, 40, 85):
        for az in range(0, 360, 30):
            a, e = np.radians(az), np.radians(el)
            d = c + r * np.array([np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e)]) - pts
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            seen |= ~mesh.ray.intersects_any(pts + d * 1e-3 * mesh.scale, d)
    return pts[seen & (pts[:, 1] > mesh.bounds[0][1] + 0.07 * max(mesh.extents))]


def shape_error(truth, result, n=20000):
    """How far apart two shapes are, as a share of the true length.

    Returns (mean gap, gap that 95% of points beat).
    """
    from scipy.spatial import cKDTree

    a, b = _visible(truth, n), _visible(result, n)
    d = np.concatenate([cKDTree(a).query(b)[0], cKDTree(b).query(a)[0]]) / max(truth.extents)
    return float(d.mean()), float(np.percentile(d, 95))
