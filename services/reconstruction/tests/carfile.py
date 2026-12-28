"""A small made-up car file with the same traps as real downloads.

The rims and the dashboard share one "black" material, the file is in odd units,
and it faces sideways. No third-party model is stored in this repository.
"""
import numpy as np
import trimesh

from recon.gltf import Glb


def make(tmp_scale=37.0) -> bytes:
    g = Glb.empty()
    def mat(name, rgba, **kw):
        return g.add_material({"name": name, "pbrMetallicRoughness": {"baseColorFactor": rgba}, **kw})

    body, black = mat("acme_body", [.8, .8, .8, 1]), mat("acme_black", [.01, .01, .01, 1])
    rubber, glass = mat("tire_rubber", [.02] * 3 + [1]), mat("acme_glass", [.1, .1, .1, .3], alphaMode="BLEND")
    g.list("nodes").append({"name": "Scene", "scale": [tmp_scale] * 3, "rotation": [0, np.sin(np.pi / 4), 0, np.cos(np.pi / 4)]})
    g.json["scenes"][0]["nodes"] = [0]

    def add(name, mesh, m):
        mesh = trimesh.graph.smooth_shade(mesh, angle=0.5)
        g.add_mesh_node(name, [(mesh.vertices, mesh.vertex_normals, mesh.faces, m)], 0)

    def box(name, lo, hi, m):
        b = trimesh.creation.box(np.subtract(hi, lo))
        b.apply_translation(np.add(lo, hi) / 2)
        add(name, b, m)

    # Metres, nose at +Z, before the odd scale and turn above.
    box("acme_bodyshell", [-.9, .25, -2.2], [.9, .8, 1.0], body)
    box("acme_hood", [-.9, .25, 1.0], [.9, .78, 2.0], body)
    box("acme_front_bumper", [-.9, .2, 2.0], [.9, .7, 2.2], body)
    box("acme_roof", [-.65, 1.25, -1.0], [.65, 1.3, .3], body)
    box("acme_windscreen", [-.65, .8, -1.0], [.65, 1.25, .5], glass)
    box("acme_headlight_glass", [.5, .5, 2.2], [.8, .6, 2.22], glass)
    box("acme_dashboard", [-.6, .6, .3], [.6, .75, .5], black)
    box("acme_steeringwheel", [.3, .8, .1], [.5, 1.0, .15], black)
    for side in (-1, 1):
        for end, z in (("front", 1.35), ("rear", -1.35)):
            for name, r, m in (("tire", .33, rubber), ("wheel", .23, black)):
                c = trimesh.creation.cylinder(radius=r, height=.22 if m == rubber else .23, sections=32)
                c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
                c.apply_translation([side * .82, .33, z])
                add(f"{name}_{end}_{'l' if side > 0 else 'r'}", c, m)
    return g.to_bytes()
