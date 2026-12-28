"""Reads and edits GLB files directly.

3D libraries tend to flatten part names and materials when they re-save a file.
Those are exactly what makes a car modifiable, so we edit the file's own JSON
and leave everything we do not touch byte for byte as it was.
"""
import json
import struct

import numpy as np

from .errors import ReconstructionError

_DTYPE = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_UNSUPPORTED = {"KHR_draco_mesh_compression", "EXT_meshopt_compression"}


class Glb:
    def __init__(self, data: bytes):
        try:
            magic, version, _ = struct.unpack_from("<4sII", data)
            if magic != b"glTF" or version != 2:
                raise ValueError("not a glTF 2.0 binary")
            pos, chunks = 12, {}
            while pos + 8 <= len(data):
                size, kind = struct.unpack_from("<I4s", data, pos)
                chunks.setdefault(kind, data[pos + 8 : pos + 8 + size])
                pos += 8 + size
            self.json = json.loads(chunks[b"JSON"])
        except Exception as exc:
            raise ReconstructionError("This is not a valid .glb file.") from exc
        packed = _UNSUPPORTED & set(self.json.get("extensionsUsed", []))
        if packed:
            raise ReconstructionError(f"The model uses {', '.join(packed)}. Export it again without compression.")
        self.bin = bytearray(chunks.get(b"BIN\0", b""))
        if any("uri" in b for b in self.json.get("buffers", [])):
            raise ReconstructionError("The model points to other files. Export it as one self-contained .glb.")

    @classmethod
    def empty(cls) -> "Glb":
        g = cls.__new__(cls)
        g.json = {"asset": {"version": "2.0", "generator": "rideswg"}, "scene": 0, "scenes": [{"nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": []}
        g.bin = bytearray()
        return g

    # ---- reading ----------------------------------------------------------
    def list(self, key: str) -> list:
        return self.json.setdefault(key, [])

    def read(self, accessor: int) -> np.ndarray:
        a = self.json["accessors"][accessor]
        if "sparse" in a or "bufferView" not in a:
            raise ReconstructionError("The model uses sparse data, which is not supported.")
        dtype, width = np.dtype(_DTYPE[a["componentType"]]), _WIDTH[a["type"]]
        view = self.json["bufferViews"][a["bufferView"]]
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = view.get("byteStride") or dtype.itemsize * width
        raw = np.ndarray((a["count"], width), dtype, bytes(self.bin[start : start + stride * a["count"]]).ljust(
            stride * a["count"], b"\0"), strides=(stride, dtype.itemsize))
        return raw.copy()

    def local(self, node: dict) -> np.ndarray:
        if "matrix" in node:
            return np.array(node["matrix"], float).reshape(4, 4).T
        m = np.eye(4)
        x, y, z, w = node.get("rotation", (0, 0, 0, 1))
        m[:3, :3] = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]) * np.array(node.get("scale", (1, 1, 1)))
        m[:3, 3] = node.get("translation", (0, 0, 0))
        return m

    def walk(self):
        """Yields (node index, world matrix, "parent/child" path) for the scene."""
        nodes = self.list("nodes")
        stack = [(n, np.eye(4), "") for n in reversed(self.json["scenes"][self.json.get("scene", 0)]["nodes"])]
        while stack:
            i, parent, path = stack.pop()
            world = parent @ self.local(nodes[i])
            path = f"{path}/{nodes[i].get('name', i)}"
            yield i, world, path
            stack.extend((c, world, path) for c in reversed(nodes[i].get("children", [])))

    def primitives(self):
        """Yields (node index, primitive dict, world matrix, path)."""
        for i, world, path in self.walk():
            node = self.json["nodes"][i]
            if "mesh" in node:
                for prim in self.json["meshes"][node["mesh"]]["primitives"]:
                    if prim.get("mode", 4) == 4:
                        yield i, prim, world, path

    def triangles(self, prim, world):
        v = self.read(prim["attributes"]["POSITION"]).astype(float) @ world[:3, :3].T + world[:3, 3]
        f = self.read(prim["indices"]).reshape(-1, 3).astype(np.int64) if "indices" in prim else np.arange(len(v)).reshape(-1, 3)
        return v, f

    # ---- writing ----------------------------------------------------------
    def _view(self, raw: bytes, target=None) -> int:
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(raw)}
        if target:
            view["target"] = target
        self.bin.extend(raw)
        self.list("bufferViews").append(view)
        return len(self.json["bufferViews"]) - 1

    def add_array(self, values: np.ndarray, index=False) -> int:
        values = np.asarray(values, np.uint32 if index else np.float32)
        a = {"bufferView": self._view(values.tobytes(), 34963 if index else 34962), "count": len(values.reshape(-1)) if index else len(values),
             "componentType": 5125 if index else 5126, "type": "SCALAR" if index else {2: "VEC2", 3: "VEC3"}[values.shape[1]]}
        if not index:
            a["min"], a["max"] = values.min(0).tolist(), values.max(0).tolist()
        self.list("accessors").append(a)
        return len(self.json["accessors"]) - 1

    def add_texture(self, png: bytes) -> int:
        self.list("images").append({"mimeType": "image/png", "bufferView": self._view(png)})
        self.list("samplers").append({"wrapS": 10497, "wrapT": 10497, "magFilter": 9729, "minFilter": 9987})
        self.list("textures").append({"source": len(self.json["images"]) - 1, "sampler": len(self.json["samplers"]) - 1})
        return len(self.json["textures"]) - 1

    def add_material(self, material: dict) -> int:
        self.list("materials").append(material)
        return len(self.json["materials"]) - 1

    def add_mesh_node(self, name, parts, parent: int, **placement) -> int:
        """`parts` is a list of (vertices, normals, faces, material index)."""
        prims = [{"attributes": {"POSITION": self.add_array(v), "NORMAL": self.add_array(n)},
                  "indices": self.add_array(f.reshape(-1), index=True), "material": m} for v, n, f, m in parts]
        self.list("meshes").append({"name": name, "primitives": prims})
        self.list("nodes").append({"name": name, "mesh": len(self.json["meshes"]) - 1, **placement})
        i = len(self.json["nodes"]) - 1
        self.json["nodes"][parent].setdefault("children", []).append(i)
        return i

    def to_bytes(self) -> bytes:
        out = {k: v for k, v in self.json.items() if v != []}
        self.bin.extend(b"\0" * (-len(self.bin) % 4))
        out["buffers"] = [{"byteLength": len(self.bin)}]
        head = json.dumps(out, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        total = 28 + len(head) + len(self.bin)
        return b"".join([struct.pack("<4sII", b"glTF", 2, total), struct.pack("<I4s", len(head), b"JSON"), head,
                         struct.pack("<I4s", len(self.bin), b"BIN\0"), bytes(self.bin)])
