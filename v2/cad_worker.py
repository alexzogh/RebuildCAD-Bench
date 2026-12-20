"""Isolated CAD operations. Invoke through bench.py using FreeCAD Python."""

import json
import math
import re
import sys
from pathlib import Path

import FreeCAD as App
import numpy as np
import Part

V = App.Vector


def fixtures():
    # Dimensions are millimetres. Use new constructions, never vendor files.
    plate = Part.makeBox(82, 50, 8)
    for x in (10, 72):
        for y in (9, 41):
            plate = plate.cut(Part.makeCylinder(3, 10, V(x, y, -1)))
    yield "bolt-plate", plate
    ring = Part.makeCylinder(26, 11).fuse(Part.makeCylinder(17, 15, V(0, 0, 11)))
    yield "stepped-hub", ring.cut(Part.makeCylinder(7, 28, V(0, 0, -1)))
    stock = Part.makeBox(60, 42, 19)
    pocket = Part.makeBox(44, 26, 15, V(8, 8, 7)).cut(
        Part.makeCylinder(6, 17, V(30, 21, 6))
    )
    yield "island-pocket", stock.cut(pocket)
    yield (
        "hollow-rail",
        Part.makeBox(45, 31, 78).cut(Part.makeBox(39, 25, 80, V(3, 3, -1))),
    )
    blank = Part.makeCylinder(22, 23)
    yield (
        "rounded-cap",
        blank.makeFillet(3, [e for e in blank.Edges if e.BoundBox.ZMin > 22.9]),
    )
    yield (
        "tapered-boss",
        Part.makeCylinder(25, 15).fuse(Part.makeCone(25, 14, 9, V(0, 0, 15))),
    )
    yield "quarter-bend", Part.makeTorus(35, 6, V(), V(0, 0, 1), 0, 360, 90)
    yield "pair", Part.makeCompound([plate, ring.translated(V(125, 25, 0))])


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def checked(shape):
    require(
        not shape.isNull() and shape.isValid() and len(shape.Solids) > 0,
        "No valid solid",
    )
    require(sum(len(x.Faces) for x in shape.Solids) == len(shape.Faces), "Loose faces")
    require(all(s.Volume > 0 and s.isClosed() for s in shape.Solids), "Invalid volume")
    return shape


def triangles(shape):
    pts, faces = shape.tessellate(0.015)
    return np.array([list(p) for p in pts])[np.asarray(faces, dtype=int)]


def sample(tri, count, seed):
    rng = np.random.default_rng(seed)
    a, b, c = tri.transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    ids = rng.choice(len(tri), count, p=areas / areas.sum())
    s, t = rng.random((2, count, 1))
    return a[ids] + np.sqrt(s) * ((1 - t) * (b[ids] - a[ids]) + t * (c[ids] - a[ids]))


def build(root, source):
    if source:
        inputs = sorted(
            f for f in Path(source).iterdir() if f.suffix.lower() in {".step", ".stp"}
        )
        parts = ((f.stem, Part.read(str(f))) for f in inputs)
    else:
        parts = fixtures()
    names = []
    for i, (name, shape) in enumerate(parts, 1):
        folder = root / f"{i:03}"
        folder.mkdir()
        checked(shape).exportStep(str(folder / "reference.step"))
        # OCCT writes a wall-clock value in FILE_NAME. Normalize only
        # the header of these newly exported benchmark references.
        ref = folder / "reference.step"
        header, section = ref.read_bytes().split(b"ENDSEC;", 1)
        header = re.sub(
            rb"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}", b"2000-01-01T00:00:00", header
        )
        ref.write_bytes(header + b"ENDSEC;" + section)
        tri = triangles(checked(Part.read(str(ref))))
        records = np.zeros(len(tri), dtype="3<f4,(3,3)<f4,<u2")
        records["f1"] = tri
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        records["f0"] = n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-15)
        (folder / "input.stl").write_bytes(
            bytes(80) + len(tri).to_bytes(4, "little") + records.tobytes()
        )
        pts = sample(tri, 16384, 3100 + i)
        np.save(folder / "input.npy", pts)
        np.savetxt(folder / "input.xyz", pts, fmt="%.17g")
        names.append(name)
    require(names, "No STEP inputs")
    return names


