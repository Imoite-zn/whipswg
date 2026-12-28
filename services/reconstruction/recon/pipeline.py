"""Runs the steps in order and reports progress. Start reading here."""
from dataclasses import dataclass, field, replace
from typing import Callable

import numpy as np

from . import glb as glb_file, hull, mesh as meshing, poses_guided, poses_sfm, segment
from .car_sizes import CarSize
from .errors import ReconstructionError
from .reaim import reaim
from .slots import SLOTS

SFM_MIN_PHOTOS = 12
DEFAULT_LENGTH = {"car": 4.5, "part": 1.0}
REFILM = ("The walk could not be followed. Film again: start at the front and walk once, slowly, all the way round, "
          "with the whole car and some ground in view.")
Progress = Callable[[str, float], None]


@dataclass
class Result:
    glb: bytes
    method: str  # "walkaround" (COLMAP) or "guided"
    photos_used: int
    agreement: float  # 0..1, how well the model matches the photo outlines
    size_m: list[float]
    faces: int
    warnings: list[str] = field(default_factory=list)
    paint: str | None = None  # "#RRGGBB", cars only
    corrected: dict | None = None  # which car's real size was used, and the size before


GOOD = 0.9  # a rough model from correct positions matches at least this well


def _attempt(photos, masks, strictness):
    """One try at the positions. Returns (how well it fits, warnings, result) or None."""
    solved = poses_sfm.solve(photos, masks, strictness)
    if not solved or len(solved[0]) < max(8, 0.6 * len(photos)):
        return None
    warnings, (cams, points, sure) = [], solved
    idx = sorted(cams)
    if len(idx) < len(photos):
        warnings.append(f"{len(photos) - len(idx)} pictures did not overlap enough and were left out.")
    photos, masks = [photos[i] for i in idx], [masks[i] for i in idx]
    aligned, half, ground, front = poses_sfm.align([cams[i] for i in idx], masks, points, [p.slot for p in photos])
    if ground is None:
        warnings.append("The ground was not found, so the underside may be too deep.")
    aligned, keep = reaim(aligned, masks, [n for n, i in enumerate(idx) if i in sure], half, ground)
    if len(keep) < len(idx):
        warnings.append(f"{len(idx) - len(keep)} pictures did not match the shape and were left out.")
    photos, masks, aligned = ([x[i] for i in keep] for x in (photos, masks, aligned))
    fine = hull.drop_outliers(aligned, masks, half, ground)
    try:
        rough = hull.carve([aligned[i] for i in fine], [masks[i] for i in fine], half, ground, 72)
    except ReconstructionError:
        return None
    # Judged on every photo, so leaving out awkward ones earns nothing.
    fit = hull.agreement(aligned, masks, *rough) * len(keep) / len(solved[0])
    return fit, warnings, (photos, masks, aligned, half, ground, front)


def _guess_from_walk(photos, masks):
    """Fallback for a video that could not be followed: assume one lap from the front.

    How far the backdrop slid says how far round the person was. That is only
    rough, but good enough to pick the photos nearest to 8 guided positions.
    """
    lap = photos[-1].turned
    if abs(lap) < 1:
        return []
    angles = np.array([360 * p.turned / abs(lap) for p in photos])
    pairs = []
    for slot, (azimuth, height) in SLOTS.items():
        if height > 20:
            continue
        off = np.abs((angles - azimuth + 180) % 360 - 180)
        i = int(np.argmin(off))
        if off[i] < 15:
            pairs.append((replace(photos[i], slot=slot), masks[i]))
    return pairs


def _walkaround(photos, masks, warnings):
    if len(photos) < SFM_MIN_PHOTOS:
        return None
    best = None
    # The solver can go wrong on photos that are fine. So check, and try again.
    for strictness in poses_sfm.STRICTNESS["video" if photos[0].from_video else "photos"]:
        tried = _attempt(photos, masks, strictness)
        if tried and (best is None or tried[0] > best[0]):
            best = tried
        if best and best[0] >= GOOD:
            break
    if best is None:
        if not photos[0].from_video:
            warnings.append("The walk-around photos could not be linked together, so only the guided photos were used.")
        return None
    warnings.extend(best[1])
    return best[2]


