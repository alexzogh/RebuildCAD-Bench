"""Optional diagnostics. Only run on trusted CAD files, using FreeCAD Python."""

import argparse
import math
import subprocess
from collections import Counter
from pathlib import Path

import bench as b
import cad_worker as c
from mechanical import design


def helix(edge):
    """Detect constant-pitch helices on spline edges in arbitrary 3D orientation."""
    if edge.Length < 0.1 or "Spline" not in type(edge.Curve).__name__:
        return False
    np = c.np
    pts = np.array([list(v) for v in edge.discretize(Number=49)])
    centered = pts - pts.mean(axis=0)
    _, _, vh = np.linalg.svd(centered, full_matrices=False)
    # Try the three principal axes (handles both tall and shallow helical coils).
    for axis_idx in (0, 2, 1):
        z_ax = vh[axis_idx]
        other = [vh[k] for k in range(3) if k != axis_idx]
        x = centered @ other[0]
        y = centered @ other[1]
        z = centered @ z_ax
        if np.ptp(z) < 0.1 or min(np.ptp(x), np.ptp(y)) < 0.1:
            continue
        cx, cy, _ = np.linalg.lstsq(
            np.column_stack((2 * x, 2 * y, np.ones_like(x))), x * x + y * y, rcond=None
        )[0]
        theta = np.unwrap(np.arctan2(y - cy, x - cx))
        if abs(theta[-1] - theta[0]) < 6.2 or np.ptp(np.hypot(x - cx, y - cy)) > 0.02:
            continue
        if float(np.max(np.abs(np.polyval(np.polyfit(theta, z, 1), theta) - z))) < 0.02:
            return True
    return False


def features(shape):
    counts = Counter()
    bores = Counter()
    for f in c.checked(shape).Faces:
        s = f.Surface
        kind = type(s).__name__
        if kind == "Plane":
            counts["planar"] += 1
            if len(f.Wires) > 1:
                counts["inner_loops"] += len(f.Wires) - 1
        elif kind == "Cylinder":
            u, v, *_ = f.ParameterRange
            if v - u < 2 * math.pi - 1e-5:
                kind = "cylindrical_arc"
            else:
                # Face orientation is relative to its underlying surface.
                # Classify the physical wall by its normal towards the axis.
                a, b, h, k = f.ParameterRange
                angle, z = (a + b) / 2, (h + k) / 2
                normal = f.normalAt(angle, z)
                radial = f.valueAt(angle, z) - s.Center
                kind = "bore" if normal.dot(radial) < 0 else "boss"
            counts[kind] += 1
            if kind == "bore":
                bores[round(s.Radius, 2)] += 1
            if kind == "cylindrical_arc" and abs(v - u - math.pi / 2) < 1e-4:
                counts["quarter_round"] += 1
        else:
            counts[kind.lower()] += 1
    counts["equal_bore_groups"] = sum(n >= 2 for n in bores.values())
    counts["helical_edges"] = sum(helix(e) for e in shape.Edges)
    np = c.np
    all_verts = np.array([list(v.Point) for v in shape.Vertexes]) if shape.Vertexes else np.zeros((0, 3))
    for f in shape.Faces:
        if type(f.Surface).__name__ != "Plane" or len(f.OuterWire.Edges) < 4 or not len(all_verts):
            continue
        n = f.normalAt(0, 0)
        n_vec = np.array([n.x, n.y, n.z], dtype=float)
        norm = float(np.linalg.norm(n_vec))
        if norm < 1e-9:
            continue
        n_vec /= norm
        f_verts = np.array([list(v.Point) for v in f.Vertexes])
        if not len(f_verts):
            continue
        # Project solid and face vertices onto the face's outward normal.
        solid_h = all_verts @ n_vec
        face_h = float(np.mean(f_verts @ n_vec))
        if face_h >= float(solid_h.max()) - 0.01:
            continue
        # Build orthonormal in-plane basis (u, v) aligned with the face's own edge
        # so recessed-floor detection is rotation-invariant without misclassifying walls.
        u_vec = None
        for edge in f.OuterWire.Edges:
            ev = [v.Point for v in edge.Vertexes]
            if len(ev) >= 2:
                d = np.array([ev[1].x - ev[0].x, ev[1].y - ev[0].y, ev[1].z - ev[0].z], dtype=float)
                d = d - float(np.dot(d, n_vec)) * n_vec
                dn = float(np.linalg.norm(d))
                if dn > 1e-6:
                    u_vec = d / dn
                    break
        if u_vec is None:
            ref_vec = np.array([1.0, 0.0, 0.0]) if abs(n_vec[0]) < 0.8 else np.array([0.0, 1.0, 0.0])
            u_vec = np.cross(n_vec, ref_vec)
            u_vec /= np.linalg.norm(u_vec)
        v_vec = np.cross(n_vec, u_vec)
        su, sv = all_verts @ u_vec, all_verts @ v_vec
        fu, fv = f_verts @ u_vec, f_verts @ v_vec
        if (
            float(fu.min()) > float(su.min()) + 0.01
            and float(fu.max()) < float(su.max()) - 0.01
            and float(fv.min()) > float(sv.min()) + 0.01
            and float(fv.max()) < float(sv.max()) - 0.01
        ):
            counts["pocket_floor"] += 1
    return +counts


