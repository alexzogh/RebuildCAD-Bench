"""Build a static dashboard from audited reports. No uploads or network access."""

import json
import sys
from pathlib import Path

import bench
import verify


def build(paths, dest, semantic_map=None):
    sets = []
    semantic_map = dict(semantic_map or {})
    index_file = bench.HERE / "docs/semantic_index.json"
    default_index = bench.read(index_file) if index_file.is_file() else {}
    for path in paths:
        data = verify.audit(path)
        evidence = {}
        semantic_track = None
        extra_path = semantic_map.get(path.name)
        if extra_path is None:
            sidecar = path.with_suffix(".semantic.json")
            if sidecar.is_file():
                extra_path = sidecar
            elif (
                path.resolve().parent == bench.HERE / "examples"
                and path.name in default_index
            ):
                extra_path = bench.HERE / "docs" / default_index[path.name]
        if extra_path is not None and Path(extra_path).is_file():
            extra = bench.read(Path(extra_path))
            semantic_track = extra["track"]
            bench.check(
                extra["pack"] == data["settings"]["pack"]
                and extra["tool"] == data["tool"],
                "Semantic report mismatch",
            )
            evidence = {r["case"]: r["status"] for r in extra["rows"]}
        for fmt in data["settings"]["formats"]:
            rows = []
            for r in data["rows"]:
                if r["format"] != fmt:
                    continue
                g = r.get("geometry")
                rows.append(
                    [
                        r["case"],
                        r["title"],
                        r["step"],
                        r["native"],
                        r["passed_edits"],
                        r["edits"],
                        r["seconds"],
                        max(g[d]["max_mm"] for d in ("forward", "reverse"))
                        if g
                        else None,
                        r["status"],
                        evidence.get(r["case"]),
                    ]
                )
            sets.append(
                dict(
                    tool=data["tool"],
                    semantic=semantic_track,
                    suite=data["suite"],
                    settings=data["settings"],
                    format=fmt,
                    rows=rows,
                )
            )
    html = (bench.HERE / "docs/template.html").read_text(encoding="utf8")
    docs = bench.HERE / "docs"
    public = dest.resolve() == docs / "index.html"
    lab = (docs / "lab.html").read_text(encoding="utf8")
    surfaces = bench.read(docs / "surfaces.json") if public else {}
    if not public:
        lab = "<div hidden>" + lab + "</div>"
    html = (
        html.replace("<!--LAB-->", lab)
        .replace(
            "/*SURFACES*/{}",
            json.dumps(surfaces, separators=(",", ":")).replace("<", "\\u003c"),
        )
        .replace("/*LABJS*/", (docs / "lab.js").read_text(encoding="utf8"))
    )
    if public:
        ladder = bench.read(docs / "levels.json")
        levels = {}
        for item in ladder["levels"]:
            run = verify.audit(docs / "levels" / (item["level"] + ".json"))
            bench.check(
                run["settings"]["pack"] == item["pack"]
                and run["summary"]["npy"]["inputs"] == 8,
                "Wrong level",
            )
            levels[item["level"]] = run["summary"]["npy"]["step"]
        html = html.replace("/*LEVELS*/{}", json.dumps(levels))
    dest.write_bytes(
        html.replace(
            "/*DATA*/[]",
            json.dumps(sets, ensure_ascii=True, allow_nan=False).replace(
                "<", "\\u003c"
            ),
        ).encode()
    )


if __name__ == "__main__":
    build(
        [Path(p) for p in sys.argv[2:]]
        or sorted((bench.HERE / "examples").glob("*.json"), reverse=True),
        Path(sys.argv[1]),
    )
