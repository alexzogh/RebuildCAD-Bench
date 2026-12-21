# RebuildCAD Bench

[Reviewer guide and RB21–RB30 roadmap](docs/ROADMAP.md)

How often can a converter turn a mesh or point cloud into a geometrically faithful solid? When it produces a native model, can its dimensions actually be changed?

RebuildCAD Bench runs converters locally on the same inputs, checks their output against reference CAD, and shows exactly which parts improved or regressed. The common test accepts **STEP from any application**. An optional FreeCAD test exercises editable dimensions. The runner needs no StepSculpt installation or account.

[Download Mechanical-8 v1](https://github.com/alexzogh/RebuildCAD-Bench/releases/download/v1.0.0/mechanical-8-v1.zip) · [Protocol v1](docs/PROTOCOL.md) · [Protocol v2](docs/PROTOCOL-V2.md) · [Add a converter](#test-a-converter)

![Offline report showing individual reconstruction and edit results](docs/report.png)

## Protocol v2 (`rebuildcad/2`, converter-neutral)

[Protocol v2 specification](docs/PROTOCOL-V2.md) · [Converter adapters](adapters/README.md)

The decoupled v2 runner ([v2/bench.py](v2/bench.py) + [v2/cad_worker.py](v2/cad_worker.py)) runs alongside the frozen v1 runner (`bench.py` / `cad_worker.py` remain byte-identical so existing v1 hashes and attestations stay valid) and scores both `rebuildcad/1` and `rebuildcad/2` packs:

- **10k+ surface sampling:** `v2/cad_worker.py` probes 10,000 area-weighted points plus ≥16 probes on every B-Rep face in both directions so small features cannot escape sampling.
- **Multi-container native discovery:** discovers independent length controls across `App::VarSet`, `Spreadsheet::Sheet` named aliases, and named driving `Sketcher::SketchObject` constraints, and enforces parametric preservation via `python v2/bench.py compare --fail-on-control-loss`.
- **Externalized semantic mapping rules:** `semantic_batch.py` has no vendor-specific parameter names in core code; converter-supplied affine rules are passed via `--mapping-rules` (hashed by SHA-256) and reported separately in `passed_by_mapping_kind`.
- **Deterministic `SO(3)` rotated packs:** `mechanical.py <out> <size> <seed> --rotate` generates pose-randomized benchmarks to test frame invariance.
- **Neutral open-source baseline:** [adapters/freecad_mesh_to_shape.py](adapters/freecad_mesh_to_shape.py) converts `.stl` meshes with stock FreeCAD (`Mesh.Mesh` → `makeShapeFromMesh(0.05)` → `removeSplitter()` → `Part.makeSolid()`) to `model.step` + a static `Part::Feature` `model.FCStd` (and cleanly rejects point clouds).

### Stock FreeCAD baseline on Mechanical-20 (`rebuildcad/2`)

Run automatically via `v2/bench.py` (`--formats stl --native --jobs 4 --timeout 360`, FreeCAD 1.0.2, Mechanical-20 `seed=rb1`):

| Adapter | STL → STEP | STL native | Controls | Signed edits | Worst `max_mm` |
|---|---:|---:|---:|---:|---:|
| [FreeCAD 1.0.2 Mesh-to-Shape](adapters/freecad_mesh_to_shape.py) | 20/20 | 0/20 | 0 | 0/0 | 0.000004 |

Static mesh-to-B-Rep conversion passes STEP geometry on every clean synthetic STL (`10,032–10,288` forward and `10,128–426,896` reverse samples per case) while scoring **0/20** on native editability, illustrating why the native editability track separates parametric reverse engineering from static B-Rep wrapping.

## New in 1.2

[Explore results and measured deviation](https://alexzogh.github.io/RebuildCAD-Bench/) · [Enter Blind-40](docs/CHALLENGE.md) · [Reproduce these runs](docs/EXTENDED.md)

The [extended tests](docs/EXTENDED.md) add six scan-quality levels, 30 scan-derived T-LESS comparisons, an external 500-part CAD selection, coordinated parameter edits, assisted export bridges for Fusion and SOLIDWORKS, signed reports and a Linux adapter with restricted access. The dashboard groups results by matching settings. Select a second build to see cases gained and lost.

**Blind-40 is open.** The [release](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.2.0) contains inputs only. The original commitment is public. No reference models or answers are distributed. Both automated and assisted submissions are welcome and will be reported separately.

## Mechanical-500 results

All 1,000 conversions per build ran **automatically without user input** on the same 500 public synthetic designs in two representations. These are self-reported runs with FreeCAD 1.0.2, 14 workers, 360 seconds per adapter and native checks enabled.

| Build | STL STEP | STL native | Cloud STEP | Cloud native | Signed edits |
|---|---:|---:|---:|---:|---:|
| [EA–EJ](examples/stepsculpt-eaej-500.json) | 500/500 | 475/500 | 391/500 | 391/500 | 14,440/14,440 |
| [EK–ET](examples/stepsculpt-eket-500.json) | 500/500 | 500/500 | 416/500 | 416/500 | 14,540/14,540 |

The 25 domes gained native histories in both formats. No previously passing cases were lost. Cloud misses were 25 tapered bushings, 25 island pockets, 25 hollow elbows, five pairs and four solid bends. All 30 real scan-derived T-LESS inputs failed to produce a whole STEP in both runs. Signed edit totals count attempted changes on tested controls. These results cannot predict general accuracy on unseen designs.

The corrected EK–ET executable SHA-256 was `2df940e0a0797cf13800faec3b2ec301ccfba3da7417ff770858f1d2873a5e55`. The [Mechanical-8 rerun](examples/stepsculpt-eket-8.json) retained all previous passes. On [Mechanical-100](examples/stepsculpt-eket-100.json), all 100 STLs passed native checks and all 990 signed changes passed. The separate [assisted test](docs/affine100-eket.json) matched both target changes for one designated dimension per model. Mechanical-100 is a subset of Mechanical-500.

## Mechanical-100 and Mechanical-500

[Interactive results](https://alexzogh.github.io/RebuildCAD-Bench/) · [Download the packs](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.1.0) · [Run the extended tracks](docs/TRACKS.md) · [Submit results](https://github.com/alexzogh/RebuildCAD-Bench/issues/new?template=results.md)

Mechanical-500 spans 20 construction families. Mechanical-100 is its first 100 cases. The extended tools support controlled degradation, T-LESS pairs, feature diagnostics, semantic edits in FreeCAD, CadQuery and build123d, withheld variants and independent rerun checks. Install NumPy for pack tools and the full test suite.

### First self-reported Mechanical-100 STL run

StepSculpt EA–EJ converted all 100 STLs **automatically without human input**. [100/100 passed STEP geometry and 95/100 passed native tests](examples/stepsculpt-mechanical100.json). All 980 signed edits on 490 tested controls passed. Run settings were eight workers, 360 seconds per adapter and FreeCAD 1.0.2. The local converter SHA-256 was `e175b2edd085e5435d508caea44a29736aa110e83ccbb00194d7436917a77a5b`.

Five domes produced STEP only. Three used surfaces of revolution and two used thousands of planar faces. [Feature counts](docs/mechanical100-features.json) matched exactly on 80 designs. Different surface representations can describe the same shape. A separate [reference-assisted edit test](docs/mechanical100-semantic.json) matched 62 of 67 mapped cases, including [case 001](docs/mechanical100-hole.json). Five hollow elbows preserved wall thickness when the reference preserved the bore. 28 cases had no unique supported mapping, and five lacked passing native results. These public synthetic results do not predict performance on real scans or establish independent verification.

## Compare two runs in under a minute

From a checkout with Python 3.10 or newer, run the following command. No CAD software is needed to compare saved results.

~~~sh
python bench.py compare examples/stepsculpt-d1617a0.json examples/stepsculpt-8023559.json --fail-on-regression
~~~

These are self-reported, fully automatic runs with **no user intervention during conversion**. Each cell counts passing models out of all eight inputs in that category.

| StepSculpt build | STL → STEP | Complete cloud → STEP | Native models passing (STL / cloud) | Successful signed edits on tested controls |
|---|---:|---:|---:|---:|
| [d1617a0](examples/stepsculpt-d1617a0.json) | 8/8 | 4/8 | 8/8 • 4/8 | 142/142 |
| [8023559](examples/stepsculpt-8023559.json) | 8/8 | 5/8 | 8/8 • 5/8 | 146/146 |

The new build gained the quarter-bend cloud (007-npy). Three clouds still failed. The eight original designs are public regression examples. Their synthetic clouds share the same designs as the STLs. They cannot establish accuracy on unseen parts or real scans. Edit counts only cover controls that reached testing.

## Test a converter

1. Extract the [fixture ZIP](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.0.0) under `packs/`. Verify the ZIP and manifest against the [published hashes](docs/PROTOCOL.md).
2. Install a Python runtime that can import `FreeCAD`, `Part` and `numpy`. We tested FreeCAD 1.0.2 on Windows. Use the same version and settings for comparisons.
3. Point `CONVERTER_CLI` at a program accepting input and output STEP paths. For other interfaces, copy [the example adapter](adapters/example.py) and change the invocation. The runner passes two absolute paths to each adapter, the input file and a fresh job directory. Write `model.step` there and exit zero on success.

~~~powershell
$fc = "C:\Program Files\FreeCAD 1.0\bin\python.exe"
& $fc -c "import FreeCAD, Part, numpy"
$env:CONVERTER_CLI = "C:\Tools\converter.exe"
python bench.py validate packs/mechanical-8
python bench.py run packs/mechanical-8 runs/trial --adapter adapters/example.py --tool "My converter 1.0" --cad-python "$fc" --jobs 4 --timeout 360
~~~

Open `runs/trial/report.html` locally and keep `results.json` for comparison. Use a fresh destination for every run. Compare STEP-only products with native testing disabled on both runs. For a trusted adapter that also writes `model.FCStd`, add `--native`. To match the included examples use that flag, the commands above with `--adapter adapters/stepsculpt.py`, and `STEPSCULPT_CLI` pointing at a separately installed StepSculpt CLI. No converter binaries are included.

**Only run trusted software and files.** The runner launches processes and opens CAD documents. It provides no sandbox. Review logs and outputs before sharing.

### GUI applications

Place exported files at `outputs/001-stl/model.step` through `outputs/008-stl/model.step`. Missing outputs count as failures. Keep assisted exports in their own comparison group.

~~~powershell
python bench.py score packs/mechanical-8 runs/manual --outputs outputs --tool "GUI export 1.0" --formats stl --cad-python "$fc"
~~~

### Build your own test set

~~~powershell
python bench.py build packs/generated --cad-python "$fc"
python bench.py build packs/custom --source reference-parts --cad-python "$fc"
~~~

The first command generates the eight designs. The second takes STEP/STP files you supply. Add `--scans aligned-scans` for matching measured N×3 NumPy files in millimetres and run with `--formats scan`. Install NumPy in the runner environment for scan import. Use only data you have permission to share. Generated packs can vary across CAD versions, so distribute the exact same pack to both testers.

## Contribute

Propose an adapter, a reproducible false positive or negative, or a new fixture with clear rights and expected results in [Issues](https://github.com/alexzogh/RebuildCAD-Bench/issues). Include the tool version, settings and affected case IDs. Never upload confidential models. Run `python -m unittest discover -s tests -v` before submitting changes. Set `CAD_PYTHON` to the FreeCAD interpreter to include CAD integration tests. Changes to acceptance rules require a versioned protocol and fresh baselines.
