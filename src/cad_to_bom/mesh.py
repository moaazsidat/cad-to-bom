"""Read STL (binary or ASCII) and 3MF meshes without dependencies: bounding box, volume, and STL bytes for preview."""
import re
import struct
import xml.etree.ElementTree as ET
import zipfile

MESH_SUFFIXES = (".stl", ".3mf")


def triangles(path):
    """[(v0, v1, v2), ...] with each v an (x, y, z) tuple, in the file's units (mm for STL and 3MF from CAD)."""
    path = str(path)
    if path.lower().endswith(".3mf"):
        return _tri_3mf(path)
    with open(path, "rb") as f:
        data = f.read()
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + 50 * n == len(data):                           # binary STL
            return [(r[3:6], r[6:9], r[9:12]) for r in struct.iter_unpack("<12fH", data[84:84 + 50 * n])]
    vs = [tuple(map(float, m)) for m in re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)]
    return [tuple(vs[i:i + 3]) for i in range(0, len(vs) - 2, 3)]


def _tri_3mf(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.lower().endswith(".model"):
                continue
            root = ET.fromstring(z.read(name))
            for m in root.iter():
                if not m.tag.endswith("}mesh"):
                    continue
                verts = [(float(v.get("x")), float(v.get("y")), float(v.get("z")))
                         for v in m.iter() if v.tag.endswith("}vertex")]
                out += [(verts[int(t.get("v1"))], verts[int(t.get("v2"))], verts[int(t.get("v3"))])
                        for t in m.iter() if t.tag.endswith("}triangle")]
    return out


def stats(path):
    """{"bbox": [L, W, H] sorted largest first (mm), "volume_cm3": enclosed volume, "triangles": n}."""
    tris = triangles(path)
    if not tris:
        return {"bbox": None, "volume_cm3": 0.0, "triangles": 0}
    lo, hi = [float("inf")] * 3, [float("-inf")] * 3
    vol = 0.0
    for a, b, c in tris:
        for p in (a, b, c):
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
    ext = sorted((round(hi[i] - lo[i], 1) for i in range(3)), reverse=True)
    return {"bbox": ext, "volume_cm3": round(abs(vol) / 6 / 1000, 2), "triangles": len(tris)}


def stl_bytes(path):
    """The mesh as binary STL (3MF is converted; STL is returned as it is)."""
    if str(path).lower().endswith(".stl"):
        with open(path, "rb") as f:
            return f.read()
    tris = triangles(path)
    out = bytearray(b"cad-to-bom".ljust(80, b" ") + struct.pack("<I", len(tris)))
    for a, b, c in tris:
        out += struct.pack("<12fH", 0, 0, 0, *a, *b, *c, 0)
    return bytes(out)


def write_box_stl(path, sx, sy, sz):
    """A closed box as binary STL (used for the example project and tests)."""
    v = [(x * sx, y * sy, z * sz) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    out = bytearray(b"cad-to-bom".ljust(80, b" ") + struct.pack("<I", len(tris)))
    for t in tris:
        out += struct.pack("<12fH", 0, 0, 0, *v[t[0]], *v[t[1]], *v[t[2]], 0)
    with open(path, "wb") as f:
        f.write(out)
