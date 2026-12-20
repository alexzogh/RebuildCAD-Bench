import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bench


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pack = self.root / "pack"
        folder = self.pack / "001"
        folder.mkdir(parents=True)
        for name in bench.FILES:
            (folder / name).write_bytes(name.encode())
        self.case = {
            "id": "001",
            "name": "mock",
            "files": {n: bench.sha(folder / n) for n in bench.FILES},
        }
        bench.write(
            self.pack / "manifest.json",
            {"schema": bench.PROTOCOL, "units": "mm", "cases": [self.case]},
        )
        self.args = SimpleNamespace(
            cad_python="unused",
            pack=self.pack,
            out=self.root,
            adapter=self.root / "a.py",
            timeout=1,
            mode="run",
            native=False,
        )

    def test_tampering(self):
        bench.validate(self.pack)
        (self.pack / "001/input.npy").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            bench.validate(self.pack)

    def test_missing_output(self):
        self.args.adapter.write_text("pass")
        self.assertEqual(
            bench.evaluate(self.args, self.case, "stl")["status"], "missing_step"
        )

    def test_timeout(self):
        self.args.adapter.write_text("import time;time.sleep(10)")
        self.assertEqual(
            bench.evaluate(self.args, self.case, "stl")["status"], "adapter_timeout"
        )

    def test_error_is_a_miss(self):
        self.args.adapter.write_text("raise SystemExit(3)")
        row = bench.evaluate(self.args, self.case, "stl")
        self.assertEqual(row["status"], "adapter_error")
        self.assertEqual(bench.summary([row])["inputs"], 1)
        self.assertFalse(row["step"])

    def test_score_only_trusted_native(self):
        self.args.adapter.write_text(
            "from pathlib import Path;Path('model.step').touch();Path('model.FCStd').touch()"
        )
        with patch(
            "bench.cad", return_value={"freecad": "mock", "data": {"pass": True}}
        ) as worker:
            row = bench.evaluate(self.args, self.case, "stl")
            self.assertEqual(worker.call_count, 1)
            self.assertTrue(row["step"])
            self.assertEqual(row["status"], "native_disabled")

    def test_incomparable_or_regressing(self):
        a, b = self.root / "a.json", self.root / "b.json"
        row = {
            "case": "001-stl",
            "format": "stl",
            "native": False,
            "step": True,
            "controls": 0,
            "edits": 0,
            "passed_edits": 0,
        }
        data = {
            "settings": {
                "protocol": bench.PROTOCOL,
                "designs": 1,
                "formats": ["stl"],
                "pack": "A",
            },
            "tool": "first",
            "rows": [row],
            "summary": {"stl": bench.summary([row])},
        }
        bench.write(a, data)
        row["step"] = False
        bench.write(b, data)
        with self.assertRaises(ValueError):
            bench.compare([a, b])
        data["summary"]["stl"] = bench.summary([row])
        bench.write(b, data)
        with self.assertRaises(SystemExit):
            bench.compare([a, b], True)
        data["settings"]["pack"] = "B"
        bench.write(b, data)
        with self.assertRaises(ValueError):
            bench.compare([a, b])
        data["settings"]["pack"] = "A"
        data["rows"] = []
        bench.write(b, data)
        with self.assertRaises(ValueError):
            bench.compare([a, b])


@unittest.skipUnless(os.getenv("CAD_PYTHON"), "Set CAD_PYTHON for FreeCAD integration")
class Geometry(unittest.TestCase):
    def test_reference_wrong_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = Path(os.environ["CAD_PYTHON"])
            pack = root / "pack"
            bench.build(
                SimpleNamespace(pack=pack, source=None, scans=None, cad_python=python)
            )
            bench.validate(pack)
            outputs = root / "outputs"
            # Self-comparison is a scorer control, never a product score.
            for dest, src in [("007", "007"), ("002", "001")]:
                job = outputs / (dest + "-stl")
                job.mkdir(parents=True)
                shutil.copyfile(pack / src / "reference.step", job / "model.step")
            args = SimpleNamespace(
                pack=pack,
                mode="score",
                outputs=outputs,
                out=root / "run",
                cad_python=python,
                formats=["stl"],
                jobs=1,
                timeout=360,
                native=False,
                tool="control",
            )
            bench.execute(args)
            data = bench.read(args.out / "results.json")
            self.assertEqual(data["summary"]["stl"]["step"], 1)
            self.assertEqual(data["rows"][1]["status"], "geometry_failed")
            self.assertEqual(data["rows"][6]["status"], "step_only")
            self.assertEqual(data["rows"][0]["status"], "missing_step")
            self.assertEqual(len(data["rows"]), 8)
            self.assertTrue((args.out / "report.html").exists())
