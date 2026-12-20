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
    """Detect constant-pitch Z helices on spline edges (a thread cue)."""
    if edge.Length < 0.1 or "Spline" not in type(edge.Curve).__name__:
        return False
    np = c.np
    pts = np.array([list(v) for v in edge.discretize(Number=49)])
    x, y, z = pts.T
    if np.ptp(z) < 0.1 or min(np.ptp(x), np.ptp(y)) < 0.1:
        return False
    cx, cy, _ = np.linalg.lstsq(
        np.column_stack((2 * x, 2 * y, np.ones_like(x))), x * x + y * y, rcond=None
    )[0]
    theta = np.unwrap(np.arctan2(y - cy, x - cx))
    if abs(theta[-1] - theta[0]) < 6.2 or np.ptp(np.hypot(x - cx, y - cy)) > 0.02:
        return False
    return bool(np.max(np.abs(np.polyval(np.polyfit(theta, z, 1), theta) - z)) < 0.02)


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
    z = shape.BoundBox
    for f in shape.Faces:
        if (
            type(f.Surface).__name__ == "Plane"
            and f.normalAt(0, 0).z > 0.999
            and f.BoundBox.ZMax < z.ZMax - 0.01
            and len(f.OuterWire.Edges) >= 4
        ):
            # Recess floor has raised material beyond all four sides.
            a = f.BoundBox
            if (
                a.XMin > z.XMin + 0.01
                and a.XMax < z.XMax - 0.01
                and a.YMin > z.YMin + 0.01
                and a.YMax < z.YMax - 0.01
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
