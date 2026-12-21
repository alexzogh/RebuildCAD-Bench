"""Converter-neutral, reference-assisted semantic edit mapper.

Core mapping logic contains no converter-specific parameter names. Assisted
multi-parameter affine rules must be supplied explicitly via `--mapping-rules`
so their provenance and SHA-256 are recorded in the report.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench as b


def choose(case, trials):
    """Neutral single-control discovery by value match and generic CAD keyword."""
    labels = {
        "wall": ("WallThickness", "Wall"),
        "fillet_radius": ("CornerRadius", "FilletRadius", "Radius"),
        "radius": ("Radius",),
        "depth": ("Depth", "PocketDepth"),
        "fin_height": ("FinHeight", "Height"),
    }
    if "diameter" in case["control"]:
        keywords = ("Diameter",)
    else:
        keywords = labels.get(case["control"], ())
    if not keywords:
        return []
    return sorted(
        {
            row["control"]
            for row in trials
            if abs(row["original_mm"] - case["mm"]) < 0.001
            and any(k in row["control"] for k in keywords)
        }
    )


def _eval_target(expr, values, mm):
    """Safely evaluate declarative affine predicates without eval()."""
    expr = expr.strip()
    if expr == "mm":
        return mm
    for sep, sign in ((" - 2*mm", -2.0), (" + 2*mm", 2.0), (" - mm", -1.0), (" + mm", 1.0)):
        if expr.endswith(sep):
            ref = expr[: -len(sep)].strip()
            if ref not in values:
                return None
            return values[ref] + sign * mm
    return None


def apply_rules(case, trials, rules):
    """Apply declarative converter-supplied affine rules, falling back to `choose`."""
    values = {t["control"]: t["original_mm"] for t in trials}
    mm = case["mm"]
    for rule in rules:
        if rule.get("control") != case["control"]:
            continue
        if any(k not in values for k in rule.get("require_present", [])):
            continue
        ok = True
        for name, target_expr in rule.get("require_value", {}).items():
            target = _eval_target(target_expr, values, mm)
            if target is None or name not in values or abs(values[name] - target) >= 0.001:
                ok = False
                break
        if not ok:
            continue
        for name, target_expr in rule.get("require_expr", {}).items():
            target = _eval_target(target_expr, values, mm)
            if target is None or name not in values or abs(values[name] - target) >= 0.001:
                ok = False
                break
        if ok:
            return [rule["mapping"]]
    return choose(case, trials)


def load_rules(path):
    data = b.read(path)
    b.check(data.get("schema") == "rebuildcad-mapping/1", "Unsupported mapping schema")
    return data["rules"], b.sha(path)


def correspondence(case, trials, rules=None):
    """Map a reference control using neutral discovery or supplied affine rules."""
    if rules is not None:
        return apply_rules(case, trials, rules)
    return choose(case, trials)


def batch(pack, run, out, cad, jobs, fmt, affine=False, mapping_rules=None):
    spec = b.validate(pack)
    data = b.read(run / "results.json")
    b.check(
        data["settings"]["pack"] == b.sha(pack / "manifest.json")
        and data["settings"]["native"]
        and fmt in data["settings"]["formats"],
        "Wrong run",
    )
    rules, rules_sha = (None, None)
    if mapping_rules is not None:
        rules, rules_sha = load_rules(mapping_rules)
    elif affine:
        raise ValueError(
            "--affine requires an explicit converter rule file via --mapping-rules"
        )
    index = {r["case"]: r for r in data["rows"]}
    out.mkdir(parents=True)

    def one(case):
        key = case["id"] + "-" + fmt
        root = run / key
        result = dict(case=key, expected=case["control"], status="missing")
        if not index[key]["native"]:
            return result
        model = root / "job/model.FCStd"
        b.check(
            b.sha(model) == index[key]["artifacts"]["model.FCStd"],
            "Changed native output",
        )
        controls = correspondence(
            case, b.read(root / "native.json")["data"]["trials"], rules
        )
        if len(controls) != 1:
            return dict(result, status="unmapped")
        dest = out / key
        status = b.launch(
            [
                cad,
                b.HERE / "inspect_cad.py",
                "semantic",
                pack,
                case["id"],
                model,
                controls[0],
                dest,
            ],
            out,
            out / (key + ".log"),
            600,
        )
        if status not in ("error", "ok") or not (dest / "semantic.json").exists():
            return dict(result, status="error")
        return collect(case, fmt, b.read(dest / "semantic.json"))

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, spec["cases"]))
    report(data, rows, out / "summary.json", rules is not None, rules_sha)


def collect(case, fmt, evidence):
    b.check(
        case["id"] == evidence["case"]
        and evidence["semantic"]["control"] == case["control"],
        "Wrong semantic evidence",
    )
    status = "pass" if evidence["passed"] else "fail"
    if len(evidence["trials"]) != 2:
        status = "error"
    ctrl = evidence["control"]
    kind = "affine" if ("," in ctrl or "@" in ctrl) else "single_control"
    return dict(
        case=case["id"] + "-" + fmt,
        expected=case["control"],
        control=ctrl,
        mapping_kind=kind,
        status=status,
        trials=[
            dict(
                target_mm=t["target_mm"],
                restored=t["restored"],
                volume_error=t["geometry"]["volume_error"],
                passed=t["geometry"]["pass"],
            )
            for t in evidence["trials"]
        ],
    )


def report(data, rows, dest, affine=False, rules_sha=None):
    totals = Counter(r["status"] for r in rows)
    by_kind = Counter(
        r.get("mapping_kind", "unmapped") for r in rows if r["status"] == "pass"
    )
    print(totals)
    payload = dict(
        tool=data["tool"],
        pack=data["settings"]["pack"],
        track="assisted-affine/1" if affine else "assisted-length-mapping/1",
        totals=totals,
        passed_by_mapping_kind=dict(by_kind),
        rows=rows,
    )
    if rules_sha:
        payload["mapping_rules_sha256"] = rules_sha
    b.write(dest, payload)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ["pack", "run", "out"]:
        p.add_argument(k, type=lambda s: Path(s).resolve())
    p.add_argument("--cad-python", type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--format", default="stl")
    p.add_argument("--affine", action="store_true")
    p.add_argument("--mapping-rules", type=lambda s: Path(s).resolve())
    a = p.parse_args()
    batch(
        a.pack,
        a.run,
        a.out,
        a.cad_python,
        a.jobs,
        a.format,
        a.affine,
        a.mapping_rules,
    )
