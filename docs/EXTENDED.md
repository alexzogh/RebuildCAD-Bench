# RebuildCAD Bench 1.2 · Reproduction guide

Use a new output directory for every experiment. Run only trusted adapters and CAD documents on a disposable machine. Results in this repository are self-reported unless an independent evaluator has supplied a separate attestation.

## RB-11 · Mechanical-500

Extract [Mechanical-500](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.1.0) under `packs/`. The 20 families are correlated and include Mechanical-100. Each family contributes 25 STL files and 25 complete clouds. Use the original [v1 scoring thresholds](PROTOCOL.md).

~~~powershell
$fc = "C:\Program Files\FreeCAD 1.0\bin\python.exe"
$env:STEPSCULPT_CLI = "C:\Tools\pc2cad.exe"
$env:STEPSCULPT_FREECAD_PYTHON = $fc
python bench.py run packs/mechanical-500 runs/full --adapter adapters/stepsculpt.py --tool "My build" --jobs 14 --native --timeout 360 --cad-python "$fc"
python verify.py runs/full/results.json --pack packs/mechanical-500
~~~

Use a converter you are entitled to run. No application binaries are distributed. Other products can use their own adapters. Record missing native support explicitly. STEP-only comparisons should omit `--native` on all runs.

## RB-12 · Quality levels

`python levels.py packs/mechanical-8 packs/ladder` creates six separate packs from clean inputs. Run each with `--formats npy`. L0 is clean. The following levels change Gaussian coordinate noise, directional coverage, random thinning and outlier replacement together. A score change cannot be attributed to just one factor.

| Level | Noise σ in mm | Retained | Density | Outliers | EA–EJ STEP and native |
|---|---:|---:|---:|---:|---:|
| [L0](levels/L0.json) | 0 | 100% | 100% | 0% | 5/8 |
| [L1](levels/L1.json) | .015 | 100% | 90% | 0% | 4/8 |
| [L2](levels/L2.json) | .035 | 90% | 75% | .5% | 0/8 |
| [L3](levels/L3.json) | .05 | 75% | 50% | 1% | 0/8 |
| [L4](levels/L4.json) | .10 | 50% | 35% | 2.5% | 0/8 |
| [L5](levels/L5.json) | .20 | 25% | 20% | 5% | 0/8 |

See the [pack hashes](levels.json). Four workers and a 360-second budget were used. These levels provide a synthetic regression test. They have no physical sensor calibration.

## RB-13 · Measured reconstructions

Prepare the 30 T-LESS pairs as described in the [track guide](TRACKS.md). Use a separate STEP output folder.

~~~powershell
python scan_run.py packs/paired runs/paired adapters/stepsculpt.py
& $fc measured.py C:\datasets\tless packs/paired --outputs runs/paired --report paired.json
~~~

The EA–EJ and EK–ET result files were identical on this track. The 0.1 mm automatic whole-model runs on EA–EJ and the corrected EK–ET build produced identical output records with 30 nonzero [adapter exits](tless-run.json) and [zero scored STEP files](tless-results.json). No distance statistics are available for a missing export. This is an output-coverage result. The real reconstruction track has no geometry pass threshold. Never count a fitted patch as a whole model.

## RB-14 · External-500

