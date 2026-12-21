# RebuildCAD protocol v2 (converter-neutral)

Protocol ID `rebuildcad/2` builds on [protocol v1](PROTOCOL.md) while removing single-vendor coupling and hardening geometric and editability verification for independent public use.

The reference implementation lives in [v2/bench.py](../v2/bench.py) and [v2/cad_worker.py](../v2/cad_worker.py). The v1 runner and worker ([bench.py](../bench.py), [cad_worker.py](../cad_worker.py)) remain frozen so all published `rebuildcad/1` manifests, `verify.py` audits, and `attest.py` signatures stay valid. `v2/bench.py` accepts both `rebuildcad/1` and `rebuildcad/2` packs.

## Key changes from `rebuildcad/1`

1. **Hardened STEP surface sampling (`v2/cad_worker.py`)**
   - `v2/cad_worker.py` defaults to `rebuildcad/2` (overrideable via `REBUILDCAD_PROTOCOL`).
   - Raises directed sampling from 384 area-weighted + ≤128 vertex probes to **10,000 area-weighted samples + ≥16 per-face probes** on every B-Rep face so small features on complex CAD models cannot escape sampling.
   - Uses exact radius-stratified `cKDTree` triangle pruning (with a pure-NumPy fallback) so dense faceted B-Reps score cleanly without approximation error.
2. **Multi-container FreeCAD native discovery (`v2/cad_worker.py`, `v2/bench.py`)**
   - Native editability discovers independent driving length controls across:
     - `App::VarSet` (`App::PropertyLength`),
     - `Spreadsheet::Sheet` named aliases with positive non-formula numeric values, and
     - named driving `Sketcher::SketchObject` datum constraints (`Distance`, `DistanceX`, `DistanceY`, `Radius`, `Diameter`).
   - Records `container_kinds` in native evaluation output and flags parametric control-count regressions via `python v2/bench.py compare A.json B.json --fail-on-control-loss`.
3. **Externalized semantic mapping rules and provenance (`semantic_batch.py`)**
   - Core benchmark code contains no converter-specific parameter names.
   - Default semantic scoring uses neutral single-control matching (`assisted-length-mapping/1`).
   - Multi-parameter affine correspondence rules (such as [adapters/mappings/stepsculpt-affine.json](../adapters/mappings/stepsculpt-affine.json)) must be supplied explicitly via `--mapping-rules <rules.json>`.
   - Reports record `mapping_rules_sha256` and separate passes by provenance in `passed_by_mapping_kind` (`single_control` vs. `affine`).
4. **Deterministic `SO(3)` pose-invariance packs and local-frame diagnostics (`mechanical.py`, `inspect_cad.py`)**
   - `mechanical.py <out> <size> <seed> --rotate` applies deterministic seeded `SO(3)` rotations and translations (`Placement(shift, Rotation(axis, angle))`) to each design so converters cannot rely on world-axis alignment.
   - `inspect_cad.py` detects helical thread cues and recessed pocket floors in local feature frames rather than assuming world `+Z`.
5. **Neutral dashboard and open-source baseline (`dashboard.py`, `adapters/freecad_mesh_to_shape.py`)**
   - `dashboard.py` has no hardcoded converter filenames; companion semantic reports attach via `<run>.semantic.json` sidecars or explicit mapping.
   - [adapters/freecad_mesh_to_shape.py](../adapters/freecad_mesh_to_shape.py) provides a neutral stock FreeCAD baseline (`Mesh.Mesh` → `Part.Shape.makeShapeFromMesh(0.05)` → `removeSplitter()` → `Part.makeSolid()`, exporting `model.step` and a static `Part::Feature` `model.FCStd`).

## Running `rebuildcad/2`

```powershell
$fc = "C:\Program Files\FreeCAD 1.0\bin\python.exe"
$env:CAD_PYTHON = $fc

# Optional: generate a deterministic SO(3)-rotated Mechanical-20 pack
& $fc mechanical.py packs/mechanical-20-rot 20 rb1 --rotate

# Run the neutral stock FreeCAD baseline under rebuildcad/2
python v2/bench.py run packs/mechanical-20 runs/fc-baseline `
  --adapter adapters/freecad_mesh_to_shape.py `
  --tool "FreeCAD 1.0.2 Mesh-to-Shape" `
  --cad-python "$fc" --formats stl --native --jobs 4

# Compare two rebuildcad/2 runs, blocking both pass regressions and control-count loss
python v2/bench.py compare runs/base/results.json runs/cand/results.json `
  --fail-on-regression --fail-on-control-loss
```

## Stock FreeCAD baseline on Mechanical-20 (`rebuildcad/2`)

Measured with FreeCAD 1.0.2, `v2/bench.py`, `--formats stl --native --jobs 4 --timeout 360` on the 20-family Mechanical-20 pack (`seed=rb1`, `manifest.json` SHA-256 `2953bc2ebbf5c3b3c5158a9083858965f141520ddf928187fb0af03ed6b58b89`):

| Adapter | STL STEP | STL native | Controls | Signed edits | Worst `max_mm` | Samples / case (fwd · rev) |
|---|---:|---:|---:|---:|---:|---:|
| [freecad_mesh_to_shape.py](../adapters/freecad_mesh_to_shape.py) | 20/20 | 0/20 | 0 | 0/0 | 0.000004 | 10,032–10,288 · 10,128–426,896 |

Every clean watertight STL converts to a geometrically faithful static B-Rep solid (up to 26,056 planar faces on `018-stl` / `elbow-01`), yet scores 0/20 on native editability because stock mesh-to-B-Rep produces no sketches or parametric length controls. Point-cloud inputs (`.npy`/`.xyz`) are rejected cleanly with exit code `2`.
