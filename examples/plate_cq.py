"""Mechanical-100 case 001. Adapter calibration only."""

import cadquery as cq


def build(diameter=12):
    return (
        cq.Workplane("XY")
        .box(86, 47, 22, centered=False)
        .faces(">Z")
        .workplane(origin=(0, 0, 22))
        .pushPoints([(x, y) for x in (12, 74) for y in (12, 35)])
        .hole(diameter)
    )
