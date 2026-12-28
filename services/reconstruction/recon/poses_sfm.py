"""Step 3, many photos: recover the phone positions with COLMAP.

COLMAP matches texture between photos. Paint and glass show reflections, which
move as you walk and lead it astray (up to 5 degrees out in our tests). So the
subject is hidden from it, and the ground and the background do the work. That
is why the subject must stay still while the person walks round it.
"""
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .camera import UP, Camera
from .slots import SLOTS


def _quiet(pycolmap):
    pycolmap.logging.minloglevel = 2


NEIGHBOURS = 9
MAX_SPOTS = 2500  # per photo
# How many shared spots two photos need before we believe they show the same
# ground. Tried in this order until the result passes the pipeline's own check.
STRICTNESS = {"video": (50, 80, 30), "photos": (15, 50, 30)}


def _match(pycolmap, db, count, in_order, strictness, root):
    rules = pycolmap.TwoViewGeometryOptions()
    rules.min_num_inliers = strictness
    if not in_order:
        return pycolmap.match_exhaustive(db, verification_options=rules)
    # Video frames are in order, so compare neighbours only, and the end of the
    # walk with its start. It is faster, and two places that look alike (paving,
    # twin garage doors) on opposite sides cannot be taken for one.
    pairs = {tuple(sorted((a, (a + d) % count))) for a in range(count) for d in range(1, NEIGHBOURS + 1)}
    listed = root / "pairs.txt"
    listed.write_text("".join(f"{a:04d}.jpg {b:04d}.jpg\n" for a, b in sorted(pairs) if a != b))
    wanted = pycolmap.ImportedPairingOptions()
    wanted.match_list_path = listed
    pycolmap.match_image_pairs(db, pairing_options=wanted, verification_options=rules)