The [source list](external500.json) pins 500 STEP blobs in the [FreeCAD library](https://github.com/FreeCAD/FreeCAD-library/tree/abe9eaf5243196137c68b25dda740b30dae6a423). Follow each provider's terms. No models from this collection are hosted here. Install curl and use FreeCAD Python 1.0.2 for the preparation pass.

~~~powershell
python external.py packs/library --manifest docs/external500.json
& $fc external.py packs/library --prepare
python bench.py build packs/external500 --source packs/library/source --cad-python "$fc"
python bench.py validate packs/external500
~~~

The original selection sampled up to 1,500 candidates in deterministic folder rounds, required 8–500 faces, a diagonal between 1 and 5,000 mm, valid solids and at most 80,000 tessellated triangles. A rounded area/volume/face-count key excludes obvious duplicates. There are 177 folders and 155 multi-solid references. The local manifest SHA-256 is `ff221c027aff822c182a777bc0c90e8139f7580de60e52baec472018ff145ab9`. Variations in STEP exporters and tessellators can change generated packs. Compare matching manifests only. The library was also used in earlier development. Do not label it blind.

## RB-15 · Coordinated edits

~~~powershell
python semantic_batch.py packs/mechanical-100 runs/trial runs/affine --affine --cad-python "$fc" --jobs 8
~~~

The mapper can now bind a reference change to multiple lengths. Each `name` may carry a signed multiplier after an at sign. For example, `Dimensions.OuterDiameter@1,Dimensions.WallThickness@0.5` keeps the inside diameter constant. Restoration is verified after each sign. Floor thickness, shoulder rise, slot clearance and wall offsets have explicit mapping rules. The test is assisted by the reference and mapping development used these examples. On the corrected EK–ET build, [all 100 native models](affine100-eket.json) matched both edited references and restored their initial shape. These counts are specific to the single target dimension defined for each part. The [coordinated run](affine100.json) matched all 95 available native files on the same EA–EJ Mechanical-100 outputs. [Single-control results](mechanical100-semantic.json) stay separate. This measures alternative parameterizations and cannot establish original design intent.

## RB-16 · Commercial CAD export bridges

* **Fusion** — Load `adapters/FusionExport` as a script in Fusion, open the reconstructed solid design, run the script, enter the case ID and choose the parent output folder. It uses the [STEP export API](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_ExportManager_createSTEPExportOptions.htm).
* **SOLIDWORKS** — In Windows PowerShell 5.1 with the reconstructed part active, run `.\adapters\solidworks.ps1 -CaseId 001-stl -ExpectedTitle "Part1" -OutputRoot C:\bench\outputs`. This clears selection before [exporting the active model](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~SaveAs.html).

Both are assisted export helpers for `bench.py score`. They do not automate reverse engineering or inspect native features. Neither commercial host was available for runtime validation. Verify units, body selection and the active title before use.

## RB-17 and RB-18 · Interactive reports

The [public dashboard](https://alexzogh.github.io/RebuildCAD-Bench/) includes a rotatable deviation view for five EA–EJ Mechanical-100 examples, comparison bars grouped by compatible settings, case filters and downloadable case summaries. Drag or use the arrow keys. The color scale can be stretched to distinguish tiny residuals. Default maximum is 0.1 mm. Both directions sample 1,152 points per design with independent point-to-triangle distances. The scores use the unmodified protocol. Generate new display samples with `surface_samples.py` under FreeCAD Python, passing the pack, run, destination JSON and three-digit IDs. The public samples are embedded only when generating `docs/index.html`. Use raw results for formal comparisons. Developer-supplied summary downloads include the displayed case fields. The case comparison expands to list gains and losses. Switch the bar chart between score order and the known build sequence.

## RB-19 · Signed evidence and worker separation

With a dedicated OpenSSH signing key and a separately trusted allowed-signers file, run `python attest.py sign results.json KEY_PATH` and `python attest.py verify results.json ALLOWED_SIGNERS IDENTITY`. The file contains one principal and public key per line. Keep private keys outside the repository. The namespace is `rebuildcad-results-v1`. Verification covers the exact report bytes and checks internal consistency. It cannot authenticate the underlying execution.

On Linux with Bubblewrap, set `RB_BUNDLE` to a dedicated converter directory containing an executable `convert` that accepts input path and output directory. Select `--adapter adapters/isolated.py`. The adapter provides a read-only converter and input, private output directory, isolated network and process namespaces, and a minimal runtime. This does not isolate the CAD scorer or protect against resource exhaustion. Use a disposable, resource-limited VM for untrusted material. The worker was exercised with a control converter under Ubuntu on WSL. Private Windows StepSculpt runs used the standard adapter.

## RB-20 · Challenge

[Read the open invitation and handling rules](CHALLENGE.md). Only the inputs are released. The custodian retains all reference geometry and scoring details for individual cases.
