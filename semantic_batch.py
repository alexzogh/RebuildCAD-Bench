"""Conservative, reference-assisted FreeCAD control mapping. Never an automatic score."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench as b


def choose(case, trials):
    labels = {"wall": "WallThickness", "fillet_radius": "CornerRadius"}
    keyword = (
        "Diameter" if "diameter" in case["control"] else labels.get(case["control"])
    )
    if not keyword:
        return []
    return sorted(
        {
            row["control"]
            for row in trials
            if abs(row["original_mm"] - case["mm"]) < 0.001
            and keyword in row["control"]
        }
    )


def correspondence(case, trials):
    values = {t["control"]: t["original_mm"] for t in trials}

    def matches(name, target):
        return abs(values.get("Dimensions." + name, float("inf")) - target) < 0.001

    mm = case["mm"]
    if (
        case["control"] == "outer_diameter"
        and matches("OuterDiameter", mm)
        and "Dimensions.WallThickness" in values
    ):
        return ["Dimensions.OuterDiameter@1,Dimensions.WallThickness@0.5"]
    if case["control"] == "radius" and matches("DomeRadius", mm):
        return ["Dimensions.DomeRadius"]
    if case["control"] == "depth":
        if matches("FloorThickness", values.get("Dimensions.Thickness", 0) - mm):
            return ["Dimensions.FloorThickness@-1"]
        if matches("StationZ2Rise", mm) and "Dimensions.Thickness" in values:
            return ["Dimensions.StationZ2Rise@1,Dimensions.Thickness@-1"]
    if case["control"] == "wall":
        if (
            matches("Cutout1StartX", mm)
            and matches("Cutout1StartY", mm)
            and all(
                matches("Cutout1" + k, values.get("Dimensions." + k, 0) - 2 * mm)
                for k in ("Length", "Width")
            )
        ):
            return [
                "Dimensions.Cutout1StartX,Dimensions.Cutout1StartY,Dimensions.Cutout1Length@-2,Dimensions.Cutout1Width@-2"
            ]
        if (
            matches("WallX1", mm)
            and matches("FloorZ1", mm)
            and matches("WallX2", values.get("Dimensions.Length", 0) - mm)
        ):
            return ["Dimensions.WallX1,Dimensions.FloorZ1,Dimensions.WallX2@-1"]
        if all(matches(k, mm) for k in ["FloorZ1", "WebGapX1", "WebGapX2"]):
            return ["Dimensions.FloorZ1,Dimensions.WebGapX1,Dimensions.WebGapX2"]
        if (
            matches("Boss1Width", mm)
            and matches("Thickness", mm)
            and "Dimensions.Boss1Height" in values
        ):
            return [
                "Dimensions.Boss1Width,Dimensions.Thickness,Dimensions.Boss1Height@-1"
            ]
    if case["control"] == "fin_height" and matches(
        "Thickness", mm + values.get("Dimensions.FloorZ1", -1)
    ):
        return ["Dimensions.Thickness@1"]
    return choose(case, trials)


def batch(pack, run, out, cad, jobs, fmt, affine=False):
    spec = b.validate(pack)
    data = b.read(run / "results.json")
    b.check(
        data["settings"]["pack"] == b.sha(pack / "manifest.json")
        and data["settings"]["native"]
        and fmt in data["settings"]["formats"],
        "Wrong run",
    )
    index = {r["case"]: r for r in data["rows"]}
    out.mkdir(parents=True)

    def one(case):
        key = case["id"] + "-" + fmt
        root = run / key
        result = dict(case=key, expected=case["control"], status="missing")
        if not index[key]["native"]:
            return result
        model = root / "job/model.FCStd"
        b.check(
            b.sha(model) == index[key]["artifacts"]["model.FCStd"],
            "Changed native output",
        )
        controls = (correspondence if affine else choose)(
            case, b.read(root / "native.json")["data"]["trials"]
        )
        if len(controls) != 1:
            return dict(result, status="unmapped")
        dest = out / key
        status = b.launch(
            [
                cad,
                b.HERE / "inspect_cad.py",
                "semantic",
                pack,
                case["id"],
                model,
                controls[0],
                dest,
            ],
            out,
            out / (key + ".log"),
            600,
        )
        if status not in ("error", "ok") or not (dest / "semantic.json").exists():
            return dict(result, status="error")
        return collect(case, fmt, b.read(dest / "semantic.json"))

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, spec["cases"]))
    report(data, rows, out / "summary.json", affine)


def collect(case, fmt, evidence):
    b.check(
        case["id"] == evidence["case"]
        and evidence["semantic"]["control"] == case["control"],
        "Wrong semantic evidence",
    )
    status = "pass" if evidence["passed"] else "fail"
    if len(evidence["trials"]) != 2:
        status = "error"
    return dict(
        case=case["id"] + "-" + fmt,
        expected=case["control"],
        control=evidence["control"],
        status=status,
        trials=[
            dict(
                target_mm=t["target_mm"],
                restored=t["restored"],
                volume_error=t["geometry"]["volume_error"],
                passed=t["geometry"]["pass"],
            )
            for t in evidence["trials"]
        ],
    )


def report(data, rows, dest, affine=False):
    from collections import Counter

    totals = Counter(r["status"] for r in rows)
    print(totals)
    b.write(
        dest,
        dict(
            tool=data["tool"],
            pack=data["settings"]["pack"],
            track="assisted-affine/1" if affine else "assisted-length-mapping/1",
            totals=totals,
            rows=rows,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ["pack", "run", "out"]:
        p.add_argument(k, type=lambda s: Path(s).resolve())
    p.add_argument("--cad-python", type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--format", default="stl")
    p.add_argument("--affine", action="store_true")
    a = p.parse_args()
    batch(a.pack, a.run, a.out, a.cad_python, a.jobs, a.format, a.affine)
