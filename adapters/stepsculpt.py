"""Adapter for an independently installed StepSculpt CLI. No private imports."""

import os
import subprocess
import sys
from pathlib import Path

source, job = map(Path, sys.argv[1:])
exe = os.environ["STEPSCULPT_CLI"]
route = "--best-stl" if source.suffix.lower() == ".stl" else "--auto-solid"
sys.exit(
    subprocess.call(
        [exe, "native", route, "--tol", "0.1", str(source), str(job / "model.FCStd")]
    )
)
