"""Generic bridge for a converter with a two-argument command line."""

import os
import subprocess
import sys
from pathlib import Path

source, job = map(Path, sys.argv[1:])
# Copy this file and adapt only these arguments to your installed converter.
# Return 0 on success. Optionally also write model.FCStd in the job directory.
sys.exit(
    subprocess.call([os.environ["CONVERTER_CLI"], str(source), str(job / "model.step")])
)
