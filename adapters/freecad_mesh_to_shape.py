"""Open-source baseline adapter using stock FreeCAD mesh-to-B-Rep conversion.

Converts clean .stl meshes into faceted B-Rep solids via FreeCAD's built-in
Mesh -> Part.Shape.makeShapeFromMesh(0.05) -> removeSplitter() -> Part.makeSolid()
pipeline, exporting model.step and a static model.FCStd (Part::Feature).

This provides a neutral, reproducible non-parametric baseline: it passes STEP
geometry on clean watertight meshes, has zero parametric editable controls on
the native editability track, and rejects point-cloud inputs cleanly.
"""

import os
import subprocess
import sys
from pathlib import Path

SEW_TOLERANCE_MM = 0.05


def _reexec_in_freecad(source: Path, job: Path) -> int:
    fc_python = os.environ.get("CAD_PYTHON") or os.environ.get("FREECAD_PYTHON")
    if not fc_python or not Path(fc_python).is_file():
        print(
            "freecad_mesh_to_shape: FreeCAD modules are not importable in the "
            "current interpreter. Set CAD_PYTHON (or FREECAD_PYTHON) to FreeCAD's "
            "Python executable.",
            file=sys.stderr,
        )
        return 2
    return subprocess.call(
        [fc_python, "-B", str(Path(__file__).resolve()), str(source), str(job)]
    )


def convert_stl(source: Path, job: Path, tol: float = SEW_TOLERANCE_MM) -> None:
    import FreeCAD as App
    import Mesh
    import Part

    mesh = Mesh.Mesh(str(source))
    if mesh.CountFacets == 0:
        raise ValueError(f"Empty STL mesh: {source}")

    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, tol)
    shape = shape.removeSplitter()

    shells = shape.Shells
    if not shells:
        raise ValueError(f"No closed shells constructed from mesh: {source}")

    solids = [Part.makeSolid(shell) for shell in shells]
    final_shape = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if final_shape.isNull() or not final_shape.isValid() or not final_shape.Solids:
        raise ValueError(f"Constructed B-Rep solid is invalid: {source}")

    step_path = job / "model.step"
    fcstd_path = job / "model.FCStd"
    final_shape.exportStep(str(step_path))

    doc = App.newDocument("FreeCADMeshToShape")
    try:
        feat = doc.addObject("Part::Feature", "Shape")
        feat.Shape = final_shape
        doc.recompute()
        doc.saveAs(str(fcstd_path))
    finally:
        App.closeDocument(doc.Name)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(
            "Usage: freecad_mesh_to_shape.py <input_path> <job_dir>",
            file=sys.stderr,
        )
        return 2

    source = Path(argv[1]).resolve()
    job = Path(argv[2]).resolve()

    if not source.is_file():
        print(f"freecad_mesh_to_shape: input not found: {source}", file=sys.stderr)
        return 2

    if source.suffix.lower() != ".stl":
        print(
            f"freecad_mesh_to_shape: unsupported input {source.name!r}; "
            "stock FreeCAD mesh-to-shape converts .stl meshes only and does not "
            "reconstruct point clouds.",
            file=sys.stderr,
        )
        return 2

    try:
        import FreeCAD  # noqa: F401
        import Mesh  # noqa: F401
        import Part  # noqa: F401
    except ImportError:
        return _reexec_in_freecad(source, job)

    job.mkdir(parents=True, exist_ok=True)
    try:
        convert_stl(source, job)
    except Exception as exc:  # noqa: BLE001
        for artifact in (job / "model.step", job / "model.FCStd"):
            if artifact.exists():
                artifact.unlink()
        print(f"freecad_mesh_to_shape: conversion failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