def distances(points, tri):
    """Closest point on any edge or inside a triangular face, in mm."""

    def dot(x, y):
        return np.einsum("ij,ij->i", x, y)

    a, b, c = tri.transpose(1, 0, 2)
    vertices = (a, b, c)
    edges = (b - a, c - b, a - c)
    normal = np.cross(edges[0], edges[1])
    length = dot(normal, normal)
    denom = np.maximum(length, 1e-300)
    edge2 = [np.maximum(dot(e, e), 1e-300) for e in edges]
    sides = [np.cross(normal, e) for e in edges]
    out = []
    for p in points:
        inside = length > 0
        best = np.full(len(a), np.inf)
        for v, e, s, d in zip(vertices, edges, sides, edge2):
            delta = p - v
            inside &= dot(delta, s) >= 0
            diff = delta - np.clip(dot(delta, e) / d, 0, 1)[:, None] * e
            best = np.minimum(best, dot(diff, diff))
        best[inside] = dot(p - a, normal)[inside] ** 2 / denom[inside]
        out.append(math.sqrt(float(best.min())))
    return out


def directed(a, b, protocol="rebuildcad/1"):
    # Compare to the *boundary*, including samples inside the other solid.
    # Solid distance would silently give zeros for interior points.
    boundary = triangles(b)
    tri = triangles(a)
    if protocol == "rebuildcad/2":
        cloud = sample(tri, 10000, 7629)
        per_face = []
        for idx, face in enumerate(a.Faces):
            ftri = triangles(face)
            if len(ftri):
                per_face.append(sample(ftri, 16, 9100 + idx))
        pts = np.vstack([cloud, *per_face]) if per_face else cloud
    else:
        cloud = sample(tri, 384, 7629)
        corners = np.unique(tri.reshape(-1, 3), axis=0)
        if len(corners) > 128:
            corners = corners[np.linspace(0, len(corners) - 1, 128, dtype=int)]
        pts = np.vstack([cloud, corners])
    ds = distances(pts, boundary)
    return {
        "max_mm": max(ds),
        "p95_mm": float(np.percentile(ds, 95)),
        "samples": len(ds),
    }


def compare(a, b, protocol=None):
    import os

    proto = protocol or os.environ.get("REBUILDCAD_PROTOCOL", "rebuildcad/1")
    checked(a)
    checked(b)
    result = {
        "expected_solids": len(a.Solids),
        "actual_solids": len(b.Solids),
        "volume_error": abs(b.Volume / a.Volume - 1),
        "area_error": abs(b.Area / a.Area - 1),
        "forward": directed(a, b, proto),
        "reverse": directed(b, a, proto),
    }
    result["pass"] = (
        len(a.Solids) == len(b.Solids)
        and max(result["volume_error"], result["area_error"]) <= 0.01
        and max(result[k]["max_mm"] for k in ("forward", "reverse")) <= 0.1
    )
    return result


def body_shape(doc):
    doc.recompute()
    bodies = doc.findObjects("PartDesign::Body")
    require(
        bodies and all("Invalid" not in obj.State for obj in doc.Objects),
        "Missing or broken body",
    )
    for body in bodies:
        checked(body.Shape)
    return checked(Part.makeCompound([b.Shape for b in bodies]))


def fingerprint(shape):
    # Cached tessellations can inflate a bounding box. Area moments also
    # detect symmetric hole motion that preserves volume and centroid.
    return sorted(
        (
            s.Volume,
            s.Area,
            *list(s.CenterOfMass),
            *(sum(f.Area * f.CenterOfMass[k] ** 2 for f in s.Faces) for k in range(3)),
        )
        for s in shape.Solids
    )


def same(a, b):
    return len(a) == len(b) and np.allclose(a, b, rtol=1e-8, atol=1e-7)


