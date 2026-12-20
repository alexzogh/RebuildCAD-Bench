"""Fetch independent STEP references from the pinned FreeCAD library, locally."""

import argparse
import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import bench as b

REV = "abe9eaf5243196137c68b25dda740b30dae6a423"


def select(tree):
    b.check(tree["sha"] == REV and not tree["truncated"], "Incomplete library")
    groups = {}
    for x in sorted(
        tree["tree"], key=lambda x: hashlib.sha256(x["path"].encode()).digest()
    ):
        if x["path"].lower().endswith((".stp", ".step")) and 2000 < x["size"] < 1200000:
            groups.setdefault(x["path"].rsplit("/", 1)[0], []).append(x)
    seen = set()
    for i in range(max(map(len, groups.values()))):
        for g in groups.values():
            if i < len(g) and g[i]["sha"] not in seen:
                seen.add(g[i]["sha"])
                yield g[i]


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def fetch(folder, items):
    def one(x):
        p = folder / (x["sha"] + ".step")
        if not p.exists() or blob(p.read_bytes()) != x["sha"]:
            url = (
                "https://raw.githubusercontent.com/FreeCAD/FreeCAD-library/"
                + REV
                + "/"
                + quote(x["path"])
            )
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--max-time",
                    "60",
                    "--retry",
                    "2",
                    url,
                    "-o",
                    str(p),
                ],
                check=True,
            )
        b.check(blob(p.read_bytes()) == x["sha"], "Wrong source")

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, items))


def prepare(folder):
    import cad_worker as c

    source = folder / "source"
    source.mkdir(exist_ok=True)
    accepted = []
    seen = set()
    for x in b.read(folder / "candidates.json"):
        path = folder / (x["sha"] + ".step")
        b.check(blob(path.read_bytes()) == x["sha"], "Changed source")
        try:
            shape = c.checked(c.Part.read(str(path)))
            if not (
                1 < shape.BoundBox.DiagonalLength < 5000
                and 8 <= len(shape.Faces) <= 500
            ):
                continue
            key = (round(shape.Volume, 3), round(shape.Area, 3), len(shape.Faces))
            if key in seen or len(c.triangles(shape)) > 80000:
                continue
            seen.add(key)
            accepted.append(
                dict(
                    path=x["path"],
                    sha=x["sha"],
                    faces=len(shape.Faces),
                    solids=len(shape.Solids),
                )
            )
            (source / f"{len(accepted):03}.step").write_bytes(path.read_bytes())
            if len(accepted) == 500:
                break
        except Exception:
            continue
    b.write(folder / "selected.json", accepted)
    b.check(len(accepted) == 500, "Increase --limit")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--limit", type=int, default=900)
    p.add_argument("--manifest", type=Path)
    a = p.parse_args()
    if a.prepare:
        prepare(a.folder)
    else:
        a.folder.mkdir(exist_ok=True, parents=True)
        tree = a.folder / "tree.json"
        if not tree.exists():
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    f"https://api.github.com/repos/FreeCAD/FreeCAD-library/git/trees/{REV}?recursive=1",
                    "-o",
                    str(tree),
                ],
                check=True,
            )
        items = list(select(b.read(tree)))
        if a.manifest:
            desired = b.read(a.manifest)
            index = {i["sha"]: i for i in items}
            items = [index[x["sha"]] for x in desired]
        else:
            items = items[: a.limit]
        b.write(a.folder / "candidates.json", items)
        fetch(a.folder, items)
