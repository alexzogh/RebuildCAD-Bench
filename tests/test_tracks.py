import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import bench
import dashboard
import packs
import verify

EXAMPLE = bench.HERE / "examples/stepsculpt-mechanical100.json"


class Tracks(unittest.TestCase):
    def test_degradation(self):
        x = np.arange(3000).reshape(-1, 3)
        y = packs.degrade(x, 19)
        self.assertEqual(y.shape, (375, 3))
        np.testing.assert_array_equal(y, packs.degrade(x, 19))
        self.assertFalse(np.array_equal(y, packs.degrade(x, 13)))
        with self.assertRaises(ValueError):
            packs.degrade(x, 19, retain=0)

    def test_public_runs(self):
        for path in EXAMPLE.parent.glob("*.json"):
            verify.audit(path)

    def test_false_pass(self):
        data = bench.read(EXAMPLE)
        data["rows"][0]["geometry"]["forward"]["max_mm"] = 2
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / "fake.json"
            bench.write(f, data)
            with self.assertRaisesRegex(ValueError, "verdict"):
                verify.audit(f)

    def test_reproduction(self):
        with patch("verify.audit", return_value=bench.read(EXAMPLE)):
            self.assertTrue(
                verify.reproduce([EXAMPLE, EXAMPLE], None)["verdicts_match"]
            )
        a = bench.read(EXAMPLE)
        a["rows"][0]["native"] = False
        with patch("verify.audit", side_effect=[a, bench.read(EXAMPLE)]):
            self.assertEqual(
                verify.reproduce([EXAMPLE, EXAMPLE], None)["different_cases"],
                ["001-stl"],
            )

    def test_html(self):
        data = bench.read(EXAMPLE)
        data["tool"] = "</script><img src=x>"
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / "local.html"
            with patch("verify.audit", return_value=data):
                dashboard.build([EXAMPLE], f)
            self.assertNotIn(data["tool"], f.read_text(encoding="utf8"))

    @unittest.skipUnless(os.getenv("CAD_PYTHON"), "Set CAD_PYTHON")
    def test_holdout(self):
        import zipfile

        with tempfile.TemporaryDirectory() as root:
            private = Path(root) / "private"
            out = Path(root) / "inputs.zip"
            packs.blind(os.environ["CAD_PYTHON"], private, out, 2)
            with zipfile.ZipFile(out) as z:
                self.assertEqual(
                    set(z.namelist()),
                    {f"{i:03}-{k}/input.{k}" for i in [1, 2] for k in ["stl", "npy"]},
                )
            ref = bench.validate(private)
            self.assertEqual(len(ref["cases"]), 2)
            self.assertNotIn(ref["seed"].encode(), out.read_bytes())

    @unittest.skipUnless(os.getenv("CAD_PYTHON"), "Set CAD_PYTHON")
    def test_families(self):
        subprocess.run(
            [
                os.environ["CAD_PYTHON"],
                "-c",
                """import mechanical as m,inspect_cad as ins
for i in range(20):
 a,s=m.design(i,'rb1')
 assert ins.features(a)
 for factor in (.95,1.05):
  z,_=m.design(i,'rb1',factor)
  m.cad.checked(z)
  assert not m.cad.same(m.cad.fingerprint(a),m.cad.fingerprint(z)),s
assert ins.features(m.design(0,'rb1')[0])['bore']==4
assert ins.features(m.design(12,'rb1')[0])['pocket_floor']==1
""",
            ],
            cwd=bench.HERE,
            check=True,
        )
