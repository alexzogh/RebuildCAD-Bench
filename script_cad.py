"""Adapter contract for trusted Python CAD source with build(**overrides)."""

import runpy
import sys

engine, model, control, value, path = sys.argv[1:]
build = runpy.run_path(model)["build"]
shape = build(**({} if value == "default" else {control: float(value)}))
if engine == "cadquery":
    from cadquery import exporters

    exporters.export(shape, path)
elif engine == "build123d":
    from build123d import export_step

    if not export_step(shape, path):
        raise ValueError("Export failed")
else:
    raise ValueError(engine)
