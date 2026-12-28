"""Runs the steps in order and reports progress. Start reading here."""
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import glb as glb_file, hull, mesh as meshing, poses_guided, poses_sfm, segment
from .errors import ReconstructionError
from .reaim import reaim

SFM_MIN_PHOTOS = 12
DEFAULT_LENGTH = {"car": 4.5, "part": 1.0}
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


def _walkaround(photos, masks, warnings):
    if len(photos) < SFM_MIN_PHOTOS:
        return None
    solved = poses_sfm.solve(photos, masks)
    if not solved or len(solved[0]) < max(8, 0.6 * len(photos)):
        warnings.append("The walk-around photos could not be linked together, so only the guided photos were used.")
        return None
    cams, points, sure = solved
    idx = sorted(cams)
    if len(idx) < len(photos):
        warnings.append(f"{len(photos) - len(idx)} photos did not overlap enough and were left out.")
    photos, masks = [photos[i] for i in idx], [masks[i] for i in idx]
    aligned, half, ground, front = poses_sfm.align([cams[i] for i in idx], masks, points, [p.slot for p in photos])
    if ground is None:
        warnings.append("The ground was not found, so the underside may be too deep.")
    aligned, keep = reaim(aligned, masks, [n for n, i in enumerate(idx) if i in sure], half, ground)
    if len(keep) < len(idx):
        warnings.append(f"{len(idx) - len(keep)} photos did not match the shape and were left out.")
    photos, masks, aligned = ([x[i] for i in keep] for x in (photos, masks, aligned))
    return photos, masks, aligned, half, ground, front


def reconstruct(photos, kind="car", length_m=None, segmenter=None, progress: Progress = lambda s, p: None,
                resolution=176) -> Result:
    progress("cutout", 0.05)
    segmenter = segmenter or segment.Segmenter()
    masks = []
    for i, p in enumerate(photos):
        masks.append(segmenter(p.rgb))
        progress("cutout", 0.05 + 0.25 * (i + 1) / len(photos))
    good, warnings = segment.usable(photos, masks)
    photos, masks = [g[0] for g in good], [g[1] for g in good]

    progress("cameras", 0.32)
    method, found = "walkaround", _walkaround(photos, masks, warnings)
    if found is None:
        method = "guided"
        pairs = [(p, m) for p, m in zip(photos, masks) if p.slot]
        if len(pairs) < 4:
            raise ReconstructionError(
                "The phone positions could not be worked out. Fill at least 4 guided positions, "
                "or take 20 or more photos in one slow walk around the subject."
            )
        photos, masks = [a[0] for a in pairs], [a[1] for a in pairs]
        cams, half = poses_guided.solve(photos, masks, kind)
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
    if score < 0.7:
        # Below this the result was unusable in our tests (docs/photo-scan.md).
        raise ReconstructionError("The photos do not agree on one shape. Take 20 or more in one slow walk around it, "
                                  "with a plain background if it has thin parts.")
    if score < 0.8:
        warnings.append("The model only roughly matches the photos. More photos will sharpen it.")

    progress("colour", 0.8)
    meshing.colour(shape, cams, photos, masks)
    progress("export", 0.95)
    meshing.to_metres(shape, length_m or DEFAULT_LENGTH[kind], front, kind)
    glb, paint = glb_file.write(shape, kind)
    return Result(glb, method, len(photos), score, [round(float(x), 3) for x in shape.extents], len(shape.faces), warnings, paint)
