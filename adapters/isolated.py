"""Linux Bubblewrap adapter. Bind a converter bundle and one input only."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

source, job = map(Path, sys.argv[1:])
bundle = Path(os.environ["RB_BUNDLE"]).resolve(strict=True)
if not (bundle / "convert").is_file():
    raise FileNotFoundError("Need an executable convert in RB_BUNDLE")
with tempfile.TemporaryDirectory() as tmp:
    cmd = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--clearenv",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--ro-bind",
        "/usr",
        "/usr",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
    ]
    for path in ["/lib", "/lib64", "/bin", "/sbin"]:
        if Path(path).exists():
            cmd += ["--ro-bind", path, path]
    cmd += [
        "--ro-bind",
        str(bundle),
        "/app",
        "--ro-bind",
        str(source),
        "/input/" + source.name,
        "--bind",
        tmp,
        "/out",
        "--chdir",
        "/out",
        "/app/convert",
        "/input/" + source.name,
        "/out",
    ]
    subprocess.run(cmd, check=True)
    for name in ("model.step", "model.FCStd"):
        src = Path(tmp) / name
        if (
            src.is_file()
            and not src.is_symlink()
            and src.stat().st_size <= 512 * 1024 * 1024
        ):
            shutil.copyfile(src, job / name)
