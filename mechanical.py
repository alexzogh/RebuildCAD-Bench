"""Mechanical family generator. Run with FreeCAD Python."""

import math
import random
import sys
from pathlib import Path

import bench
import cad_worker as cad

P, V = cad.Part, cad.V
FAMILIES = "mount flange counterbore blind-bore tube hub shaft pulley tapered-bushing rail channel angle pocket island fins rounded-block bend elbow dome pair".split()


def _random_pose(rng):
    """Deterministic uniform SO(3) rotation + translation for frame-neutral packs."""
    axis = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
    if axis.Length < 1e-6:
        axis = V(1, 2, 3)
    axis.normalize()
    angle = rng.uniform(15.0, 345.0)
    shift = V(rng.uniform(-40.0, 40.0), rng.uniform(-40.0, 40.0), rng.uniform(-40.0, 40.0))
    return cad.App.Placement(shift, cad.App.Rotation(axis, angle))


def design(i, seed, scale=1, rotate=False):
    rng = random.Random(f"{seed}/{i}")
    family = FAMILIES[i % 20]
    w, d, h, r = [rng.randint(a, b) for a, b in [(65, 99), (42, 60), (14, 26), (3, 6)]]
    d += (i // 20) * 0.02
    n = 3 + (i // 20) % 6
    box = P.makeBox

    def cyl(radius, height, z=0, x=0, y=0):
        return P.makeCylinder(radius, height, V(x, y, z))

    def make():
        if family in ("mount", "flange", "counterbore", "blind-bore"):
            if family == "flange":
                body = cyl(d, h).cut(cyl(10, h + 2, -1))
                centers = [
                    (
                        0.71 * d * math.cos(2 * math.pi * k / n),
                        0.71 * d * math.sin(2 * math.pi * k / n),
                    )
                    for k in range(n)
                ]
            else:
                body = box(w, d, h)
                centers = [(x, y) for x in (12, w - 12) for y in (12, d - 12)]
            for x, y in centers:
                body = body.cut(
                    cyl(r * scale, h + 2, h / 2 if family == "blind-bore" else -1, x, y)
                )
                if family == "counterbore":
                    body = body.cut(cyl(r + 3, h / 3 + 1, h * 2 / 3, x, y))
            return body, "hole_diameter", 2 * r
        if family in ("tube", "hub", "shaft", "pulley", "tapered-bushing"):
            b = cyl(d / 2, w)
            if family == "hub":
                b = b.fuse(cyl(d * 0.8, h))
            if family == "shaft":
                b = b.fuse(cyl(d * 0.8, h, w / 3)).fuse(cyl(d * 0.65, 8, w - 8))
            if family == "pulley":
                b = b.fuse(cyl(d * 0.7, 5)).fuse(cyl(d * 0.7, 5, w - 5))
            if family == "tapered-bushing":
                b = P.makeCone(d / 2, d * 0.32, w)
            return b.cut(cyl(r * scale, w + 2, -1)), "bore_diameter", 2 * r
        if family in ("rail", "channel", "angle"):
            a = r * scale
            return (
                box(w, d, h).cut(
                    box(
                        w + 2,
                        d
                        - (a if family == "angle" else 2 * a)
                        + (1 if family == "angle" else 0),
                        h - 2 * a if family == "rail" else h,
                        V(-1, a, a),
                    )
                ),
                "wall",
                r,
            )
        if family in ("pocket", "island"):
            tool = box(w - 14, d - 14, h, V(7, 7, h - h * 0.6 * scale))
            if family == "island":
                tool = tool.cut(cyl(r, h + 2, -1, w / 2, d / 2))
            return box(w, d, h).cut(tool), "depth", 0.6 * h
        if family == "fins":
            b = box(w, d, 5)
            for k in range(n):
                b = b.fuse(box(3, d, h * scale, V(k * (w - 3) / (n - 1), 0, 5)))
            return b.removeSplitter(), "fin_height", h
        if family == "rounded-block":
            b = box(w, d, h)
            return (
                b.makeFillet(
                    r * scale, [e for e in b.Edges if e.BoundBox.ZLength > h - 0.01]
                ),
                "fillet_radius",
                r,
            )
        if family in ("bend", "elbow"):

            def tor(a):
                return P.makeTorus(d, a, V(), V(0, 0, 1), 0, 360, 30 + 15 * n)

            b = tor(r * scale)
            if family == "elbow":
                b = b.cut(tor(r * 0.6))
            return b, "outer_diameter", 2 * r
        if family == "dome":
            return P.makeSphere(d * scale, V(), V(0, 0, 1), 0, 90, 360), "radius", d
        return (
            P.makeCompound([box(w, d, h), cyl(r * scale, h, 0, w + 18, d / 2)]),
            "pin_diameter",
            2 * r,
        )

    shape, control, value = make()
    spec = dict(family=family, control=control, mm=value)
    if rotate:
        shape = shape.copy()
        shape.Placement = _random_pose(random.Random(f"{seed}/rot/{i}")).multiply(
            shape.Placement
        )
        spec["rotated"] = True
    return shape, spec


def generate(root, size, seed, rotate=False):
    specs = []

    def parts():
        for i in range(size):
            shape, spec = design(i, seed, rotate=rotate)
            specs.append(spec)
            yield f"{spec['family']}-{i // 20 + 1:02}", shape

    root.mkdir(parents=True)
    cad.fixtures = parts
    names = cad.build(root, None)
    cases = []
    for i, name in enumerate(names, 1):
        key = f"{i:03}"
        cases.append(
            dict(
                id=key,
                name=name,
                **specs[i - 1],
                files={f: bench.sha(root / key / f) for f in bench.FILES},
            )
        )
    assert len({c["files"]["input.stl"] for c in cases}) == size, "duplicate geometry"
    bench.write(
        root / "manifest.json",
        dict(
            schema=bench.PROTOCOL,
            suite=f"mechanical-{size}",
            generator=".".join(cad.App.Version()[:3]),
            units="mm",
            cloud_points=16384,
            scans=False,
            seed=seed,
            cases=cases,
        ),
    )


if __name__ == "__main__":
    rotate = "--rotate" in sys.argv[4:]
    generate(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], rotate=rotate)