def _discover_controls(doc):
    """Discover independent length controls across VarSet, Spreadsheet, and named Sketches."""
    controls = []
    for obj in doc.findObjects("App::VarSet"):
        bound = {path for path, _ in obj.ExpressionEngine}
        for prop in sorted(obj.PropertiesList):
            if prop in bound or obj.getTypeIdOfProperty(prop) != "App::PropertyLength":
                continue
            controls.append(
                (
                    "varset",
                    obj.Name + "." + prop,
                    getattr(obj, prop).Value,
                    lambda v, o=obj, p=prop: setattr(o, p, v),
                    lambda o=obj, p=prop: getattr(o, p).Value,
                )
            )
    for sheet in doc.findObjects("Spreadsheet::Sheet"):
        for prop in sorted(sheet.PropertiesList):
            if prop in ("Label", "Label2", "ExpressionEngine", "cells"):
                continue
            cell = sheet.getCellFromAlias(prop) if hasattr(sheet, "getCellFromAlias") else None
            if not cell:
                continue
            raw = sheet.getContents(cell)
            if str(raw).startswith("="):
                continue
            val = getattr(sheet, prop, None)
            num = getattr(val, "Value", val)
            if isinstance(num, (int, float)) and num > 0:
                controls.append(
                    (
                        "spreadsheet",
                        sheet.Name + "." + prop,
                        float(num),
                        lambda v, s=sheet, c=cell: s.set(c, f"{v:.12g}"),
                        lambda s=sheet, p=prop: float(
                            getattr(getattr(s, p), "Value", getattr(s, p))
                        ),
                    )
                )
    datum_types = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter"}
    for sk in doc.findObjects("Sketcher::SketchObject"):
        bound = {path for path, _ in sk.ExpressionEngine}
        for idx, con in enumerate(getattr(sk, "Constraints", [])):
            name = getattr(con, "Name", "")
            if (
                not name
                or con.Type not in datum_types
                or f"Constraints[{idx}]" in bound
                or f"Constraints.{name}" in bound
                or getattr(con, "Driving", True) is False
            ):
                continue
            val = float(con.Value)
            if val <= 0:
                continue
            controls.append(
                (
                    "sketch",
                    sk.Name + "." + name,
                    val,
                    lambda v, s=sk, i=idx: s.setDatum(i, v),
                    lambda s=sk, i=idx: float(s.Constraints[i].Value),
                )
            )
    return controls


def edit(doc, shape):
    original = fingerprint(shape)

    def topology(s):
        return (len(s.Solids), len(s.Faces), len(s.Edges), len(s.Vertexes))

    counts = topology(shape)
    results = []
    for kind, label, start, setter, getter in _discover_controls(doc):
        for sign in (-1, 1):
            target = start * (1 + sign * 0.05)
            row = {
                "control": label,
                "container": kind,
                "original_mm": start,
                "target_mm": target,
                "pass": False,
            }
            try:
                setter(target)
                new = body_shape(doc)
                row["active"] = not same(original, fingerprint(new))
                row["stable_topology"] = counts == topology(new)
                row["pass"] = (
                    row["active"]
                    and row["stable_topology"]
                    and math.isclose(getter(), target)
                )
            except Exception as err:  # noqa: BLE001 - CAD bindings raise vendor-specific errors
                row["reason"] = type(err).__name__
            finally:
                setter(start)
                restored = body_shape(doc)
                require(
                    same(original, fingerprint(restored))
                    and topology(restored) == counts
                    and math.isclose(getter(), start),
                    "Restoration failed",
                )
            results.append(row)
    return results


def native(reference, path):
    doc = App.openDocument(str(path))
    try:
        shape = body_shape(doc)
        result = compare(Part.read(str(reference)), shape)
        require(result["pass"], "Native shape differs from reference")
        sketches = doc.findObjects("Sketcher::SketchObject")
        result["sketches"] = len(sketches)
        result["fully_constrained"] = bool(sketches) and all(
            s.FullyConstrained for s in sketches
        )
        result["trials"] = edit(doc, shape)
        result["pass"] = (
            result["fully_constrained"]
            and bool(result["trials"])
            and all(t["pass"] for t in result["trials"])
        )
        return result
    finally:
        App.closeDocument(doc.Name)


if __name__ == "__main__":
    mode, a, b, dest = sys.argv[1:]
    if mode == "probe":
        data = True
    elif mode == "build":
        data = build(Path(a), b)
    elif mode == "native":
        data = native(a, Path(b))
    elif mode == "score":
        data = compare(Part.read(a), Part.read(b))
    else:
        raise ValueError(mode)
    Path(dest).write_text(
        json.dumps(
            {"freecad": ".".join(App.Version()[:3]), "data": data}, allow_nan=False
        )
    )
