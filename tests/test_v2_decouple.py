"""Tests for RebuildCAD-Bench v2 decoupling, rotation invariance, and control-loss checks."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import bench
import dashboard
import semantic_batch

_spec = importlib.util.spec_from_file_location("bench_v2", bench.HERE / "v2/bench.py")
bench_v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench_v2)


class DecouplingTests(unittest.TestCase):
    def test_semantic_core_has_no_vendor_parameter_names(self):
        src = (bench.HERE / "semantic_batch.py").read_text(encoding="utf-8")
        for vendor_token in (
            "StationZ2Rise",
            "Cutout1StartX",
            "WebGapX1",
            "DomeRadius",
            "FloorZ1",
            "Boss1Width",
        ):
            self.assertNotIn(vendor_token, src)

    def test_external_mapping_rules_roundtrip(self):
        rules, digest = semantic_batch.load_rules(
            bench.HERE / "adapters/mappings/stepsculpt-affine.json"
        )
        self.assertEqual(len(digest), 64)
        trials = [
            {"control": "Dimensions.Cutout1StartX", "original_mm": 4.0},
            {"control": "Dimensions.Cutout1StartY", "original_mm": 4.0},
            {"control": "Dimensions.Cutout1Length", "original_mm": 72.0},
            {"control": "Dimensions.Cutout1Width", "original_mm": 42.0},
            {"control": "Dimensions.Length", "original_mm": 80.0},
            {"control": "Dimensions.Width", "original_mm": 50.0},
        ]
        case = {"control": "wall", "mm": 4.0}
        self.assertEqual(semantic_batch.correspondence(case, trials), [])
        self.assertEqual(
            semantic_batch.correspondence(case, trials, rules=rules),
            [
                "Dimensions.Cutout1StartX,Dimensions.Cutout1StartY,"
                "Dimensions.Cutout1Length@-2,Dimensions.Cutout1Width@-2"
            ],
        )

    def test_dashboard_has_no_hardcoded_stepsculpt_filenames(self):
        src = (bench.HERE / "dashboard.py").read_text(encoding="utf-8")
        self.assertNotIn("stepsculpt-mechanical100.json", src)
        self.assertNotIn("stepsculpt-eket-100.json", src)

    def test_compare_detects_control_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = {
                "protocol": bench_v2.PROTOCOL,
                "pack": "0" * 64,
                "mode": "run",
                "formats": ["stl"],
                "designs": 1,
                "timeout": 360,
                "jobs": 1,
                "native": True,
                "worker": bench_v2.sha(bench_v2.HERE / "cad_worker.py"),
                "runner": bench_v2.sha(bench_v2.HERE / "bench.py"),
                "freecad": "1.0.2",
            }
            make = lambda ctrls: {
                "tool": "Test",
                "suite": "test",
                "settings": settings,
                "adapter": "1" * 64,
                "rows": [
                    {
                        "case": "001-stl",
                        "format": "stl",
                        "title": "plate",
                        "step": True,
                        "native": True,
                        "controls": ctrls,
                        "edits": 2 * ctrls,
                        "passed_edits": 2 * ctrls,
                        "seconds": 1.0,
                        "artifacts": {},
                        "status": "native_pass",
                    }
                ],
                "summary": {
                    "stl": {
                        "inputs": 1,
                        "step": 1,
                        "native": 1,
                        "edits": 2 * ctrls,
                        "passed_edits": 2 * ctrls,
                        "controls": ctrls,
                    }
                },
            }
            a = root / "a.json"
            b = root / "b.json"
            bench_v2.write(a, make(8))
            bench_v2.write(b, make(3))
            bench_v2.compare([a, b], fail_on_regression=True, fail_on_control_loss=False)
            with self.assertRaises(SystemExit):
                bench_v2.compare([a, b], fail_on_regression=False, fail_on_control_loss=True)

    def test_rotated_mechanical_and_v2_sampling_with_freecad(self):
        fc = os.environ.get("CAD_PYTHON")
        if not fc:
            self.skipTest("Set CAD_PYTHON for FreeCAD integration")
        script = (
            "import sys; sys.path.insert(0, r'" + str(bench.HERE) + "');"
            "sys.path.insert(0, r'" + str(bench.HERE / "v2") + "');"
            "import mechanical, inspect_cad, cad_worker;"
            "s0, _ = mechanical.design(12, 'rb1', rotate=False);"
            "s1, _ = mechanical.design(12, 'rb1', rotate=True);"
            "f0 = inspect_cad.features(s0);"
            "f1 = inspect_cad.features(s1);"
            "assert f0['pocket_floor'] == f1['pocket_floor'] >= 1, (f0, f1);"
            "cmp2 = cad_worker.compare(s0, s0, protocol='rebuildcad/2');"
            "assert cmp2['pass'] and cmp2['forward']['samples'] >= 10000, cmp2;"
            "print('V2_CAD_OK', f1['pocket_floor'], cmp2['forward']['samples'])"
        )
        proc = subprocess.run([fc, "-c", script], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("V2_CAD_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
