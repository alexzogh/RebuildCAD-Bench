"""Versioned synthetic degradation ladder. Always derive from clean inputs."""

import argparse
from pathlib import Path

import bench
import packs

LEVELS = {
    "L0": None,
    "L1": dict(noise=0.015, retain=1.0, density=0.9, outliers=0.0),
    "L2": dict(noise=0.035, retain=0.9, density=0.75, outliers=0.005),
    "L3": dict(noise=0.05, retain=0.75, density=0.5, outliers=0.01),
    "L4": dict(noise=0.1, retain=0.5, density=0.35, outliers=0.025),
    "L5": dict(noise=0.2, retain=0.25, density=0.2, outliers=0.05),
}


def generate(src, dest):
    source = bench.validate(src)
    bench.check(
        not source.get("degradation") and not source.get("scans"),
        "Require clean synthetic clouds",
    )
    dest.mkdir(parents=True)
    rows = []
    for k, params in LEVELS.items():
        path = dest / k
        packs.derive(src, path, params=params)
        rows.append(
            dict(level=k, parameters=params, pack=bench.sha(path / "manifest.json"))
        )
    bench.write(
        dest / "levels.json",
        dict(version=1, source=bench.sha(src / "manifest.json"), levels=rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("pack", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    generate(a.pack, a.dest)
