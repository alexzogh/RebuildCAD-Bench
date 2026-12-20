# RebuildCAD protocol v2 (draft · converter-neutral)

Protocol ID `rebuildcad/2` builds on [protocol v1](PROTOCOL.md) while removing single-vendor coupling and hardening geometric and editability verification for independent industry use.

## Key changes from `rebuildcad/1`

1. **Converter-neutral semantic mapping (`semantic_batch.py`)**
   - Core benchmark code contains no vendor-specific parameter names.
   - Default semantic scoring uses neutral single-control matching (`assisted-length-mapping/1`).
   - Multi-parameter affine correspondence rules (e.g., `adapters/mappings/stepsculpt-affine.json`) must be supplied explicitly via `--mapping-rules`, hashed by SHA-256, and reported separately from single-control intent passes (`passed_by_mapping_kind`).
2. **Multi-container FreeCAD native discovery (`cad_worker.py`)**
   - Native editability discovers independent length drivers across:
     - `App::VarSet` (`App::PropertyLength`),
     - `Spreadsheet::Sheet` named aliases with numeric values, and
     - named `Sketcher::SketchObject` datum constraints (`Distance`, `DistanceX`, `DistanceY`, `Radius`, `Diameter`).
   - Reports `container_kinds` and flags control-count regressions via `bench.py compare --fail-on-control-loss`.
3. **Hardened STEP surface sampling (`REBUILDCAD_PROTOCOL=rebuildcad/2`)**
   - Raises directed sampling from 384 + ≤128 points to **10,000 area-weighted samples + ≥16 per-face minimum probes** per B-Rep face so small features on complex (up to 500-face) CAD models cannot escape sampling.
4. **Rotation-invariant packs & diagnostics (`mechanical.py`, `inspect_cad.py`)**
   - `mechanical.py --rotate` applies deterministic seeded `SO(3)` rotations + translations to defeat world-axis alignment shortcuts.
   - `inspect_cad.py` detects helical thread cues and recessed pocket floors in local feature frames rather than assuming world `+Z`.
5. **Neutral dashboard & governance (`dashboard.py`)**
   - Removes hardcoded converter filenames; companion semantic reports attach via `<run>.semantic.json` sidecars or explicit CLI mapping.
   - External baselines (e.g., ICAD, CAD-Recode, mesh2cad, and assisted commercial CAD exports) use the shared `adapters/` interface and are reported in separate automatic vs. assisted groups.
