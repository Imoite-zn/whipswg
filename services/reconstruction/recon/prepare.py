"""Turns a downloaded car model into one the app can modify.

Artists name things their own way, and share one "black" material between the
rims, the dashboard and the grille. Recolouring the rims would then recolour the
dashboard. This step gives every changeable surface its own, predictable name:

    rs_paint   body panels           rs_rims    the wheels, without tyres
    rs_hood    the bonnet's paint    rs_tyres   rubber
    rs_glass   cabin windows

It also sets the true size and measures where add-ons go. It runs once per model.
"""
import copy
import re

import numpy as np
import trimesh

from .errors import ReconstructionError
from .gltf import Glb

VERSION = 1
ROLES = ("paint", "hood", "rims", "tyres", "glass")
_WHEEL = re.compile(r"wheel|rim(?![a-z])|felge|alloy", re.I)
_NOT_ROAD_WHEEL = re.compile(r"steer|spare|logo|badge|brake|caliper|arch|well", re.I)
_GLASS = re.compile(r"glass|window|windshield|windscreen", re.I)
_LAMP = re.compile(r"light|lamp|tail(?!gate)|led|mirror", re.I)
_PAINT = re.compile(r"car_?paint|paint|body(?!shell)|exterior", re.I)
_HOOD = re.compile(r"hood|bonnet", re.I)
_FRONT = re.compile(r"front|f_bump|head_?light|hood|bonnet|grille|windscreen|windshield", re.I)
_REAR = re.compile(r"rear|r_bump|tail|trunk|boot|exhaust", re.I)


def _leaf(path):
    return "/".join(path.split("/")[-2:])


class _Piece:
    def __init__(self, glb, node, prim, world, path):
        self.node, self.prim, self.path = node, prim, _leaf(path)
        self.v, self.f = glb.triangles(prim, world)
        self.lo, self.hi = self.v.min(0), self.v.max(0)
        a, b, c = (self.v[self.f[:, i]] for i in range(3))
        self.area = float(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2)
        mats = glb.list("materials")
        self.mat = mats[prim["material"]] if "material" in prim else {}
        self.mat_name = self.mat.get("name", "")


def _pieces(glb):
    return [_Piece(glb, *p) for p in glb.primitives() if "POSITION" in p[1]["attributes"]]


def _front_yaw(pieces, centre):
    """Quarter turns (radians) that put the nose at +Z, using part names."""
    lo, hi = np.min([p.lo for p in pieces], 0), np.max([p.hi for p in pieces], 0)
    axis = 0 if hi[0] - lo[0] > hi[2] - lo[2] else 2

    def mean(rx):
        hits = [((p.lo + p.hi) / 2)[axis] - centre[axis] for p in pieces if rx.search(p.path)]
        return np.mean(hits) if hits else None

    front, rear = mean(_FRONT), mean(_REAR)
    if front is None and rear is None:
        return None
    ahead = (front or 0) - (rear or 0) > 0
    return {(2, True): 0.0, (2, False): np.pi, (0, True): -np.pi / 2, (0, False): np.pi / 2}[(axis, ahead)]


def _assign(pieces, overrides):
    """Decides each piece's role. Overrides ({role: [names]}) win over guesses."""
    lo, hi = np.min([p.lo for p in pieces], 0), np.max([p.hi for p in pieces], 0)
    height, half = hi[1] - lo[1], (hi[0] - lo[0]) / 2
    wanted = {n.lower(): role for role, names in (overrides or {}).items() for n in names}
    for name, role in wanted.items():
        if role not in (*ROLES, "none"):
            raise ReconstructionError(f"Unknown role '{role}' for '{name}'. Use one of {', '.join(ROLES)} or none.")

    paint_area = {}
    for p in pieces:
        if _PAINT.search(p.mat_name) and p.mat.get("alphaMode") != "BLEND":
            paint_area[p.mat_name] = paint_area.get(p.mat_name, 0) + p.area
    paint = max(paint_area, key=paint_area.get) if paint_area else None

    for p in pieces:
        text, c = f"{p.path} {p.mat_name}", (p.lo + p.hi) / 2
        forced = [r for n, r in wanted.items() if n in (p.mat_name.lower(), *p.path.lower().split("/"))]
        low_and_outside = p.hi[1] - lo[1] < 0.6 * height and abs(c[0]) > 0.5 * half
        if forced:
            p.role = forced[0] if forced[0] != "none" else None
        elif re.search(r"tire|tyre|rubber", text, re.I) and low_and_outside:
            p.role = "tyres"
        elif _WHEEL.search(p.path) and not _NOT_ROAD_WHEEL.search(text) and low_and_outside:
            p.role = "rims"
        elif (p.mat.get("alphaMode") == "BLEND" or _GLASS.search(p.mat_name)) and not _LAMP.search(p.path):
            p.role = "glass"
        elif paint and p.mat_name == paint:
            p.role = "hood" if _HOOD.search(p.path) else "paint"
        else:
            p.role = None


