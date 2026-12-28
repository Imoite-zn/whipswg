"""Our own add-on parts, drawn by code so they fit any prepared car.

Most parts are a cross-section swept along a line on the car: draw the shape of
a lip seen from the side, then drag it along the bumper. The lines come from the
car's manifest (see prepare.py), so one part fits a coupe and an SUV.

A finished GLB from an artist can replace any of these later: keep the same id.
"""
import numpy as np
import trimesh

PARTS = {
    # id: (type, name, material)
    "spoiler_lip": ("spoiler", "Lip spoiler", "carbon"),
    "spoiler_ducktail": ("spoiler", "Ducktail spoiler", "paint"),
    "spoiler_gt_wing": ("spoiler", "GT wing", "carbon"),
    "splitter_front": ("splitter", "Front splitter", "carbon"),
    "skirts_side": ("skirts", "Side skirts", "carbon"),
    "wheels_5_spoke": ("wheels", "Five-spoke wheels", "rims"),
    "wheels_6_spoke": ("wheels", "Six-spoke wheels", "rims"),
    "wheels_10_spoke": ("wheels", "Ten-spoke wheels", "rims"),
    "wheels_mesh": ("wheels", "Mesh wheels", "rims"),
    "wheels_disc": ("wheels", "Aero disc wheels", "rims"),
}
NEEDS = {"spoiler": "rear_deck", "splitter": "front_lip", "skirts": "sills", "wheels": "hubs"}


def fits(part_id: str, manifest: dict) -> bool:
    need = NEEDS[PARTS[part_id][0]]
    return bool(manifest["hubs"] if need == "hubs" else manifest["anchors"].get(need))