def reconstruct(photos, kind="car", length_m=None, segmenter=None, progress: Progress = lambda s, p: None,
                resolution=176, car: CarSize | None = None, note: str | None = None) -> Result:
    """`car` is the real size of the car the person says this is. It corrects the scan.

    `note` is passed on with the warnings.
    """
    progress("cutout", 0.05)
    segmenter = segmenter or segment.Segmenter()
    masks = []
    for i, p in enumerate(photos):
        masks.append(segmenter(p.rgb))
        progress("cutout", 0.05 + 0.25 * (i + 1) / len(photos))
    good, warnings = segment.usable(photos, masks)
    photos, masks = [g[0] for g in good], [g[1] for g in good]

    if note:
        warnings.append(note)

    progress("cameras", 0.32)
    fitted = False  # were the cameras placed using the real size?
    method, found = "walkaround", _walkaround(photos, masks, warnings)
    if found is None:
        method = "guided"
        pairs = [(p, m) for p, m in zip(photos, masks) if p.slot]
        if photos[0].from_video:
            pairs = _guess_from_walk(photos, masks)
            warnings.append("The walk could not be followed exactly, so this is a rough shape. For a sharper one, film "
                            "slowly, with the ground and surroundings in view.")
            if len(pairs) < 6:
                raise ReconstructionError(REFILM)
        if len(pairs) < 4:
            raise ReconstructionError(
                "The phone positions could not be worked out. Fill at least 4 guided positions, "
                "or take 20 or more photos in one slow walk around the subject."
            )
        photos, masks = [a[0] for a in pairs], [a[1] for a in pairs]
        cams, half = poses_guided.solve(photos, masks, kind)
        if car and meshing.looks_like(half[1], half[2], car.box):
            cams, half = poses_guided.solve(photos, masks, kind, car.box)
            fitted = True
        # The box rests on the ground, so its underside is the ground.
        ground, front = float(-half[1]), True
    else:
        photos, masks, cams, half, ground, front = found
    if not front:
        warnings.append("No guided photo was included, so the front may point the wrong way.")

    progress("shape", 0.6)
    keep = hull.drop_outliers(cams, masks, half, ground)
    for i in sorted(set(range(len(cams))) - set(keep)):
        warnings.append(f"{photos[i].name} was skipped: it does not match the other photos.")
    cams, masks, photos = ([x[i] for i in keep] for x in (cams, masks, photos))
    verts, faces = hull.carve(cams, masks, half, ground, resolution)
    shape = meshing.tidy(verts, faces)
    score = hull.agreement(cams, masks, shape.vertices, shape.faces)
    if method == "guided" and photos[0].from_video and score < 0.85:
        raise ReconstructionError(REFILM)  # the walk was not one lap from the front
    if score < 0.7:
        # Below this the result was unusable in our tests (docs/photo-scan.md).
        raise ReconstructionError("The photos do not agree on one shape. Take 20 or more in one slow walk around it, "
                                  "with a plain background if it has thin parts.")
    if score < 0.8:
        warnings.append("The model only roughly matches the photos. More photos will sharpen it.")

    progress("colour", 0.8)
    meshing.colour(shape, cams, photos, masks)
    progress("export", 0.95)
    before = shape.copy() if fitted else shape
    if fitted:
        meshing.trim(shape, half)
    length = car.length if car else length_m or DEFAULT_LENGTH[kind]
    meshing.to_metres(shape, length, front, kind)
    corrected = None
    if car:
        if fitted:
            meshing.to_metres(before, length, front, kind)
        was = meshing.body_size(before)
        if fitted or (method == "walkaround" and meshing.looks_like(was[1], was[2], car.box)):
            meshing.correct_size(shape, car.box)
            corrected = {"car": car.name, "size_before_m": [round(float(x), 3) for x in was]}
        else:
            shape.apply_scale((length_m or DEFAULT_LENGTH[kind]) / shape.extents[2])  # not that car's length either
            warnings.append(f"This does not look like a {car.name}, so the shape was left as scanned. Check the make and model.")
    glb, paint = glb_file.write(shape, kind)
    return Result(glb, method, len(photos), score, [round(float(x), 3) for x in shape.extents], len(shape.faces), warnings, paint, corrected)
