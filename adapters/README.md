# Converter Adapters

RebuildCAD Bench is converter-neutral. Any mesh-to-CAD or point-cloud-to-CAD tool can participate in the STEP geometry track, and any FreeCAD, CadQuery, or build123d exporter can participate in native editability tracks.

## Contract

An adapter receives two absolute path arguments:

```text
<adapter> <input_path> <job_dir>
```

Write `model.step` (and optionally `model.FCStd` for FreeCAD native checks) inside `<job_dir>` and exit `0` on success. Leave missing outputs absent on failure. Never modify `<input_path>`.

## Included adapters

| Adapter | Scope |
|---|---|
| `freecad_mesh_to_shape.py` | Open-source stock FreeCAD baseline (`Mesh.Mesh` → `Part.Shape.makeShapeFromMesh(0.05)` → `removeSplitter()` → `Part.makeSolid()`). Exports `model.step` and a static `Part::Feature` `model.FCStd` for `.stl` inputs; rejects point clouds cleanly. Set `CAD_PYTHON` (or `FREECAD_PYTHON`) to FreeCAD's Python executable. |
| `example.py` | Generic CLI wrapper (`CONVERTER_CLI`). |
| `isolated.py` | Linux Bubblewrap read-only sandbox wrapper (`RB_BUNDLE`). |
| `stepsculpt.py` | External StepSculpt CLI adapter (`STEPSCULPT_CLI`); no private imports. |
| `FusionExport/` | Assisted Autodesk Fusion STEP export helper for `bench.py score`. |
| `solidworks.ps1` | Assisted SOLIDWORKS STEP export helper for `bench.py score`. |
| `mappings/stepsculpt-affine.json` | External converter-supplied affine mapping rules for `semantic_batch.py --mapping-rules`. |

## Stock FreeCAD baseline (`freecad_mesh_to_shape.py`)

`adapters/freecad_mesh_to_shape.py` is a neutral, open-source non-parametric baseline requiring only FreeCAD:

```powershell
$env:CAD_PYTHON = "C:\Program Files\FreeCAD 1.0\bin\python.exe"
python v2/bench.py run packs/mechanical-20 runs/fc-baseline `
  --adapter adapters/freecad_mesh_to_shape.py `
  --tool "FreeCAD 1.0.2 Mesh-to-Shape" `
  --cad-python "$env:CAD_PYTHON" --formats stl --native --jobs 4
```

Because it produces a static faceted B-Rep (`Part::Feature`) with no sketches or length controls, it passes STEP geometry on clean watertight meshes (20/20 on Mechanical-20 under `rebuildcad/2`) while honestly scoring 0/20 on native editability (0 controls, 0/0 signed edits). Non-STL inputs such as `.npy`/`.xyz` point clouds exit non-zero without writing partial artifacts.

## Adding another converter (e.g., ICAD, CAD-Recode, mesh2cad, QUICKSURFACE)

1. Copy `example.py` to `adapters/<tool>.py`.
2. Invoke the frozen binary or script with deterministic settings and fixed budgets.
3. For assisted GUI workflows, export to `<outputs>/<case>/model.step` and score with `bench.py score`.
4. Submit results with binary/adapter SHA-256 hashes, hardware details, and full denominators.
