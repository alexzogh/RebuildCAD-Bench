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
| `example.py` | Generic CLI wrapper (`CONVERTER_CLI`). |
| `isolated.py` | Linux Bubblewrap read-only sandbox wrapper (`RB_BUNDLE`). |
| `stepsculpt.py` | External StepSculpt CLI adapter (`STEPSCULPT_CLI`); no private imports. |
| `FusionExport/` | Assisted Autodesk Fusion STEP export helper for `bench.py score`. |
| `solidworks.ps1` | Assisted SOLIDWORKS STEP export helper for `bench.py score`. |
| `mappings/stepsculpt-affine.json` | External converter-supplied affine mapping rules for `semantic_batch.py --mapping-rules`. |

## Adding another converter (e.g., ICAD, CAD-Recode, mesh2cad, QUICKSURFACE)

1. Copy `example.py` to `adapters/<tool>.py`.
2. Invoke the frozen binary or script with deterministic settings and fixed budgets.
3. For assisted GUI workflows, export to `<outputs>/<case>/model.step` and score with `bench.py score`.
4. Submit results with binary/adapter SHA-256 hashes, hardware details, and full denominators.