def feature_report(pack, run, dest):
    data = b.read(run / "results.json")
    spec = b.validate(pack)
    b.check(b.sha(pack / "manifest.json") == data["settings"]["pack"], "Wrong pack")
    expected = matched = found = 0
    rows = []
    indexed = {r["case"]: r for r in data["rows"]}
    for case in spec["cases"]:
        ref = features(c.Part.read(str(pack / case["id"] / "reference.step")))
        for fmt in data["settings"]["formats"]:
            key = case["id"] + "-" + fmt
            step = run / key / "job/model.step"
            actual = Counter()
            status = "missing"
            digest = indexed[key]["artifacts"].get("model.step")
            if digest:
                b.check(step.is_file() and b.sha(step) == digest, "Output changed")
                try:
                    actual = features(c.Part.read(str(step)))
                    status = "ok"
                except Exception:
                    status = "invalid"
            overlap = sum((actual & ref).values())
            rows.append(
                dict(
                    case=key,
                    expected=ref,
                    actual=actual,
                    matched=overlap,
                    status=status,
                )
            )
            expected += sum(ref.values())
            found += sum(actual.values())
            matched += overlap
    b.write(
        dest,
        dict(
            pack=data["settings"]["pack"],
            tool=data["tool"],
            rows=rows,
            recall=matched / expected,
            precision=matched / found if found else None,
        ),
    )


def semantic(pack, key, model, control, dest, engine, python):
    spec = b.validate(pack)
    b.check(key.isdigit() and 1 <= int(key) <= len(spec["cases"]), "Unknown case")
    index = int(key) - 1
    case = spec["cases"][index]
    original, meta = design(index, spec["seed"])
    b.check(all(meta[k] == case[k] for k in meta), "Unknown fixture")
    baseline = c.Part.read(str(pack / case["id"] / "reference.step"))
    b.check(c.compare(baseline, original)["pass"], "Generator drift")
    dest.mkdir(parents=True)
    doc = None
    result = dict(
        engine=engine,
        case=case["id"],
        control=control,
        semantic=meta,
        model=b.sha(model),
        pack=b.sha(pack / "manifest.json"),
        trials=[],
        passed=False,
    )
    try:
        if engine == "freecad":
            doc = c.App.openDocument(str(model.resolve()))
            # A mapped control may be an affine combination. Ratios express
            # change in each CAD length per millimetre of reference change.
            bindings = []
            for token in control.split(","):
                ref, sep, ratio = token.partition("@")
                name, prop = ref.split(".")
                obj = doc.getObject(name)
                b.check(
                    obj and obj.getTypeIdOfProperty(prop) == "App::PropertyLength",
                    "Expected a length",
                )
                initial = getattr(obj, prop).Value
                slope = float(ratio) if sep else initial / meta["mm"]
                b.check(math.isfinite(slope) and slope != 0, "Invalid slope")
                bindings.append((obj, prop, initial, slope))
            b.check(
                len({(obj.Name, prop) for obj, prop, *_ in bindings}) == len(bindings),
                "Duplicate control",
            )
            start = meta["mm"]

            def rebuild(value, label):
                if label != "base":
                    for obj, prop, initial, slope in bindings:
                        setattr(obj, prop, initial + slope * (value - start))
                return c.body_shape(doc)
        else:
            b.check(python, "Set --python to the CAD interpreter")
            start = meta["mm"]

            def rebuild(value, label):
                path = dest / (label + ".step")
                subprocess.run(
                    [
                        python,
                        Path(__file__).with_name("script_cad.py"),
                        engine,
                        model.resolve(),
                        control,
                        str(value) if label != "base" else "default",
                        path.resolve(),
                    ],
                    check=True,
                    timeout=120,
                )
                return c.checked(c.Part.read(str(path)))

        result["baseline"] = c.compare(baseline, rebuild(start, "base"))
        b.check(result["baseline"]["pass"], "Baseline mismatch")
        for label, factor in [("minus", 0.95), ("plus", 1.05)]:
            target, _ = design(index, spec["seed"], factor)
            measurement = c.compare(target, rebuild(start * factor, label))
            restored = c.compare(baseline, rebuild(start, "restore-" + label))
            result["trials"].append(
                dict(
                    target_mm=meta["mm"] * factor,
                    geometry=measurement,
                    restored=restored["pass"],
                )
            )
        result["passed"] = all(
            t["restored"] and t["geometry"]["pass"] for t in result["trials"]
        )
    finally:
        if doc:
            c.App.closeDocument(doc.Name)
        b.write(dest / "semantic.json", result)
    return result["passed"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="mode", required=True)
    for mode in ("features", "semantic"):
        p = sub.add_parser(mode)
        p.add_argument("pack", type=Path)
        if mode == "features":
            p.add_argument("run", type=Path)
        else:
            p.add_argument("key")
            p.add_argument("model", type=Path)
            p.add_argument("control")
            p.add_argument(
                "--engine",
                choices=["freecad", "cadquery", "build123d"],
                default="freecad",
            )
            p.add_argument("--python")
        p.add_argument("dest", type=Path)
    args = vars(cli.parse_args())
    if args.pop("mode") == "features":
        feature_report(**args)
    elif not semantic(**args):
        raise SystemExit(1)
