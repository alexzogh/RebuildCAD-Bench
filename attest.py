"""Detached signatures for audited result files using OpenSSH."""

import argparse
import subprocess
from pathlib import Path

import verify

NS = "rebuildcad-results-v1"


def sign(path, key):
    verify.audit(path)
    if Path(str(path) + ".sig").exists():
        raise FileExistsError("Signature exists")
    subprocess.run(["ssh-keygen", "-Y", "sign", "-f", key, "-n", NS, path], check=True)


def check(path, allowed, identity):
    subprocess.run(
        [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            allowed,
            "-I",
            identity,
            "-n",
            NS,
            "-s",
            str(path) + ".sig",
        ],
        input=path.read_bytes(),
        check=True,
    )
    return verify.audit(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    subs = cli.add_subparsers(required=True, dest="mode")
    for mode in ("sign", "verify"):
        p = subs.add_parser(mode)
        p.add_argument("results", type=Path)
        if mode == "sign":
            p.add_argument("key", type=Path)
        else:
            p.add_argument("allowed", type=Path)
            p.add_argument("identity")
    a = cli.parse_args()
    if a.mode == "sign":
        sign(a.results, a.key)
    else:
        print(check(a.results, a.allowed, a.identity))