def _sweep(sections) -> trimesh.Trimesh:
    """Skins a list of cross-sections (each Nx3, same N) and closes the ends."""
    s, n = np.asarray(sections, float), len(sections[0])
    v = s.reshape(-1, 3)
    f = []
    for i in range(len(s) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            f += [[a, b, a + n], [b, b + n, a + n]]
    for base, flip in ((0, True), ((len(s) - 1) * n, False)):
        f += [[base, base + j + 1, base + j] if flip else [base, base + j, base + j + 1] for j in range(1, n - 1)]
    mesh = trimesh.Trimesh(v, f, process=False)
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def _mirrored(path, reach=1.0, steps=33):
    """The full line across the car, from its left half."""
    p = np.array(path)
    x = np.linspace(-1, 1, steps) * p[-1, 0] * reach
    return np.stack([x, np.interp(np.abs(x), p[:, 0], p[:, 1]), np.interp(np.abs(x), p[:, 0], p[:, 2])], 1)


def _along(path, profile, taper=0.25):
    """Sweeps a (forward, up) profile along a line across the car."""
    ends = np.minimum(1, (1 - np.abs(np.linspace(-1, 1, len(path)))) / 0.18)
    size = taper + (1 - taper) * np.sqrt(ends)
    return _sweep([[[x, y + u * k, z + f * k] for f, u in profile] for (x, y, z), k in zip(path, size)])


def _wing_section(chord, thick, tilt):
    """An upside-down aerofoil, so it pushes the car down."""
    t = np.linspace(0, 1, 12)
    half = thick * 2.6 * (np.sqrt(t) - t) + 0.002
    pts = np.concatenate([np.stack([-t, half * 0.4], 1), np.stack([-t, -half], 1)[::-1][1:-1]]) * [chord, 1]
    c, s = np.cos(tilt), np.sin(tilt)
    return pts @ np.array([[c, -s], [s, c]])


def _box(size, at):
    b = trimesh.creation.box(size)
    b.apply_translation(at)
    return b


def spoiler_lip(m):
    return _along(_mirrored(m["anchors"]["rear_deck"], 0.94), [(0.09, -0.008), (0.0, 0.028), (-0.035, 0.034), (-0.03, 0.012), (0.0, -0.012)])


def spoiler_ducktail(m):
    return _along(_mirrored(m["anchors"]["rear_deck"], 0.96), [(0.20, -0.012), (0.06, 0.05), (-0.07, 0.125), (-0.085, 0.115), (-0.02, 0.0), (0.02, -0.03)])


def spoiler_gt_wing(m):
    deck = np.array(m["anchors"]["rear_deck"])
    _, y, z = deck[0]
    half = min(m["size_m"][0] * 0.42, 0.86)
    rise = 0.26 if y < 0.75 * m["size_m"][1] else 0.16  # an SUV's is already at roof height
    section = _wing_section(0.27, 0.035, np.radians(9))
    top, lead = y + rise, z + 0.16
    out = [_sweep([[[x, top + u, lead + f] for f, u in section] for x in np.linspace(-half, half, 9)])]
    for side in (-1, 1):
        out.append(_box([0.012, 0.17, 0.32], [side * half, top - 0.02, lead - 0.14]))
        foot = float(np.interp(half * 0.45, deck[:, 0], deck[:, 1])) - 0.02
        out.append(_box([0.014, top - foot, 0.10], [side * half * 0.45, (top + foot) / 2, lead - 0.09]))
    return trimesh.util.concatenate(out)


def splitter_front(m):
    path = _mirrored(m["anchors"]["front_lip"], 0.97)
    return _along(path, [(0.05, -0.016), (0.056, -0.006), (0.05, 0.004), (-0.25, 0.008), (-0.25, -0.016)], taper=0.6)


def skirts_side(m):
    (x, y, z0), (_, _, z1) = m["anchors"]["sills"]
    profile = [(0.055, -0.03), (0.06, -0.022), (0.02, 0.055), (-0.05, 0.05), (-0.05, -0.03)]
    out = []
    for side in (-1, 1):
        t = np.linspace(0, 1, 15)
        size = 0.45 + 0.55 * np.sqrt(np.minimum(1, np.minimum(t, 1 - t) / 0.12))
        out.append(_sweep([[[side * (x + o * k), y + u * k, z0 + (z1 - z0) * a] for o, u in profile] for a, k in zip(t, size)]))
    return trimesh.util.concatenate(out)


def _disc(r, w, face):
    """A nearly closed cover with a ring of narrow slots."""
    from shapely import affinity
    from shapely.geometry import Point, box

    flat = Point(0, 0).buffer(0.9 * r, 48)
    slot = box(0.55 * r, -0.025 * r, 0.78 * r, 0.025 * r)
    for i in range(16):
        flat = flat.difference(affinity.rotate(slot, i * 22.5, origin=(0, 0)))
    disc = trimesh.creation.extrude_polygon(flat, 0.05 * w)
    disc.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    disc.apply_translation([face - 0.05 * w, 0, 0])
    return disc


def wheel(part_id, diameter, width) -> trimesh.Trimesh:
    """A wheel centred on the origin whose face looks towards +X."""
    r, w = diameter / 2, width
    ring = [(0.99, .5), (0.93, .5), (0.90, .40), (0.86, .1), (0.86, -.5), (0.99, -.5), (0.95, -.4), (0.92, 0), (0.95, .4)]
    turns = np.linspace(0, 2 * np.pi, 73)[:-1]
    v = np.array([[x * w, r * k * np.cos(a), r * k * np.sin(a)] for a in turns for k, x in ring])
    n, f = len(ring), []
    for i in range(len(turns)):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            c, d = (a + n) % len(v), (b + n) % len(v)
            f += [[a, b, c], [b, d, c]]
    barrel = trimesh.Trimesh(v, f, process=False)
    if barrel.volume < 0:
        barrel.invert()
    face = 0.40 * w

    def spoke(angle, lean=0.0, thick=0.05, root=0.20):
        """A bar from the hub to the rim, dished inwards at the hub."""
        rows = []
        for k in np.linspace(0, 1, 7):
            dist, wide = r * (0.12 + 0.77 * k), r * (root + (thick * 1.6 - root) * k)
            a, x = angle + lean * k, face - 0.10 * w * (1 - k) ** 2
            c, s = np.cos(a), np.sin(a)
            rows.append([[x + dx * w, dist * c - o * wide * s, dist * s + o * wide * c]
                         for dx, o in ((0, -.36), (.03, 0), (0, .36), (-.12, .5), (-.12, -.5))])
        return _sweep(rows)

    step = 2 * np.pi
    spokes = {
        "wheels_5_spoke": [spoke(step * i / 5, thick=0.10, root=0.26) for i in range(5)],
        "wheels_6_spoke": [spoke(step * i / 6, thick=0.085, root=0.22) for i in range(6)],
        "wheels_10_spoke": [spoke(step * i / 10, thick=0.055, root=0.13) for i in range(10)],
        "wheels_mesh": [spoke(step * i / 12, lean, 0.03, 0.08) for i in range(12) for lean in (-0.30, 0.30)],
        "wheels_disc": [_disc(r, w, face)],
    }[part_id]
    hub = trimesh.creation.cylinder(radius=0.17 * r, height=0.24 * w, sections=36)
    hub.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    hub.apply_translation([face - 0.10 * w, 0, 0])
    return trimesh.util.concatenate([barrel, hub, *spokes])


def shape(part_id, manifest) -> trimesh.Trimesh:
    return {"spoiler_lip": spoiler_lip, "spoiler_ducktail": spoiler_ducktail, "spoiler_gt_wing": spoiler_gt_wing,
            "splitter_front": splitter_front, "skirts_side": skirts_side}[part_id](manifest)