def _split_materials(glb, pieces):
    """Gives every role its own copy of the material(s) it uses."""
    mats, users = glb.list("materials"), {}
    for p in pieces:
        users.setdefault(id(p.prim), set()).add(p.role)
    # A mesh can be shared by nodes with different roles: copy it first.
    for p in pieces:
        if len(users[id(p.prim)]) > 1:
            node = glb.json["nodes"][p.node]
            index = next(i for i, q in enumerate(glb.json["meshes"][node["mesh"]]["primitives"]) if q is p.prim)
            glb.json["meshes"].append(copy.deepcopy(glb.json["meshes"][node["mesh"]]))
            node["mesh"] = len(glb.json["meshes"]) - 1
            p.prim = glb.json["meshes"][-1]["primitives"][index]
    made = {}
    for p in pieces:
        if not p.role:
            continue
        source = p.prim.get("material", -1)
        if (p.role, source) not in made:
            m = copy.deepcopy(mats[source]) if source >= 0 else {"pbrMetallicRoughness": {}}
            n = sum(1 for r, _ in made if r == p.role)
            m["name"] = f"rs_{p.role}" + (f"_{n + 1}" if n else "")
            made[(p.role, source)] = glb.add_material(m)
        p.prim["material"] = made[(p.role, source)]


def _hubs(pieces):
    """Centre, diameter and width of each wheel, from the tyres (or rims)."""
    for role in ("tyres", "rims"):
        found = {}
        for p in pieces:
            if p.role == role:
                c = (p.lo + p.hi) / 2
                key = ("L" if c[0] > 0 else "R", "F" if c[2] > 0 else "B")
                lo, hi = found.get(key, (p.lo, p.hi))
                found[key] = (np.minimum(lo, p.lo), np.maximum(hi, p.hi))
        if len(found) == 4:
            hubs = []
            for (side, end), (lo, hi) in sorted(found.items()):
                rims = [p for p in pieces if p.role == "rims" and np.all((p.lo + p.hi) / 2 > lo) and np.all((p.lo + p.hi) / 2 < hi)]
                rim_d = max((p.hi[1] - p.lo[1] for p in rims), default=(hi[1] - lo[1]) * .8)
                hubs.append({"at": ((lo + hi) / 2).round(4).tolist(), "tyre_d": round(float(hi[1] - lo[1]), 4),
                             "rim_d": round(float(rim_d), 4), "width": round(float(hi[0] - lo[0]), 4), "side": side, "end": end})
            return hubs
    return []


def _smooth(path, limit):
    """Drops points after the first sudden jump, then evens out small wobbles."""
    keep = [path[0]]
    for p in path[1:]:
        if np.abs(np.subtract(p, keep[-1])[1:]).max() > limit:
            break
        keep.append(p)
    pts = np.array(keep, float)
    if len(pts) >= 5:
        for axis in (1, 2):
            fit = np.polynomial.Polynomial.fit(pts[:, 0], pts[:, axis], 4)
            pts[:, axis] = fit(pts[:, 0])
    return pts.round(4).tolist()


