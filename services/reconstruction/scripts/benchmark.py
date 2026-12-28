"""Measure accuracy and speed on a shape we know exactly.

    python scripts/benchmark.py                    # built-in coupe
    python scripts/benchmark.py path/to/car.glb    # any car model, nose to +Z
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import synth  # noqa: E402

from recon.photos import load_photo  # noqa: E402
from recon.pipeline import reconstruct  # noqa: E402
from recon.slots import SLOTS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", nargs="?")
    ap.add_argument("--set", choices=("ring8", "guided12", "walk24", "walk36"), default="guided12")
    ap.add_argument("--true-masks", action="store_true", help="skip the cut-out network")
    ap.add_argument("--geometry", help="comma-separated geometry names to keep")
    ap.add_argument("--yaw", type=float, default=0)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    if a.model:
        s = trimesh.load(a.model)
        if a.geometry:
            s.delete_geometry([g for g in s.geometry if g not in a.geometry.split(",")])
        car = s.to_geometry()
        car.visual = trimesh.visual.ColorVisuals()
        car.apply_transform(trimesh.transformations.rotation_matrix(np.radians(a.yaw), [0, 1, 0]))
    else:
        car = synth.coupe()
    car.apply_scale(4.5 / max(car.extents))
    lo, hi = car.bounds
    car.apply_translation([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])

    if a.set.startswith("walk"):
        n, rng = int(a.set[4:]) // 2, np.random.default_rng(1)
        shots = [("front" if i == 0 and el < 20 else None, *synth.orbit(car, 360 * i / n + el, el, 6.2, rng))
                 for el in (10, 38) for i in range(n)]
        if shots:
            shots[0] = ("front", *synth.orbit(car, 0, 10, 6.2, rng))
    else:
        slots = tuple(SLOTS)[:8] if a.set == "ring8" else tuple(SLOTS)
        shots = synth.guided_set(car, 6.2, slots)
    photos = [load_photo(synth.jpeg(rgb), f"{i:02d}.jpg", slot) for i, (slot, rgb, _) in enumerate(shots)]
    truth = iter([m for _, _, m in shots])
    t = time.time()
    r = reconstruct(photos, "car", 4.5, segmenter=(lambda rgb: next(truth)) if a.true_masks else None)
    secs = time.time() - t
    made = trimesh.load(trimesh.util.wrap_as_stream(r.glb), file_type="glb").to_geometry()
    mean, p95 = synth.shape_error(car, made)
    print(f"{a.set:9} masks={'true' if a.true_masks else 'net '} method={r.method:10} used={r.photos_used:2} "
          f"agreement={r.agreement:.3f} gap={mean:.2%} ({mean * 450:.1f} cm) worst5%={p95:.2%} "
          f"size={r.size_m} true={car.extents.round(2).tolist()} faces={r.faces} "
          f"{len(r.glb) / 1e6:.1f}MB {secs:.0f}s {r.warnings}")
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "model.glb").write_bytes(r.glb)
        for i, (_, rgb, _) in enumerate(shots):
            Image.fromarray(rgb).save(a.out / f"photo_{i:02d}.jpg")


if __name__ == "__main__":
    main()
