"""Puts a scanned part on a scanned car, at a named spot."""
from typing import Literal

import numpy as np
import trimesh

from . import glb
from .errors import ReconstructionError

Spot = Literal["rear", "roof", "bonnet", "front", "left", "right"]


def _solid(data: bytes) -> trimesh.Trimesh:
    return trimesh.load(trimesh.util.wrap_as_stream(data), file_type="glb").to_geometry()


def fit(car: bytes, part: bytes, spot: Spot, turn_deg=0.0, raise_m=0.0, forward_m=0.0) -> bytes:
    body, piece = _solid(car), _solid(part)
    turn = trimesh.transformations.rotation_matrix(np.radians(turn_deg), [0, 1, 0])
    piece.apply_transform(turn)
    lo, hi = piece.bounds
    (x0, _, z0), (x1, top, z1) = body.bounds
    if spot in ("rear", "roof", "bonnet"):
        # Look straight down and set the part on what we hit.
        z = {"rear": z0 + 0.05 * (z1 - z0), "roof": z0 + 0.42 * (z1 - z0), "bonnet": z1 - 0.2 * (z1 - z0)}[spot]
        hit = body.ray.intersects_location([[0.01, top + 1, z]], [[0, -1, 0]], multiple_hits=False)[0]
        if not len(hit):
            raise ReconstructionError("The part could not be placed there. Try another spot.")
        at = [-(lo[0] + hi[0]) / 2, hit[0][1] - lo[1], z - (lo[2] + hi[2]) / 2]
    elif spot == "front":
        at = [-(lo[0] + hi[0]) / 2, 0.12 * top - lo[1], z1 - 0.03 - lo[2]]
    else:  # against the flank; the car's own left is +X
        at = [x1 - 0.02 - lo[0] if spot == "left" else x0 + 0.02 - hi[0], 0.15 * top - lo[1], (z0 + z1) / 2 - (lo[2] + hi[2]) / 2]
    move = trimesh.transformations.translation_matrix(np.add(at, [0, raise_m, forward_m]))
    return glb.add_part(car, part, move @ turn)
