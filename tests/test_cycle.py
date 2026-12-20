import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import attest
import bench
import external
import levels
import semantic_batch


class Cycle(unittest.TestCase):
    def test_order(self):
        self.assertEqual(list(levels.LEVELS), ["L" + str(i) for i in range(6)])
        noise = [x["noise"] for x in levels.LEVELS.values() if x]
        self.assertEqual(noise, sorted(noise))

    def test_compound(self):
        values = {"OuterDiameter": 8, "WallThickness": 1.6}
        trials = [
            dict(control="Dimensions." + k, original_mm=v) for k, v in values.items()
        ]
        case = dict(control="outer_diameter", mm=8)
        # Neutral core returns single-control match only without converter rules.
        self.assertEqual(
            semantic_batch.correspondence(case, trials), ["Dimensions.OuterDiameter"]
        )
        rules, _ = semantic_batch.load_rules(
            bench.HERE / "adapters/mappings/stepsculpt-affine.json"
        )
        self.assertEqual(
            semantic_batch.correspondence(case, trials, rules=rules),
            ["Dimensions.OuterDiameter@1,Dimensions.WallThickness@0.5"],
        )
        self.assertEqual(
            semantic_batch.choose(case, trials), ["Dimensions.OuterDiameter"]
        )

    def test_library(self):
        with self.assertRaises(ValueError):
            list(external.select(dict(sha=external.REV, truncated=True)))
        rows = [
            dict(path=k, sha=k[-5], size=7500)
            for k in ["a/1.stp", "b/2.stp", "c/1.stp"]
        ]
        self.assertEqual(
            len(
                list(
                    external.select(dict(sha=external.REV, truncated=False, tree=rows))
                )
            ),
            2,
        )

    @unittest.skipUnless(shutil.which("ssh-keygen"), "Needs OpenSSH")
    def test_attest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = root / "ephemeral"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True
            )
            allowed = root / "allowed"
            allowed.write_text("test " + key.with_suffix(".pub").read_text())
            path = root / "result.json"
            shutil.copyfile(bench.HERE / "examples/stepsculpt-8023559.json", path)
            attest.sign(path, key)
            attest.check(path, allowed, "test")
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaises(subprocess.CalledProcessError):
                attest.check(path, allowed, "test")
