"""Step 6: write the GLB, with the paint kept apart so it can be changed.

The paint is one material (`rs_paint`) and everything else another (`rs_rest`).
For the paint, each point stores only how light or dark it is, and the material
holds the colour. A new colour then keeps the shading seen in the photos.
"""
import json
import struct

import cv2
import numpy as np


# Stored shades stop at 1, so highlights need headroom: the material holds the
# paint colour times this. The app uses the same number to repaint.
HEADROOM = 1.25


def _linear(srgb):
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def find_paint(rgb: np.ndarray, area: np.ndarray):
    """Which points are paint, and its colour. `rgb` is Nx3 in 0..1.

    Groups the colours. Tyres, glass and shade are dark and grey on every car,
    so a coloured group wins. Without one, the car is white, grey or black.
    """
    lab = cv2.cvtColor(rgb[None].astype(np.float32), cv2.COLOR_RGB2LAB)[0]
    rng = np.random.default_rng(0)
    pick = lab[rng.choice(len(lab), min(20000, len(lab)), p=area / area.sum())]
    cv2.setRNGSeed(0)
    # Lightness counts for less, so one paint in sun and shade stays one group.
    flat = np.array([0.5, 1, 1])
    _, label, centre = cv2.kmeans((pick * flat).astype(np.float32), 5, None,
                                  (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5), 4, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(label.ravel(), minlength=5) / len(label)
    chroma, hue = np.hypot(centre[:, 1], centre[:, 2]), np.arctan2(centre[:, 2], centre[:, 1])
    coloured = [i for i in range(5) if chroma[i] > 14]
    if sum(share[i] for i in coloured) > 0.2:
        lead = max(coloured, key=lambda i: share[i] * chroma[i])
        group = [i for i in coloured if abs(np.angle(np.exp(1j * (hue[i] - hue[lead])))) < 0.6]
    else:
        # White or silver paint in the shade is still far lighter than a tyre. On
        # a black car the two look the same, so tyres are repainted with it.
        bright = [i for i in range(5) if centre[i, 0] / 0.5 > 27]
        group = bright if sum(share[i] for i in bright) > 0.35 else [i for i in range(5) if i not in bright]
    nearest = np.argmin(((lab * flat)[:, None] - centre[None]) ** 2 @ np.ones(3), 1)
    is_paint = np.isin(nearest, group)
    colour = np.median(rgb[is_paint], 0) if is_paint.any() else np.array([.5, .5, .5])
    return is_paint, colour


def write(mesh, kind: str) -> tuple[bytes, str | None]:
    """Returns the file, and the paint colour as #RRGGBB."""
    hex_colour = None
    rgb = mesh.visual.vertex_colors[:, :3] / 255.0
    paint = np.zeros(len(mesh.faces), bool)
    pieces = []
    if kind == "car":
        area = np.bincount(mesh.faces.ravel(), np.repeat(mesh.area_faces, 3), len(rgb)) + 1e-9
        points, colour = find_paint(rgb, area)
        paint = points[mesh.faces].sum(1) >= 2
        if paint.any():
            hex_colour = "#" + "".join(f"{int(round(c * 255)):02X}" for c in colour)
            base = _linear(colour)
            grey = np.array([.2126, .7152, .0722])
            shade = _linear(rgb) @ grey / max(base @ grey, 1e-3) / HEADROOM
            pieces.append(("rs_paint", paint, np.repeat(shade.clip(0.03, 1)[:, None], 3, 1), (base * HEADROOM).clip(0, 1), 0.45))
    if (~paint).any():
        pieces.append(("rs_rest", ~paint, _linear(rgb), np.ones(3), 0.8))

    blob, views, accessors, materials, primitives = bytearray(), [], [], [], []

    def add(array, kind_, component, target, **extra):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": array.nbytes, "target": target})
        accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(array), "type": kind_, **extra})
        blob.extend(array.tobytes())
        blob.extend(b"\0" * (-len(blob) % 4))
        return len(accessors) - 1

    for name, faces, colours, factor, rough in pieces:
        used, index = np.unique(mesh.faces[faces], return_inverse=True)
        v = mesh.vertices[used].astype("<f4")
        rgba = np.concatenate([colours[used], np.ones((len(used), 1))], 1)
        primitives.append({
            "material": len(materials),
            "attributes": {
                "POSITION": add(v, "VEC3", 5126, 34962, min=v.min(0).tolist(), max=v.max(0).tolist()),
                "NORMAL": add(mesh.vertex_normals[used].astype("<f4"), "VEC3", 5126, 34962),
                # 16 bits: 8 would show steps in the dark areas.
                "COLOR_0": add((rgba * 65535).round().astype("<u2"), "VEC4", 5123, 34962, normalized=True),
            },
            "indices": add(index.reshape(-1).astype("<u4"), "SCALAR", 5125, 34963),
        })
        materials.append({"name": name, "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [*np.round(factor, 5).tolist(), 1.0], "metallicFactor": 0.0, "roughnessFactor": rough}})
    return _pack({
        "asset": {"version": "2.0", "generator": "RideSwg scan"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "scan", "mesh": 0}], "meshes": [{"name": "scan", "primitives": primitives}],
        "materials": materials, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }, bytes(blob)), hex_colour


def _pack(doc, blob: bytes) -> bytes:
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(blob), len(text), 0x4E4F534A) + text
            + struct.pack("<II", len(blob), 0x004E4942) + blob)


def _unpack(data: bytes):
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n]), data[28 + n:]


def add_part(car: bytes, part: bytes, matrix: np.ndarray) -> bytes:
    """Puts one of our scanned parts into one of our scanned cars."""
    a, blob = _unpack(car)
    b, extra = _unpack(part)
    views, accessors, materials = len(a["bufferViews"]), len(a["accessors"]), len(a["materials"])
    a["bufferViews"] += [{**v, "byteOffset": v["byteOffset"] + len(blob)} for v in b["bufferViews"]]
    a["accessors"] += [{**x, "bufferView": x["bufferView"] + views} for x in b["accessors"]]
    a["materials"] += [{**m, "name": "part"} for m in b["materials"]]
    a["meshes"].append({"name": "part", "primitives": [
        {"material": p["material"] + materials, "indices": p["indices"] + accessors,
         "attributes": {k: i + accessors for k, i in p["attributes"].items()}} for p in b["meshes"][0]["primitives"]]})
    a["nodes"].append({"name": "part", "mesh": len(a["meshes"]) - 1, "matrix": matrix.T.ravel().tolist()})
    a["scenes"][0]["nodes"].append(len(a["nodes"]) - 1)
    a["buffers"][0]["byteLength"] = len(blob) + len(extra)
    return _pack(a, blob + extra)
