# Extended evaluation tracks · v1.1

The [v1 geometry and native rules](PROTOCOL.md) remain unchanged. The commands below use PowerShell, Python 3.10+ with NumPy, and `$fc` pointing to the Python executable bundled with FreeCAD 1.0.2. Run trusted software only. Store private data outside this checkout. Use fresh output paths.

## RB-01 and RB-02 · Fixed mechanical packs

[Get both archives](https://github.com/alexzogh/RebuildCAD-Bench/releases/tag/v1.1.0). Extract under `packs/` and run `python bench.py validate packs/mechanical-100`. The first 100 designs of Mechanical-500 are Mechanical-100. Do not pool them. The 20 families each have 5 or 25 variations, respectively. Mesh digests are unique within the 500. Variants share constructions and are statistically correlated.

| Pack | ZIP SHA-256 | Manifest SHA-256 |
|---|---|---|
| 100 | `710fe57b53d29d3adb5ad99df189f327e6559afc0ddcd9cdb6eecabee0c88d33` | `84a55dc9866517f849ab21323ad9238924fe630cf742584244e92709e13b31aa` |
| 500 | `431e1c53918f3b00ff0384ba43414fde99674e7b33b756467e577282828d0251` | `163db72fb652c3c7cc419754855e5bd825edbd27af52bdda11ad83fb52d84093` |

~~~powershell
$fc = "C:\Program Files\FreeCAD 1.0\bin\python.exe"
& $fc mechanical.py packs/full 500 rb1
python packs.py subset packs/full packs/short
python packs.py archive packs/short short.zip
python bench.py run packs/mechanical-100 runs/trial --adapter adapters/example.py --tool "Product 1" --jobs 8 --timeout 360 --formats stl --native --cad-python "$fc"
~~~

The generator covers mounts, flanges, counterbores, blind holes, tubes, hubs, shafts, pulleys, tapered bushings, rails, channels, angles, pockets, islands, fins, rounded blocks, bends, hollow elbows, domes and pairs. Use the released bytes for direct comparisons.

## RB-03 · Controlled scan degradation

~~~powershell
python packs.py degrade packs/mechanical-100 packs/noisy --noise 0.035 --retain 0.75 --density 0.5 --outliers 0.01
~~~

Score with `--formats npy`. A seeded directional crop keeps the requested fraction, then random thinning, Gaussian coordinate noise (standard deviation in mm) and replacement with uniformly distributed bounding-box outliers follow. The defaults retain 6,144 points per cloud. The STL remains clean. These are synthetic perturbations, with no sensor calibration implied.

## RB-04 · Real reconstruction track

Obtain [T-LESS tless_models.zip](https://huggingface.co/datasets/bop-benchmark/tless/tree/main) separately under the dataset provider's terms. Use a directory containing `models_cad` and `models_reconst`. [Pair fingerprints](tless-pairs.json) record the local inputs used for import testing. Only checksums are distributed.

~~~powershell
& $fc measured.py C:\datasets\tless packs/paired
& $fc measured.py C:\datasets\tless packs/paired --outputs outputs/tless --report tless-results.json
~~~

For each of 30 objects convert `packs/paired/001-scan/scan.npy` etc. to `outputs/tless/001-scan/model.step`. The source is sampled from a real scan-derived reconstruction, not raw sensor frames. Its counterpart is the paired CAD mesh in the dataset frame. Both directions use 384 deterministic surface samples against the opposite triangles. Report p95 and maximum distances, invalid and missing cases. Model-to-scan registration error and differences between physical and nominal geometry can affect results. This track has no STEP ground-truth pass threshold. For measured NPY/STEP pairs use the separate `bench.py build --source ... --scans ...` path.

## RB-05 · Feature evidence

~~~powershell
& $fc inspect_cad.py features packs/mechanical-100 runs/trial feature-report.json
~~~

The report compares per-case counts of analytical surfaces, cylindrical bore/boss candidates, quarter rounds, repeated bore radii, inner loops, recessed floors, toroidal bends and spline edges consistent with a Z-axis helix. These are geometric cues. They cannot establish feature history, thread specification or a pattern constraint. Extra face splits and alternate parameterizations affect precision. Matched counts are the sum of per-class minima, with missing models contributing zero. Inspect per-case evidence alongside STEP accuracy.

## RB-06 and RB-07 · Semantic edits and native adapters

Each generated design has one intended control. Map it to a corresponding native parameter before testing. Compare the baseline and two regenerated models to the expected geometry at 95% and 105%, checking restoration each time. Incorrectly mapping a different active dimension should fail. Keep track of all cases without a usable mapping. This separate assisted test does not change automatic native scores.

~~~powershell
& $fc inspect_cad.py semantic packs/mechanical-100 001 runs/trial/001-stl/job/model.FCStd Dimensions.HoleDiameter runs/hole
& $fc inspect_cad.py semantic packs/mechanical-100 001 examples/plate_cq.py diameter runs/cq --engine cadquery --python "$cadpy"
& $fc inspect_cad.py semantic packs/mechanical-100 001 examples/plate_b3d.py diameter runs/b3d --engine build123d --python "$cadpy"
~~~

For scripted CAD, set `$cadpy` to a separate Python interpreter with the corresponding package (tested with Python 3.12, CadQuery 2.8.0 and build123d 0.15.0). A trusted source must expose `build(**overrides)` returning a native object, with defaults reproducing the original, and accept the named dimension in mm. A fresh process rebuilds each variant. The included plates are adapter calibration examples and cannot count toward reconstruction results.

### Assisted batch test

~~~powershell
python semantic_batch.py packs/mechanical-100 runs/trial runs/mappings --cad-python "$fc" --jobs 4
~~~

The mapper looks only at passing native cases. It accepts exactly one control within 0.001 mm of the target with a matching name fragment (Diameter, CornerRadius or WallThickness). Multiple plausible controls and unsupported types stay unmapped. Evidence includes changed geometry and restoration. No search for an alternative control after failure is permitted.

[StepSculpt Mechanical-100 semantic results](mechanical100-semantic.json) cover 62 matching cases, five nonmatching hollow elbows, 28 without unique supported mappings and five without passing native outputs. The reference elbow keeps the bore fixed when the outer diameter changes. The reconstructed elbow exposes independent wall thickness and keeps it fixed. Both models regenerate. The test measures one specified design intent.

## RB-08 · Blind testing

~~~powershell
python packs.py blind D:\private\vault D:\private\challenge.zip --cad-python "$fc" --size 40
python bench.py score D:\private\vault runs/blind --outputs outputs/blind --tool "Submitted exports" --cad-python "$fc"
~~~

A custodian keeps the vault offline and posts both digests before accepting submissions. Send only the challenge archive after freezing the tool and budget. Return `001-stl/model.step` and `001-npy/model.step` etc. Keep input files away from the reference machine. For automatic claims the custodian must supervise execution or independently rerun a frozen adapter on an isolated machine. `score` alone only validates exports. Rotate after disclosure. These are withheld parameter variants, not unknown construction families.

First reserved challenge, 40 designs with no identical public STL hashes. Manifest `cba8361e2464ec36856600fc5667fc081592a86e18d25b366a0f943e20ae6fe6`. Inputs `ebf0e5ef070e77936c8fa1a0feb47c4f053d5879a28ab6a40a19e8ab3db47e74`. Neither file is included.

## RB-09 and RB-10 · Publish and reproduce

~~~powershell
python verify.py runs/trial/results.json --pack packs/mechanical-100
python dashboard.py local.html runs/trial/results.json runs/repeat/results.json
python verify.py runs/trial/results.json --pack packs/mechanical-100 --rerun runs/repeat/results.json
~~~

The dashboard runs offline and groups matching settings. Filter or search the case table without changing the overall denominators. `python dashboard.py docs/index.html` regenerates the public dashboard from the examples. CI checks the generated page.

[Submit a result](https://github.com/alexzogh/RebuildCAD-Bench/issues/new?template=results.md) with build digest, environment, assistance and report. Reviewers must validate the same manifest and reproduce the frozen run independently. The checker recomputes verdicts from reported metrics and compares case statuses, pass flags and edit counts. It does not authenticate provenance or require identical timings or floating-point measurements. Record differences in the issue. Only a separate reviewer who ran the tool and inspected evidence may attest independence. Never execute untrusted attachments on a privileged runner.
