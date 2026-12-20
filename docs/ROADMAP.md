# RebuildCAD Bench | Review guide and proposed roadmap

## Review the evidence

Start with [protocol v1](PROTOCOL.md), [track setup](TRACKS.md), [RB11 through RB20](EXTENDED.md) and the [challenge rules](CHALLENGE.md). Version 1.2.0 released the Blind-40 inputs. The [paired examples at 0e46d74](https://github.com/alexzogh/RebuildCAD-Bench/tree/0e46d74/examples) arrived after that tag. Use this revision or a compatible checkout for the following checks. No converter is needed to audit stored reports.

From the repository root, install NumPy and extract the [Mechanical-500 pack](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.1.0) so that packs/mechanical-500 contains manifest.json.

~~~powershell
python -m unittest discover -s tests
python verify.py examples/stepsculpt-eaej-500.json --pack packs/mechanical-500
python verify.py examples/stepsculpt-eket-500.json --pack packs/mechanical-500
python bench.py compare examples/stepsculpt-eaej-500.json examples/stepsculpt-eket-500.json --fail-on-regression
~~~

Expect 25 new native STL passes, 25 new STEP and native cloud passes and zero losses. Both gains come from the same 25 dome designs. Check control counts and edit failures separately. Verification checks report consistency against supplied evidence. Independent replication requires running the converter again. [Reproduction instructions](EXTENDED.md) include timeouts and settings.

## What the current measurements support

* Mechanical-500 measures 20 generated families. Mechanical-100 overlaps it. A single family changes the rate by five percentage points. Keep individual case results and family breakdowns.
* An automatic run uses no operator corrections. Report native passes over all inputs, separately from successful trials on exposed dimensions. The [coordinated test](affine100-eket.json) uses reference information to evaluate a chosen dimension. Keep it separate from unattended edit regeneration.
* The [quality ladder](levels.json) changes several factors together. [T-LESS](tless-results.json) has no exported solids to measure. Report zero coverage and leave distance undefined.
* [External-500](external500.json) provides a reproducible selection. Preparation alone supplies no conversion score. Keep third-party geometry with its providers. Keep Blind-40 answers private through evaluation.

## Proposed RB21 through RB30

These are future experiments. Each row describes the evidence needed to close it.

| Phase | Deliverable | Acceptance evidence |
|---|---|---|
| RB21 | Run External-500 in both formats | Freeze settings and hashes first. Account for 1,000 outcomes, with timeouts, refusals, invalid exports, geometric misses and native failures by family and body count. |
| RB22 | Expand the ladder to Mechanical-100 | Publish six manifests, clean controls and per-level paired losses on the same 100 designs. |
| RB23 | Isolate noise, occlusion, density and outliers | Vary one factor per sweep with matched seeds. Report dose, affected cases and interaction limits. |
| RB24 | Pair real scans with manufacturing references | Record permissions, sensor, units, registration error and unseen surfaces. Separate measured deviation from inferred geometry. |
| RB25 | Measure feature accuracy | Predefine datums, hole, pitch, radius and thickness targets. Report absolute errors, match rate and missing features. |
| RB26 | Stress multiple intended edits | Freeze independent and compound edit recipes. Check requested changes, protected dimensions, save, reopen and restore. Separate assisted trials. |
| RB27 | Record resource costs | Capture machine, concurrency, wall time, peak process-tree memory and failures. Include failed attempts in cost per pass. |
| RB28 | Synchronize inspection views | Share camera and selection across reference, STL and cloud. Verify alignment, units, keyboard operation and missing-output states. |
| RB29 | Add independent attestation | Distinguish self-report, verified file integrity and independent rerun. Bind labels to exact evidence and invalidate stale ones. |
| RB30 | Package a reproducible release | Rehearse clean installation, reproduce reports, check licenses and checksums, publish limitations, version changes and a release schedule. |

Start with RB21 before tuning against the selection. Reuse the same frozen baseline for comparisons. Version changes to scoring separately. Never silently pool incompatible settings or replace a failed attempt with a successful retry.
