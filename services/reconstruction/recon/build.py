"""Applies a build spec to a prepared model.

The spec is all we store for a person's car: a few hundred bytes of JSON. The
finished GLB can always be made again from the spec and the shared base model.
"""
import hashlib
import json
import re
from typing import Literal

import cv2
import numpy as np
import trimesh
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import parts
from .errors import ReconstructionError
from .gltf import Glb
from .prepare import _pieces

VERSION = 1  # raise when the output of build() changes, so old results are remade
Finish = Literal["gloss", "metallic", "satin", "matte", "chrome"]
# finish -> (metallic, roughness, clear coat)
FINISHES = {"gloss": (0.0, 0.35, 1.0), "metallic": (0.55, 0.38, 1.0), "satin": (0.35, 0.45, 0.0),
            "matte": (0.0, 0.8, 0.0), "chrome": (1.0, 0.06, 0.0)}


class Coat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hex: str
    finish: Finish = "gloss"

    @field_validator("hex")
    @classmethod
    def _hex(cls, v):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Use a colour such as #1A2B3C.")
        return v.upper()


class BuildSpec(BaseModel):
    """Everything that makes this car different from the base model.

    A missing value means "leave it as the base model has it".
    """
    model_config = ConfigDict(extra="forbid")
    paint: Coat | None = None
    rims: Coat | None = None
    tint: int | None = Field(None, ge=0, le=95, description="Window tint, percent of light blocked")
    carbon_hood: bool = False
    addons: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("addons")
    @classmethod
    def _addons(cls, v):
        unknown = [a for a in v if a not in parts.PARTS]
        if unknown:
            raise ValueError(f"Unknown add-on: {unknown[0]}.")
        kinds = [parts.PARTS[a][0] for a in v]
        if len(set(kinds)) != len(kinds):
            raise ValueError("Choose one add-on of each kind.")
        return sorted(v)


def build_id(model_id: str, model_hash: str, spec: BuildSpec) -> str:
    """Same car and same choices give the same id, so results can be reused."""
    text = json.dumps([VERSION, model_id, model_hash, spec.model_dump()], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def linear(hex_colour: str) -> list[float]:
    c = np.array([int(hex_colour[i : i + 2], 16) for i in (1, 3, 5)]) / 255
    return [round(float(x), 5) for x in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)]


def _use(glb, extension):
    used = glb.list("extensionsUsed")
    if extension not in used:
        used.append(extension)


def _coat(glb, material, coat: Coat):
    metal, rough, clear = FINISHES[coat.finish]
    pbr = material.setdefault("pbrMetallicRoughness", {})
    # The artist's textures would tint our colour, so they go.
    for key in ("baseColorTexture", "metallicRoughnessTexture"):
        pbr.pop(key, None)
    pbr.update(baseColorFactor=[*linear(coat.hex), 1.0], metallicFactor=metal, roughnessFactor=rough)
    ext = material.setdefault("extensions", {})
    ext.pop("KHR_materials_pbrSpecularGlossiness", None)
    ext.pop("KHR_materials_clearcoat", None)
    if clear:
        ext["KHR_materials_clearcoat"] = {"clearcoatFactor": clear, "clearcoatRoughnessFactor": 0.04}
        _use(glb, "KHR_materials_clearcoat")


def _weave(size=128) -> bytes:
    """A small tile of 2x2 twill carbon-fibre weave."""
    cells = 4
    y, x = np.mgrid[0:size, 0:size] * cells / size
    over = (np.floor(x) + np.floor(y)) % 4 < 2
    round_x, round_y = np.sin(np.pi * (x % 1)), np.sin(np.pi * (y % 1))
    grey = np.where(over, 26 + 34 * round_x, 14 + 20 * round_y)
    return cv2.imencode(".png", np.repeat(grey[..., None], 3, 2).astype(np.uint8))[1].tobytes()


class _Carbon:
    """Carbon fibre, made once per model and only if something needs it."""

    def __init__(self, glb):
        self.glb, self.index = glb, None

    def material(self):
        if self.index is None:
            tex = self.glb.add_texture(_weave())
            _use(self.glb, "KHR_materials_clearcoat")
            self.index = self.glb.add_material({
                "name": "rs_carbon", "doubleSided": True,
                "pbrMetallicRoughness": {"baseColorTexture": {"index": tex}, "metallicFactor": 0.2, "roughnessFactor": 0.45},
                "extensions": {"KHR_materials_clearcoat": {"clearcoatFactor": 1.0, "clearcoatRoughnessFactor": 0.05}},
            })
        return self.index

    def wrap(self, prim, points, normals):
        """Lays the weave on by projecting it along each point's main direction."""
        axis = np.argmax(np.abs(normals), 1)
        uv = np.choose(axis[:, None], [points[:, [2, 1]], points[:, [0, 2]], points[:, [0, 1]]])
        prim["attributes"]["TEXCOORD_0"] = self.glb.add_array(uv / 0.06)
        prim["material"] = self.material()


