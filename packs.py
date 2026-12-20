"""Build and distribute benchmark inputs without exposing holdout references."""

import argparse
import secrets
import shutil
import subprocess
import zipfile
from pathlib import Path

import numpy as np

import bench as b


def degrade(pts, seed, noise=0.035, retain=0.75, density=0.5, outliers=0.01):
    b.check(
        0 < retain <= 1
        and 0 < density <= 1
        and 0 <= noise < np.inf
        and 0 <= outliers < 1,
        "Invalid degradation",
    )
    rng = np.random.default_rng(seed)
    crop = pts[np.argsort(pts @ rng.normal(size=3))[: max(1, int(len(pts) * retain))]]
    clean = crop[rng.choice(len(crop), max(1, int(len(crop) * density)), replace=False)]
    dirty = clean + rng.normal(0, noise, size=clean.shape)
    count = int(len(dirty) * outliers)
    dirty[:count] = rng.uniform(pts.min(axis=0), pts.max(axis=0), (count, 3))
    return dirty


def derive(src, out, n=None, params=None):
    pack = b.validate(src)
    out.mkdir(parents=True)
    if n:
        b.check(
            n <= len(pack["cases"]) and pack["suite"] == "mechanical-500",
            "Expected Mechanical-500",
        )
        pack["cases"] = pack["cases"][:n]
        pack["suite"] = "mechanical-" + str(n)
    if params:
        pack.update(
            suite=pack["suite"] + "-degraded", degradation=params, cloud_points=None
        )
    for case in pack["cases"]:
        dest = out / case["id"]
        dest.mkdir()
        for name in case["files"]:
            shutil.copyfile(src / case["id"] / name, dest / name)
        if params:
            pts = degrade(np.load(dest / "input.npy"), int(case["id"]), **params)
            np.save(dest / "input.npy", pts)
            np.savetxt(dest / "input.xyz", pts, fmt="%.17g")
            for name in ("input.npy", "input.xyz"):
                case["files"][name] = b.sha(dest / name)
    b.write(out / "manifest.json", pack)
    b.validate(out)


def archive(src, out):
    pack = b.validate(src)
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for name in ["manifest.json"] + [
            c["id"] + "/" + f for c in pack["cases"] for f in c["files"]
        ]:
            z.write(src / name, pack["suite"] + "/" + name)
    print(out, b.sha(out), b.sha(src / "manifest.json"))


def blind(cad, private, out, size):
    b.check(1 <= size <= 500, "Size must be 1..500")
    subprocess.run(
        [
            cad,
            Path(__file__).with_name("mechanical.py"),
            private,
            str(size),
            secrets.token_hex(24),
        ],
        check=True,
    )
    pack = b.validate(private)
    # Only the input bytes leave the custodian. The seed remains private.
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        for case in pack["cases"]:
            for ext in ("stl", "npy"):
                z.write(
                    private / case["id"] / ("input." + ext),
                    case["id"] + "-" + ext + "/input." + ext,
                )
    print(
        "Commit before accepting results", b.sha(private / "manifest.json"), b.sha(out)
    )


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True, dest="mode")
    for m in ("subset", "degrade", "archive", "blind"):
        p = sub.add_parser(m)
        p.add_argument("src", type=Path)
        p.add_argument("out", type=Path)
        if m == "blind":
            p.add_argument("--cad-python", required=True)
            p.add_argument("--size", type=int, default=40)
        if m == "degrade":
            for k, v in [
                ("noise", 0.035),
                ("retain", 0.75),
                ("density", 0.5),
                ("outliers", 0.01),
            ]:
                p.add_argument("--" + k, type=float, default=v)
    a = parser.parse_args()
    if a.mode == "degrade":
        derive(
            a.src,
            a.out,
            params={
                k: getattr(a, k) for k in ("noise", "retain", "density", "outliers")
            },
        )
    elif a.mode == "subset":
        derive(a.src, a.out, 100)
    elif a.mode == "archive":
        archive(a.src, a.out)
    else:
        blind(a.cad_python, a.src, a.out, a.size)


if __name__ == "__main__":
    main()
