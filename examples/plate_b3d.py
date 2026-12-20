"""Mechanical-100 case 001. Adapter calibration only."""

from build123d import Align, Box, Cylinder, Pos


def build(diameter=12):
    body = Box(86, 47, 22, align=(Align.MIN,) * 3)
    for x in (12, 74):
        for y in (12, 35):
            body -= Pos(x, y, 11) * Cylinder(diameter / 2, 24)
    return body