def solve(photos, masks, strictness=15):
    """Returns None if it fails, else:

    {photo index: Camera}, sparse Nx3 points, and the photos it is sure about.
    """
    import pycolmap

    _quiet(pycolmap)
    pycolmap.set_random_seed(0)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        groups: dict[tuple, list[int]] = {}
        for i, p in enumerate(photos):
            groups.setdefault((*p.size, round(p.focal_px)), []).append(i)
        db = root / "db.db"
        images = root / "images"
        images.mkdir()
        hidden = root / "masks"
        hidden.mkdir()
        for i, (p, m) in enumerate(zip(photos, masks)):
            Image.fromarray(p.rgb).save(images / f"{i:04d}.jpg", quality=95)
            # Black is ignored. A margin hides the subject's edge too: the edge
            # of a round shape is a different spot from every side.
            wide = cv2.dilate(m.astype(np.uint8), np.ones((3, 3)), iterations=max(4, max(m.shape) // 150))
            Image.fromarray(255 * (1 - wide)).save(hidden / f"{i:04d}.jpg.png")
        finding = pycolmap.FeatureExtractionOptions()
        finding.sift.max_num_features = MAX_SPOTS  # more only makes it slower
        for (w, h, _), members in groups.items():
            reader = pycolmap.ImageReaderOptions()
            reader.mask_path = hidden
            reader.camera_model = "SIMPLE_RADIAL"
            reader.camera_params = f"{photos[members[0]].focal_px},{w / 2},{h / 2},0"
            pycolmap.extract_features(
                db, images, image_names=[f"{i:04d}.jpg" for i in members],
                camera_mode=pycolmap.CameraMode.SINGLE, reader_options=reader, extraction_options=finding,
            )
        _match(pycolmap, db, len(photos), all(p.from_video for p in photos), strictness, root)
        maps = pycolmap.incremental_mapping(db, images, root)
        if not maps:
            return None
        rec = max(maps.values(), key=lambda r: r.num_reg_images())
        cams, links = {}, {}
        for img in rec.images.values():
            if not img.has_pose:
                continue
            f, cx, cy, k1 = rec.cameras[img.camera_id].params
            m = img.cam_from_world().matrix()
            cams[int(Path(img.name).stem)] = Camera(f, cx, cy, m[:, :3], m[:, 3], k1)
            links[int(Path(img.name).stem)] = sum(
                rec.points3D[p.point3D_id].track.length() >= 3 for p in img.points2D if p.has_point3D())
        pts = np.array([p.xyz for p in rec.points3D.values() if p.track.length() >= 3]).reshape(-1, 3)
        # Few shared spots means a shaky position. In our tests the good photos
        # had about 2,000 and the bad ones 50 to 350.
        enough = 0.25 * np.percentile(list(links.values()), 75)
        return cams, pts, {i for i, n in links.items() if n >= enough}


def _rotation_between(a, b):
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.9999:
        return np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def _ground(points, masks, cams, radius):
    """Height of the ground under the subject, or None. Needs a rough y-up world."""
    near = points[np.linalg.norm(points[:, [0, 2]], axis=1) < 3 * radius]
    votes = np.zeros(len(near))
    for cam, mask in zip(cams, masks):
        u, v, z = cam.project(near)
        ok = (z > 0) & (u >= 0) & (v >= 0) & (u < mask.shape[1]) & (v < mask.shape[0])
        votes[ok] += ~mask[v[ok].astype(int), u[ok].astype(int)]
    near = near[votes >= 2]
    if len(near) < 50:
        return None
    rng, best, tol = np.random.default_rng(0), None, 0.02 * radius
    for _ in range(400):
        a, b, c = near[rng.choice(len(near), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        n = n if n[1] > 0 else -n
        if n[1] < 0.9:
            continue
        count = int((np.abs((near - a) @ n) < tol).sum())
        if best is None or count > best[0]:
            best = (count, n, a)
    if best is None or best[0] < 50:
        return None
    _, n, a = best
    on = near[np.abs((near - a) @ n) < tol]
    normal = np.linalg.svd(on - on.mean(0), full_matrices=False)[2][2]
    return (normal if normal[1] > 0 else -normal), on.mean(0)


def align(cams, masks, points, slots):
    """Turn COLMAP's arbitrary frame into: y up, subject at origin, +Z front.

    Returns cameras, half-size guess, ground height (or None) and whether the
    front direction is known from a guided photo.
    """
    up = np.mean([-c.R[1] for c in cams], axis=0)
    Q = _rotation_between(up / np.linalg.norm(up), UP)
    # The subject centre is where the rays through the mask centres meet.
    A, b = np.zeros((3, 3)), np.zeros(3)
    for cam, mask in zip(cams, masks):
        ys, xs = np.nonzero(mask)
        d = cam.ray(xs.mean(), ys.mean())
        P = np.eye(3) - np.outer(d, d)
        A += P
        b += P @ cam.center
    centre = np.linalg.solve(A, b)
    cams = [c.transformed(1.0, Q, -Q @ centre) for c in cams]
    points = (points - centre) @ Q.T
    extents = [max(np.ptp(np.nonzero(m)[0]), np.ptp(np.nonzero(m)[1])) / 2 / c.f * np.linalg.norm(c.center)
               for c, m in zip(cams, masks)]
    radius = float(np.max(extents)) * 1.15
    ground_y = None
    plane = _ground(points, masks, cams, radius)
    if plane:
        G = _rotation_between(plane[0], UP)
        cams = [c.transformed(1.0, G, np.zeros(3)) for c in cams]
        ground_y = float((G @ plane[1])[1])
    offsets = []
    for cam, slot in zip(cams, slots):
        if slot in SLOTS:
            c = cam.center
            offsets.append(np.exp(1j * (np.arctan2(c[0], c[2]) - np.radians(SLOTS[slot][0]))))
    if offsets:
        turn = -np.angle(np.mean(offsets))
        Y = np.array([[np.cos(turn), 0, np.sin(turn)], [0, 1, 0], [-np.sin(turn), 0, np.cos(turn)]])
        cams = [c.transformed(1.0, Y, np.zeros(3)) for c in cams]
    return cams, np.full(3, radius), ground_y, bool(offsets)