def _role(glb, prefix):
    return [m for m in glb.list("materials") if re.fullmatch(rf"rs_{prefix}(_\d+)?", m.get("name", ""))]


def _add_part(glb, carbon, car, part_id, mesh, material, parent=None, **placement):
    # Split sharp edges so flat faces stay flat and round ones stay round.
    mesh = trimesh.graph.smooth_shade(mesh, angle=np.radians(35))
    node = glb.add_mesh_node(f"rs_addon_{part_id}", [(mesh.vertices, mesh.vertex_normals, mesh.faces, 0)], car, **placement)
    prim = glb.json["meshes"][glb.json["nodes"][node]["mesh"]]["primitives"][0]
    if material == "carbon":
        carbon.wrap(prim, mesh.vertices, mesh.vertex_normals)
    else:
        prim["material"] = material
    return glb.json["nodes"][node]["mesh"]


def _fit_wheels(glb, carbon, car, part_id, manifest, spec):
    """Takes the original rims off and bolts ours on at the measured hubs."""
    old = {p.node for p in _pieces(glb) if re.fullmatch(r"rs_rims(_\d+)?", p.mat_name)}
    names = {i for i, m in enumerate(glb.list("materials")) if re.fullmatch(r"rs_rims(_\d+)?", m.get("name", ""))}
    for i in old:
        mesh = glb.json["meshes"][glb.json["nodes"][i]["mesh"]]
        rest = [p for p in mesh["primitives"] if p.get("material") not in names]
        if rest:
            glb.json["meshes"].append({**mesh, "primitives": rest})
            glb.json["nodes"][i]["mesh"] = len(glb.json["meshes"]) - 1
        else:
            del glb.json["nodes"][i]["mesh"]
    material = {"name": "rs_rims", "doubleSided": True}
    _coat(glb, material, spec.rims or Coat(hex="#8E9399", finish="metallic"))
    index, shared = glb.add_material(material), {}
    for hub in manifest["hubs"]:
        # The outer face points away from the car: +X on the left, -X on the right.
        turn = {} if hub["side"] == "L" else {"rotation": [0, 1, 0, 0]}
        key = (hub["rim_d"], hub["width"])
        if key not in shared:
            shape = parts.wheel(part_id, hub["rim_d"], hub["width"] * 0.98)
            shared[key] = _add_part(glb, carbon, car, part_id, shape, index, translation=hub["at"], **turn)
        else:
            glb.list("nodes").append({"name": f"rs_addon_{part_id}", "mesh": shared[key], "translation": hub["at"], **turn})
            glb.json["nodes"][car]["children"].append(len(glb.json["nodes"]) - 1)


def build(prepared: bytes, manifest: dict, spec: BuildSpec) -> bytes:
    glb = Glb(prepared)
    carbon = _Carbon(glb)
    car = next((i for i, n in enumerate(glb.list("nodes")) if n.get("name") == "rs_car"), None)
    if car is None:
        raise ReconstructionError("This model has not been prepared yet.")
    if spec.paint:
        for m in _role(glb, "paint") + _role(glb, "hood"):
            _coat(glb, m, spec.paint)
    if spec.rims:
        for m in _role(glb, "rims"):
            _coat(glb, m, spec.rims)
    if spec.tint is not None:
        for m in _role(glb, "glass"):
            pbr = m.setdefault("pbrMetallicRoughness", {})
            pbr["baseColorFactor"] = [0.01, 0.01, 0.012, round(max(spec.tint, 12) / 100, 3)]
            m["alphaMode"] = "BLEND"
    if spec.carbon_hood:
        for p in _pieces(glb):
            if re.fullmatch(r"rs_hood(_\d+)?", p.mat_name) and "NORMAL" in p.prim["attributes"]:
                n = trimesh.Trimesh(p.v, p.f, process=False).vertex_normals
                carbon.wrap(p.prim, p.v, n)
    for part_id in spec.addons:
        if not parts.fits(part_id, manifest):
            raise ReconstructionError(f"{parts.PARTS[part_id][1]} does not fit this model yet.")
        kind, _, finish = parts.PARTS[part_id]
        if kind == "wheels":
            _fit_wheels(glb, carbon, car, part_id, manifest, spec)
            continue
        material = "carbon"
        if finish == "paint":
            found = [i for i, m in enumerate(glb.list("materials")) if m.get("name") == "rs_paint"]
            material = found[0] if found else "carbon"
        _add_part(glb, carbon, car, part_id, parts.shape(part_id, manifest), material)
    return glb.to_bytes()
