"""Check public submissions and compare reproduction evidence without executing adapters."""

import argparse
import contextlib
import io
import json
import math
import sys
from pathlib import Path

import bench as b


def audit(path, pack=None):
    data = b.read(path)
    with contextlib.redirect_stdout(io.StringIO()):
        b.compare([path])
    s = data["settings"]
    b.check(
        s["worker"] == b.sha(b.HERE / "cad_worker.py")
        and s["runner"] == b.sha(b.HERE / "bench.py"),
        "Unknown scorer",
    )
    b.check(
        s["mode"] in ("run", "score")
        and s["formats"] == sorted(set(s["formats"]))
        and set(s["formats"]) <= {"npy", "xyz", "stl", "scan"}
        and not {"npy", "xyz"} <= set(s["formats"]),
        "Bad track",
    )
    b.check(
        type(s["native"]) is bool and type(s["jobs"]) is int and 1 <= s["jobs"] <= 32,
        "Invalid runtime",
    )
    if pack:
        ref = b.validate(pack)
        b.check(
            s["pack"] == b.sha(pack / "manifest.json")
            and len(ref["cases"]) == s["designs"]
            and data["suite"] == ref["suite"],
            "Wrong manifest",
        )
    for r in data["rows"]:
        if pack:
            b.check(
                r["title"] == ref["cases"][int(r["case"].split("-")[0]) - 1]["name"],
                "Wrong design",
            )
        b.check(
            all(type(r[k]) is bool for k in ("step", "native"))
            and all(type(r[k]) is int for k in ("controls", "edits", "passed_edits")),
            "Bad counters",
        )
        b.check(
            not r["edits"]
            or (s["native"] and r["step"] and "model.FCStd" in r["artifacts"]),
            "Missing native evidence",
        )
        b.check(
            r["native"]
            == bool(
                r.get("fully_constrained")
                and r["edits"]
                and r["edits"] == r["passed_edits"]
            ),
            "Native mismatch",
        )
        if s["mode"] == "run":
            b.check(
                data["adapter"]
                and 0 < s["timeout"] <= 86400
                and math.isfinite(r["seconds"])
                and r["seconds"] >= 0,
                "Missing run evidence",
            )
        g = r.get("geometry")
        if g is None:
            b.check(not r["step"], "Missing STEP metrics")
            continue
        b.check(
            "model.step" in r["artifacts"] and r["freecad"] == s["freecad"],
            "Missing STEP evidence",
        )
        for side in ("forward", "reverse"):
            d = g[side]
            b.check(
                384 <= d["samples"] <= 512
                and 0 <= d["p95_mm"] <= d["max_mm"] < math.inf,
                "Bad distance",
            )
        errors = [g["area_error"], g["volume_error"]]
        b.check(all(0 <= v < math.inf for v in errors), "Bad error")
        passed = (
            0 < g["expected_solids"] == g["actual_solids"]
            and max(errors) <= 0.01
            and max(g[k]["max_mm"] for k in ("forward", "reverse")) <= 0.1
        )
        b.check(passed == r["step"] == g["pass"], "Geometry verdict mismatch")
    return data


def reproduce(paths, pack):
    a, z = [audit(p, pack) for p in paths]
    b.check(
        all(a[k] == z[k] for k in ("tool", "settings", "adapter", "suite")),
        "Different methods",
    )
    keys = ("step", "native", "controls", "edits", "passed_edits", "status")
    differences = [
        r["case"]
        for r, t in zip(a["rows"], z["rows"])
        if any(r[k] != t[k] for k in keys)
    ]
    return dict(
        reports=[b.sha(p) for p in paths],
        different_cases=differences,
        verdicts_match=not differences,
        independence="requires human review",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("results", type=Path)
    p.add_argument("--pack", type=Path)
    p.add_argument("--rerun", type=Path)
    a = p.parse_args()
    if a.rerun:
        b.check(a.pack, "Provide --pack for reproduction")
        result = reproduce([a.results, a.rerun], a.pack)
        print(json.dumps(result, indent=2))
        sys.exit(int(not result["verdicts_match"]))
    print(audit(a.results, a.pack)["summary"])
