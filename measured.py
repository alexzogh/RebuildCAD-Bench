"""T-LESS reconstructed surfaces vs matched CAD meshes. FreeCAD Python."""

import argparse
from pathlib import Path

import numpy as np

import bench as b
import cad_worker as cad


def mesh(path):
    with path.open("rb") as f:
        b.check(
            f.readline().strip() == b"ply"
            and f.readline().strip() == b"format ascii 1.0",
            "Expected ASCII PLY",
        )
        sizes = {}
        for line in f:
            if line.startswith(b"element "):
                _, k, v = line.split()
                sizes[k] = int(v)
            if line.strip() == b"end_header":
                break
        pts = np.loadtxt(f, usecols=(0, 1, 2), max_rows=sizes[b"vertex"])
        faces = np.loadtxt(f, dtype=int, ndmin=2)
        b.check(
            faces.shape == (sizes[b"face"], 4)
            and (faces[:, 0] == 3).all()
            and np.isfinite(pts).all()
            and faces[:, 1:].min() >= 0
            and faces[:, 1:].max() < len(pts),
            "Bad mesh",
        )
        return pts[faces[:, 1:]]


def prepare(source, out):
    out.mkdir(parents=True)
    cases = []
    for i in range(1, 31):
        name = f"obj_{i:06}.ply"
        key = f"{i:03}-scan"
        job = out / key
        job.mkdir()
        ref = source / "models_cad" / name
        scan = source / "models_reconst" / name
        mesh(ref)
        np.save(job / "scan.npy", cad.sample(mesh(scan), 16384, 4200 + i))
        cases.append(
            dict(
                case=key,
                reference=b.sha(ref),
                reconstruction=b.sha(scan),
                input=b.sha(job / "scan.npy"),
            )
        )
    b.write(out / "pairs.json", dict(track="tless-reconstructed/1", cases=cases))


def score(source, inputs, outputs, dest):
    manifest = b.read(inputs / "pairs.json")
    rows = []
    b.check(len(manifest["cases"]) == 30, "Incomplete set")
    for i, c in enumerate(manifest["cases"], 1):
        ref = source / "models_cad" / f"obj_{i:06}.ply"
        key = f"{i:03}-scan"
        b.check(
            c["case"] == key
            and b.sha(ref) == c["reference"]
            and b.sha(inputs / key / "scan.npy") == c["input"],
            "Pair mismatch",
        )
        step = outputs / key / "model.step"
        row = dict(case=key, status="missing")
        if step.is_file():
            try:
                a = mesh(ref)
                shape = cad.checked(cad.Part.read(str(step)))
                t = cad.triangles(shape)
                row.update(
                    status="measured", output=b.sha(step), solids=len(shape.Solids)
                )
                for label, x, y in [("cad_to_step", a, t), ("step_to_cad", t, a)]:
                    ds = cad.distances(cad.sample(x, 384, 7629), y)
                    row[label] = dict(
                        max_mm=max(ds), p95_mm=float(np.percentile(ds, 95))
                    )
            except Exception as e:
                row.update(status="invalid", error=type(e).__name__)
        rows.append(row)
    b.write(
        dest,
        dict(track=manifest["track"], pairs=b.sha(inputs / "pairs.json"), rows=rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("inputs", type=Path)
    p.add_argument("--outputs", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    if a.outputs:
        b.check(a.report and not a.report.exists(), "Use a new --report path")
        score(a.source, a.inputs, a.outputs, a.report)
    else:
        prepare(a.source, a.inputs)
