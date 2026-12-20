"""Create small, static two-way deviation samples for a local comparison."""

import json
import sys
from pathlib import Path

import bench
import cad_worker as c


def extract(pack, run, keys):
    result = {}
    for key in keys:
        a, b = [
            c.triangles(c.checked(c.Part.read(str(p))))
            for p in [
                pack / key / "reference.step",
                run / (key + "-stl") / "job/model.step",
            ]
        ]
        sides = []
        for x, y in [(a, b), (b, a)]:
            points = c.sample(x, 1152, 7629)
            ds = c.distances(points, y)
            sides.append(
                [
                    [round(float(v), 5) for v in p] + [round(d, 7)]
                    for p, d in zip(points, ds)
                ]
            )
        result[
            key
            + " · "
            + bench.read(pack / "manifest.json")["cases"][int(key) - 1]["name"]
        ] = sides
    return result


if __name__ == "__main__":
    pack, run, dest = map(Path, sys.argv[1:4])
    out = extract(pack, run, sys.argv[4:])
    dest.write_text(
        json.dumps(out, separators=(",", ":"), allow_nan=False), encoding="utf8"
    )
