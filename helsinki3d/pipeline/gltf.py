"""A small glTF binary writer: triangles grouped by material, and instanced meshes (trees).

Positions come in as east, north, up (metres round the model's origin). Cesium turns glTF's +z towards the model's
forward axis (east), +x north and +y up, so (e, n, u) is written as (n, u, e).
"""
import json
import struct

import numpy as np


def _axes(a):
    a = np.asarray(a, np.float32)
    return np.column_stack([a[:, 1], a[:, 2], a[:, 0]])


class Mesh:
    """Triangles per material: positions, normals, uv and a vertex tint."""

    def __init__(self):
        self.parts = {}

    def add(self, mat, pos, nrm, uv, idx, tint=(1, 1, 1)):
        p = self.parts.setdefault(mat, dict(pos=[], nrm=[], uv=[], col=[], idx=[], n=0))
        k = len(pos)
        p["pos"].append(np.asarray(pos, np.float32))
        p["nrm"].append(np.broadcast_to(np.asarray(nrm, np.float32), (k, 3)))
        p["uv"].append(np.asarray(uv, np.float32))
        p["col"].append(np.broadcast_to(np.asarray(tint, np.float32), (k, 3)))
        p["idx"].append(np.asarray(idx, np.uint32).ravel() + p["n"])
        p["n"] += k

    def quad(self, mat, a, b, c, d, uv, tint=(1, 1, 1)):
        """Corners counter-clockwise seen from the outside; uv is (u0, v0, u1, v1) from a to c."""
        a, b, c, d = (np.asarray(p, np.float64) for p in (a, b, c, d))
        n = np.cross(b - a, d - a)
        n /= np.linalg.norm(n) or 1
        u0, v0, u1, v1 = uv
        self.add(mat, [a, b, c, d], n, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [0, 1, 2, 0, 2, 3], tint)

    def box(self, mat, c, u, w, half, h, tint=(1, 1, 1), bottom=True):
        """A box standing on c = (e, n, z), axes u and w (unit 2D vectors), half sizes (hu, hw), height h."""
        c = np.asarray(c, float)
        U, W = np.array([*u, 0.0]) * half[0], np.array([*w, 0.0]) * half[1]
        Z = np.array([0, 0, h])
        p = [c - U - W, c + U - W, c + U + W, c - U + W]
        for i in range(4):
            a, b = p[i], p[(i + 1) % 4]
            self.quad(mat, a, b, b + Z, a + Z, (0, 0, 1, 1), tint)
        self.quad(mat, *(q + Z for q in p), (0, 0, 1, 1), tint)
        if bottom:
            self.quad(mat, *p[::-1], (0, 0, 1, 1), tint)

    @property
    def triangles(self):
        return sum(sum(len(i) for i in p["idx"]) // 3 for p in self.parts.values())


def write_glb(path, mesh, materials, instanced=()):
    """materials: {name: glTF material dict with texture values given as image uris}.
    instanced: [(Mesh, translations [n, 3] e/n/u, yaw [n], scale [n, 3])]."""
    g = dict(asset=dict(version="2.0", generator="helsinki3d pipeline"), scene=0, scenes=[dict(nodes=[])], nodes=[],
             meshes=[], accessors=[], bufferViews=[], materials=[], textures=[], images=[],
             samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)])
    blob = bytearray()
    mats, imgs = {}, {}

    def acc(a, typ, target=None, bounds=False):
        a = np.ascontiguousarray(a)
        while len(blob) % 4:
            blob.append(0)
        v = dict(buffer=0, byteOffset=len(blob), byteLength=a.nbytes)
        if target:
            v["target"] = target
        g["bufferViews"].append(v)
        blob.extend(a.tobytes())
        d = dict(bufferView=len(g["bufferViews"]) - 1, count=len(a), type=typ,
                 componentType={"float32": 5126, "uint32": 5125, "uint8": 5121}[a.dtype.name])
        if a.dtype == np.uint8:
            d["normalized"] = True
        if bounds:
            d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
        g["accessors"].append(d)
        return len(g["accessors"]) - 1

    def tex(uri):
        if uri not in imgs:
            g["images"].append(dict(uri=uri))
            g["textures"].append(dict(sampler=0, source=len(g["images"]) - 1))
            imgs[uri] = len(g["textures"]) - 1
        return dict(index=imgs[uri])

    def material(name):
        if name not in mats:
            def walk(o):
                return {k: tex(v) if k.endswith("Texture") else walk(v) for k, v in o.items()} if isinstance(o, dict) else o
            g["materials"].append(dict(name=name, **walk(materials[name])))
            mats[name] = len(g["materials"]) - 1
        return mats[name]

    def add_mesh(m):
        prims = []
        for name, p in sorted(m.parts.items()):
            col = np.clip(np.concatenate(p["col"]) * 255, 0, 255).astype(np.uint8)
            col = np.column_stack([col, np.full(len(col), 255, np.uint8)])
            uv = np.concatenate(p["uv"]) * (1, -1) + (0, 1)                  # texture v runs down in glTF
            prims.append(dict(material=material(name), indices=acc(np.concatenate(p["idx"]), "SCALAR", 34963), attributes=dict(
                POSITION=acc(_axes(np.concatenate(p["pos"])), "VEC3", 34962, True),
                NORMAL=acc(_axes(np.concatenate(p["nrm"])), "VEC3", 34962),
                TEXCOORD_0=acc(uv.astype(np.float32), "VEC2", 34962), COLOR_0=acc(col, "VEC4", 34962))))
        g["meshes"].append(dict(primitives=prims))
        return len(g["meshes"]) - 1

    def node(**n):
        g["nodes"].append(n)
        g["scenes"][0]["nodes"].append(len(g["nodes"]) - 1)

    if mesh.parts:
        node(mesh=add_mesh(mesh))
    for m, t, yaw, s in instanced:
        if not len(t):
            continue
        yaw = np.asarray(yaw, np.float32)
        q = np.column_stack([np.zeros_like(yaw), np.sin(yaw / 2), np.zeros_like(yaw), np.cos(yaw / 2)])
        g["extensionsUsed"] = g["extensionsRequired"] = ["EXT_mesh_gpu_instancing"]
        node(mesh=add_mesh(m), extensions=dict(EXT_mesh_gpu_instancing=dict(attributes=dict(
            TRANSLATION=acc(_axes(t), "VEC3"), ROTATION=acc(q.astype(np.float32), "VEC4"),
            SCALE=acc(_axes(s), "VEC3")))))
    while len(blob) % 4:
        blob.append(0)
    g["buffers"] = [dict(byteLength=len(blob))]
    g = {k: v for k, v in g.items() if v != []}
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(blob)) + struct.pack("<I4s", len(j), b"JSON") + j
                     + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