def _anchors(pieces, hubs):
    """Traces the body lines that add-ons follow, by probing the car with rays.

    Each anchor is a line of [x, y, z] points in metres. Lines that cross the car
    are given for the left half only (x >= 0), because cars are symmetrical.
    """
    def solid(some):
        return trimesh.util.concatenate([trimesh.Trimesh(p.v, p.f, process=False) for p in some])

    everything = solid(pieces)
    skin = solid([p for p in pieces if p.role in ("paint", "hood", "glass")] or pieces)
    (_, _, z0), (x1, top, z1) = everything.bounds
    long, out = z1 - z0, {}

    def cast(mesh, origins, direction):
        o = np.asarray(origins, float)
        hit, ray, tri = mesh.ray.intersects_location(o, np.tile(np.asarray(direction, float), (len(o), 1)), multiple_hits=False)
        return hit, ray, np.abs(mesh.face_normals[tri]) if len(tri) else np.zeros((0, 3))

    # Rear deck: the rearmost edge, high up, whose surface faces the sky. That is
    # the boot lid on a coupe and the end of the roof on an SUV.
    zs, path = np.linspace(z0 + 0.01, z0 + 0.45 * long, 140), []
    for x in np.linspace(0, x1, 26):
        hit, ray, n = cast(skin, [[x, top + 1, z] for z in zs], [0, -1, 0])
        order = np.argsort(ray)
        z, y, up = hit[order, 2], hit[order, 1], n[order, 1]

        def flat_run(i):  # a real deck goes on for a while; a trim ledge does not
            ahead = (z >= z[i]) & (z <= z[i] + 0.16)
            return up[ahead].mean() > 0.7 and np.ptp(y[ahead]) < 0.09

        ok = [i for i in range(len(z)) if y[i] > 0.5 * top and up[i] > 0.7
              and (not path or abs(y[i] - path[-1][1]) < 0.1) and flat_run(i)]
        if not ok:
            break
        path.append([x, y[ok[0]], z[ok[0]]])
    if len(path) >= 5:
        out["rear_deck"] = _smooth(path, 0.12)

    # Front lip: the outline of the nose, just above the bumper's lowest edge.
    ys = np.linspace(0.04 * top, 0.45 * top, 60)
    hit, _, _ = cast(everything, [[0, y, z1 + 1] for y in ys], [0, 0, -1])
    near = [h for h in hit if h[2] > z1 - 0.05 * long]
    if near:
        y, path = min(h[1] for h in near), []
        band = np.linspace(y, y + 0.07 * top, 8)
        for x in np.linspace(0, x1, 40):
            hit, _, _ = cast(everything, [[x, b, z1 + 1] for b in band], [0, 0, -1])
            if not len(hit) or hit[:, 2].max() < z1 - 0.2 * long:
                break
            path.append([x, y, hit[:, 2].max()])
        if len(path) >= 5:
            out["front_lip"] = _smooth(path, 0.3)

    # Sills: the lowest edge of the flank, between the wheels.
    if hubs:
        front = min(h["at"][2] - h["tyre_d"] / 2 for h in hubs if h["end"] == "F") - 0.05
        rear = max(h["at"][2] + h["tyre_d"] / 2 for h in hubs if h["end"] == "B") + 0.05
        ys, path = np.linspace(0.05 * top, 0.4 * top, 50), []
        for z in np.linspace(rear, front, 12) if front > rear else []:
            hit, _, _ = cast(everything, [[x1 + 1, y, z] for y in ys], [-1, 0, 0])
            side = [h for h in hit if h[0] > 0.72 * x1]
            if side:
                path.append([*min(side, key=lambda h: h[1])[:2], z])
        if len(path) >= 5:
            x, y = np.median([p[0] for p in path]), np.median([p[1] for p in path])
            out["sills"] = [[round(float(x), 4), round(float(y), 4), round(float(z), 4)] for z in (rear, front)]
    return out


def prepare(data: bytes, length_m: float | None = None, yaw_deg: float | None = None, overrides=None):
    """Returns (new GLB bytes, manifest dict)."""
    glb = Glb(data)
    if (glb.json.get("asset", {}).get("extras") or {}).get("rideswg"):
        raise ReconstructionError("This model was prepared before. Start from the original file.")
    pieces = _pieces(glb)
    if not pieces:
        raise ReconstructionError("The model has no surfaces.")
    lo, hi = np.min([p.lo for p in pieces], 0), np.max([p.hi for p in pieces], 0)
    centre, warnings = (lo + hi) / 2, []

    yaw = np.radians(yaw_deg) if yaw_deg is not None else _front_yaw(pieces, centre)
    if yaw is None:
        yaw = 0.0
        warnings.append("Could not tell the front from the back. Check it, and pass --yaw if it is wrong.")
    long = max(hi[0] - lo[0], hi[2] - lo[2])
    if length_m is None:
        length_m = float(long) if 2.5 < long < 7 else 4.5
        warnings.append(f"No true length given, so {length_m:.2f} m was assumed.")
    s, c, k = np.sin(yaw), np.cos(yaw), length_m / long
    turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    shift = -k * turn @ np.array([centre[0], lo[1], centre[2]])
    scene = glb.json["scenes"][glb.json.get("scene", 0)]
    root = {"name": "rs_root", "children": scene["nodes"], "scale": [k] * 3,
            "rotation": [0, float(np.sin(yaw / 2)), 0, float(np.cos(yaw / 2))], "translation": shift.tolist()}
    # Add-ons hang under rs_car, in metres. Only the original model is scaled.
    glb.list("nodes").extend([root, {"name": "rs_car", "children": [len(glb.json["nodes"])]}])
    scene["nodes"] = [len(glb.json["nodes"]) - 1]

    pieces = _pieces(glb)
    _assign(pieces, overrides)
    _split_materials(glb, pieces)
    counts = {r: sum(len(p.f) for p in pieces if p.role == r) for r in ROLES}
    for role in ("paint", "rims", "tyres", "glass"):
        if not counts[role]:
            warnings.append(f"No {role} found. Name the material or part with --set {role}=NAME.")
    hubs = _hubs(pieces)
    lo, hi = np.min([p.lo for p in pieces], 0), np.max([p.hi for p in pieces], 0)
    manifest = {"version": VERSION, "size_m": (hi - lo).round(3).tolist(), "triangles": sum(len(p.f) for p in pieces),
                "roles": counts, "hubs": hubs, "anchors": _anchors(pieces, hubs),
                "credit": {k: v for k, v in (glb.json["asset"].get("extras") or {}).items() if isinstance(v, str)},
                "warnings": warnings}
    glb.json["asset"].setdefault("extras", {})["rideswg"] = {k: manifest[k] for k in ("version", "size_m", "hubs", "anchors")}
    return glb.to_bytes(), manifest
