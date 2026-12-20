# RebuildCAD protocol v1

Protocol ID `rebuildcad/1`. The reference implementation is [bench.py](../bench.py) with [cad_worker.py](../cad_worker.py). Report independent counts for each input format and track. There is no combined product ranking.

## Mechanical-8 v1

| ID | Design | Feature to inspect |
|---|---|---|
| 001 | Bolt plate | Hole layout |
| 002 | Stepped hub | Coaxial diameters |
| 003 | Island pocket | Material retained inside a recess |
| 004 | Hollow rail | Internal opening |
| 005 | Rounded cap | Curvature |
| 006 | Tapered boss | Changing section |
| 007 | Quarter bend | Curved path |
| 008 | Pair | Separate bodies |

Each design includes a reference STEP, a triangulated STL and 16,384 synthetic surface points in two encodings. Choose NPY or XYZ, counting each cloud once. Coordinates are in millimetres in the reference frame. Measured scans must be registered before import and scored separately.

| SHA-256 | Expected value |
|---|---|
| mechanical-8-v1.zip | `1eea62d6058078e7a0a1685b6adb691d06a7993b4fbccce712029c792368210b` |
| manifest.json | `3ae016dbb9c8c11cbe4568c93b8e1df126a3bb06b075f04f393d06479a6444fb` |

Use `Get-FileHash mechanical-8-v1.zip` or `sha256sum mechanical-8-v1.zip` before extraction. Then use `bench.py validate` to check the pack contents. Compare the displayed manifest digest to this table.

## Evaluation rules

* Freeze the product build, settings, adapter and budget before testing. Give the converter only its input. Access to reference models, case-specific overrides, hand correction and choosing among repeated runs invalidate automatic results. Record any assistance separately.
* Count all requested inputs, including timeouts, crashes and missing outputs. Report STL, complete cloud and measured scan results separately. A run under `score` evaluates existing files and cannot demonstrate automation.
* Use the same pack digest, runner and worker hashes, FreeCAD version, formats, mode, native setting, job count and timeout for direct comparisons. Use identical hardware for runtime comparisons. Publish tool versions, adapter source, environment, settings, per-case JSON and limitations. Preserve raw artifacts for audit.
* `compare` reports each candidate against the first file. With `--fail-on-regression` a previously passing STEP or enabled native case becoming a failure blocks the check, even if another case improved. Inspect control counts separately. Results are self-reported. Hashes help identify changes but cannot establish how outputs were obtained. Independently rerun adapters or rescore trusted outputs before relying on a claim.

## STEP geometry

Require valid closed positive-volume solids, no loose faces, and the reference solid count. Relative total volume and surface area errors must each be at most 1%. In **both** directions the maximum sampled surface distance must be at most 0.10 mm.

The worker tessellates independently at 0.015 mm, samples 384 area-weighted points with seed 7629 and up to 128 unique vertices per surface, and measures distance to the closest triangle on the opposite surface. It records p95 and maximum distances. Finite sampling can miss small features. This does not certify manufacturing tolerances, design intent or an exact geometric bound.

## Optional FreeCAD native track

Count a model only if it passes STEP, reopens and recomputes cleanly, passes the geometry check on PartDesign bodies, has fully constrained sketches and exposes testable independent length controls via App::VarSet. Expression-driven properties are excluded. Exercise each eligible length at −5% and +5% independently, restoring between trials. Require valid geometry, stable solid/face/edge/vertex counts and a measurable change in the geometric fingerprint, including mass properties and spatial moments of face centers.

Report passing models over **all inputs**, controls tested and signed edits passed over trials attempted. Zero trials give no evidence of editability. A perfect edit fraction can coexist with low model coverage. Stable counts may reject legitimate topology-changing edits, and a changed fingerprint cannot establish that an edit achieved its intended purpose. Other CAD systems can enter the STEP track. Their native histories require separate application-specific checks.
