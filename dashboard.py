"""Build a static dashboard from audited reports. No uploads or network access."""

import json
import sys
from pathlib import Path

import bench
import verify


def build(paths, dest):
    sets = []
    for path in paths:
        data = verify.audit(path)
        evidence = {}
        if path.resolve() == bench.HERE / "examples/stepsculpt-mechanical100.json":
            extra = bench.read(bench.HERE / "docs/mechanical100-semantic.json")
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
                    suite=data["suite"],
                    settings=data["settings"],
                    format=fmt,
                    rows=rows,
                )
            )
    html = (bench.HERE / "docs/template.html").read_text(encoding="utf8")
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
