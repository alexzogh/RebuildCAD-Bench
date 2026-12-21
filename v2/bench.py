"""RebuildCAD Bench. Python 3.10+ orchestration with separate FreeCAD workers."""

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROTOCOL = "rebuildcad/2"
FILES = ("input.stl", "input.npy", "input.xyz", "reference.step")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf8",
    )
    temp.replace(path)


def read(path):
    return json.loads(path.read_bytes())


def check(test, msg):
    if not test:
        raise ValueError(msg)


def launch(cmd, folder, log, seconds):
    with log.open("wb") as stream:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=folder,
                stdout=stream,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=os.name != "nt",
            )
        except OSError as e:
            stream.write(str(e).encode())
            return "launch_error"
        try:
            return "ok" if proc.wait(timeout=seconds) == 0 else "error"
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=stream,
                    stderr=stream,
                    check=False,
                )
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            proc.kill()
            proc.wait()
            return "timeout"


def cad(python, mode, a, b, folder):
    result = folder / (mode + ".json")
    status = launch(
        [python, "-B", str(HERE / "cad_worker.py"), mode, str(a), str(b), str(result)],
        folder,
        folder / (mode + ".log"),
        600,
    )
    if status != "ok" or not result.is_file():
        raise ValueError(
            "cad_" + mode + "_" + (status if status != "ok" else "missing")
        )
    return read(result)


def build(args):
    root = args.pack
    root.mkdir(parents=True)
    result = cad(args.cad_python, "build", root, args.source or "", root)
    if args.scans:
        check(args.source, "Scans need matched STEP sources")
    files = FILES + (("scan.npy",) if args.scans else ())
    cases = []
    for i, name in enumerate(result["data"], 1):
        key = f"{i:03}"
        if args.scans:
            import numpy as np

            points = np.load(args.scans / (name + ".npy"), allow_pickle=False)
            check(
                points.ndim == 2
                and points.shape[1] == 3
                and len(points) > 0
                and np.isfinite(points).all(),
                "Expected finite N x 3 scan",
            )
            np.save(root / key / "scan.npy", points.astype("<f8"))
        cases.append(
            {"id": key, "name": name, "files": {f: sha(root / key / f) for f in files}}
        )
    write(
        root / "manifest.json",
        {
            "schema": PROTOCOL,
            "suite": "custom" if args.source else "mechanical-8",
            "generator": result["freecad"],
            "units": "mm",
            "cloud_points": 16384,
            "scans": bool(args.scans),
            "cases": cases,
        },
    )
    print("Pack", sha(root / "manifest.json"), len(cases), "designs")


def validate(root):
    pack = read(root / "manifest.json")
    check(
        pack["schema"] in ("rebuildcad/1", PROTOCOL)
        and pack["units"] == "mm"
        and pack["cases"],
        "Unsupported or empty pack",
    )
    files = FILES + (("scan.npy",) if pack.get("scans") else ())
    for i, row in enumerate(pack["cases"], 1):
        check(
            row["id"] == f"{i:03}" and set(row["files"]) == set(files), "Malformed case"
        )
        for name in files:
            check(
                sha(root / row["id"] / name) == row["files"][name],
                "Changed input or reference in " + row["id"],
            )
    return pack


def evaluate(args, case, kind):
    key = case["id"] + "-" + kind
    folder = args.out / key
    folder.mkdir()
    work = folder / "job"
    work.mkdir()
    reference = args.pack / case["id"] / "reference.step"
    source = "scan.npy" if kind == "scan" else "input." + kind
    item = args.pack / case["id"] / source
    row = {
        "case": key,
        "format": kind,
        "title": case["name"],
        "step": False,
        "native": False,
        "controls": 0,
        "edits": 0,
        "passed_edits": 0,
        "seconds": None,
        "artifacts": {},
    }
    if args.mode == "run":
        shutil.copyfile(item, work / source)
        cmd = [str(args.adapter), str(work / source), str(work)]
        if args.adapter.suffix.lower() == ".py":
            cmd.insert(0, sys.executable)
        start = time.monotonic()
        status = launch(cmd, work, folder / "adapter.log", args.timeout)
        row["seconds"] = round(time.monotonic() - start, 3)
        if status != "ok":
            return dict(row, status="adapter_" + status)
        if not (work / source).exists() or sha(work / source) != case["files"][source]:
            return dict(row, status="input_modified")
    else:
        for f in ("model.step", "model.FCStd"):
            src = args.outputs / key / f
            if src.is_file():
                shutil.copyfile(src, work / f)
    step = work / "model.step"
    doc = work / "model.FCStd"
    if not step.is_file():
        return dict(row, status="missing_step")
    row["artifacts"]["model.step"] = sha(step)
    try:
        result = cad(args.cad_python, "score", reference, step, folder)
        row.update(
            freecad=result["freecad"],
            geometry=result["data"],
            step=result["data"]["pass"],
        )
        if not row["step"]:
            return dict(row, status="geometry_failed")
        if not doc.is_file():
            return dict(row, status="step_only")
        row["artifacts"]["model.FCStd"] = sha(doc)
        if not args.native:
            return dict(row, status="native_disabled")
        result = cad(args.cad_python, "native", reference, doc, folder)["data"]
        trials = result["trials"]
        row.update(
            native=result["pass"],
            controls=len(trials) // 2,
            edits=len(trials),
            passed_edits=sum(t["pass"] for t in trials),
            fully_constrained=result["fully_constrained"],
            container_kinds=result.get(
                "container_kinds", sorted({t.get("container", "varset") for t in trials})
            ),
        )
        return dict(row, status="native_pass" if row["native"] else "native_failed")
    except ValueError as e:
        return dict(row, status=str(e))


def summary(rows):
    return {
        "inputs": len(rows),
        "step": sum(r["step"] for r in rows),
        "native": sum(r["native"] for r in rows),
        "edits": sum(r["edits"] for r in rows),
        "passed_edits": sum(r["passed_edits"] for r in rows),
        "controls": sum(r["controls"] for r in rows),
    }


def report(data, dest):
    text = """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>RebuildCAD Bench</title><style>
:root{color-scheme:dark;font:16px/1.5 system-ui;background:#101b24;color:#e3edf6}
body{max-width:1150px;margin:5vw auto;padding:0 4%}h1{font-size:clamp(2rem,5vw,4rem);margin:0;letter-spacing:-.045em}
header{display:flex;flex-wrap:wrap;gap:16px;margin:2em 0}section{flex:1;min-width:200px;background:#192e3b;border-radius:14px;padding:18px}
strong{display:block;font-size:1.5rem}b,strong{color:#79e5c7}p,small{color:#b4cad6;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:10px;text-align:left;border-bottom:1px solid #385165}
div{overflow:auto}input,select{padding:10px;font:inherit;margin:5px;border-radius:8px;border:1px solid #517188;background:#162732}
</style><body><b>REBUILDCAD BENCH &nbsp; / &nbsp; 01</b>"""
    text += (
        "<h1>"
        + escape(data["tool"])
        + "</h1><p>"
        + escape(data["settings"]["mode"])
        + " · "
        + escape(data["suite"])
        + " · "
        + escape(data["settings"]["protocol"])
        + "</p><header>"
    )
    for k, s in data["summary"].items():
        edits = (
            f"{s['passed_edits']} / {s['edits']} signed edits"
            if s["edits"]
            else "No edit trials"
        )
        native = (
            f"{s['native']} / {s['inputs']} native passes"
            if data["settings"]["native"]
            else "Native testing off"
        )
        text += f"<section><b>{escape(k.upper())}</b><strong>{s['step']} / {s['inputs']} STEP</strong>{native}<br>{edits}</section>"
    text += """</header><p>Every input counts, including errors and omissions. Native passes require qualified STEP geometry, constrained sketches and all exposed length trials. Edit totals cover completed trials only.</p>
<input type=search placeholder="Filter cases" aria-label="Filter cases"><select aria-label="Filter results"><option value="">All cases</option><option value="miss">STEP failed</option><option value="ok">STEP passed</option></select>
<div><table><thead><tr><th>Case</th><th>Design</th><th>Result</th><th>Worst mm</th><th>Controls</th><th>Edits</th><th>Seconds</th></tr></thead><tbody>"""
    for r in data["rows"]:
        g = r.get("geometry")
        dist = max(g[k]["max_mm"] for k in ("forward", "reverse")) if g else None
        cells = [
            r["case"],
            r["title"],
            r["status"],
            f"{dist:.4f}" if g else "—",
            r["controls"] or "—",
            f"{r['passed_edits']}/{r['edits']}" if r["edits"] else "—",
            r["seconds"],
        ]
        text += (
            "<tr data-outcome="
            + ("ok" if r["step"] else "miss")
            + ">"
            + "".join(
                "<td>" + escape(str(v if v is not None else "—")) + "</td>"
                for v in cells
            )
            + "</tr>"
        )
    text += (
        "</tbody></table></div><p>Dataset SHA-256 "
        + escape(data["settings"]["pack"])
        + "</p>"
    )
    text += """<script>const q=document.querySelector('input'),f=document.querySelector('select')
function apply(){for(const row of document.querySelectorAll('tbody tr'))row.hidden=!(row.textContent.toLowerCase().includes(q.value.toLowerCase())&&(!f.value||row.dataset.outcome===f.value))}
q.oninput=f.onchange=apply</script></body></html>"""
    dest.write_text(text, encoding="utf8")


def execute(args):
    pack = validate(args.pack)
    check(args.jobs in range(1, 33) and 0 < args.timeout <= 86400, "Invalid budget")
    check(args.cad_python.is_file(), "Missing FreeCAD Python")
    if args.mode == "run":
        check(args.adapter.is_file(), "Adapter missing")
    else:
        check(args.outputs.is_dir(), "No outputs directory")
    formats = sorted(set(args.formats))
    check(
        not {"xyz", "npy"}.issubset(formats),
        "Choose one representation of the same cloud",
    )
    check("scan" not in formats or pack.get("scans"), "No scans in this pack")
    settings = {
        "protocol": PROTOCOL,
        "pack": sha(args.pack / "manifest.json"),
        "mode": args.mode,
        "formats": formats,
        "designs": len(pack["cases"]),
        "timeout": args.timeout if args.mode == "run" else None,
        "jobs": args.jobs,
        "native": args.native,
        "worker": sha(HERE / "cad_worker.py"),
        "runner": sha(Path(__file__)),
    }
    args.out.mkdir(parents=True)
    settings["freecad"] = cad(args.cad_python, "probe", "", "", args.out)["freecad"]
    meta = {
        "tool": args.tool,
        "suite": pack["suite"],
        "settings": settings,
        "adapter": sha(args.adapter) if args.mode == "run" else None,
    }
    write(args.out / "order.json", meta)

    def trial(pair):
        case, kind = pair
        row = evaluate(args, case, kind)
        write(args.out / row["case"] / "result.json", row)
        print(row["case"], row["status"], flush=True)
        return row

    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(trial, [(c, k) for c in pack["cases"] for k in formats]))
    validate(args.pack)
    check(sha(args.pack / "manifest.json") == settings["pack"], "Pack changed")
    versions = {r["freecad"] for r in rows if "freecad" in r}
    check(versions.issubset({settings["freecad"]}), "Mixed runtimes")
    check(
        settings["worker"] == sha(HERE / "cad_worker.py")
        and settings["runner"] == sha(Path(__file__)),
        "Scorer changed during execution",
    )
    if args.mode == "run":
        check(meta["adapter"] == sha(args.adapter), "Adapter changed during execution")
    meta["rows"] = rows
    meta["summary"] = {
        k: summary([r for r in rows if r["format"] == k]) for k in formats
    }
    write(args.out / "results.json", meta)
    report(meta, args.out / "report.html")
    print(json.dumps(meta["summary"], indent=2))


def compare(files, fail_on_regression=False, fail_on_control_loss=False):
    regressions = []
    control_losses = []
    base = read(files[0])
    settings = base["settings"]
    check(
        settings["protocol"] in (PROTOCOL, "rebuildcad/2")
        and settings["designs"] > 0
        and settings["formats"],
        "Unknown or empty protocol",
    )
    expected = [
        (f"{i:03}-{kind}", kind)
        for i in range(1, settings["designs"] + 1)
        for kind in settings["formats"]
    ]
    for path in files:
        data = read(path)
        check(
            data["settings"] == base["settings"],
            "Incompatible packs, protocols, budgets or runtimes",
        )
        check(
            [(r["case"], r["format"]) for r in data["rows"]] == expected,
            "Case mismatch",
        )
        for fmt in base["settings"]["formats"]:
            group = [r for r in data["rows"] if r["format"] == fmt]
            check(summary(group) == data["summary"][fmt], "Inconsistent totals")
            print(data["tool"], fmt, json.dumps(summary(group)))
        for r in data["rows"]:
            check(
                0 <= r["passed_edits"] <= r["edits"] == 2 * r["controls"]
                and (
                    not r["native"]
                    or (
                        r["step"]
                        and r["passed_edits"] == r["edits"] > 0
                        and settings["native"]
                    )
                ),
                "Inconsistent edit evidence",
            )
        pairs = list(zip(base["rows"], data["rows"]))
        for metric in ("step", "native"):
            regressions.extend(
                a["case"] for a, b in pairs if a[metric] and not b[metric]
            )
            print(
                metric,
                "gains",
                [b["case"] for a, b in pairs if b[metric] and not a[metric]],
                "losses",
                [b["case"] for a, b in pairs if a[metric] and not b[metric]],
            )
        control_losses.extend(
            a["case"]
            for a, b in pairs
            if a["native"] and b["native"] and b["controls"] < a["controls"]
        )

    if regressions and fail_on_regression:
        raise SystemExit("Lost passes: " + ", ".join(sorted(set(regressions))))
    if control_losses and fail_on_control_loss:
        raise SystemExit(
            "Lost controls: " + ", ".join(sorted(set(control_losses)))
        )


def absolute(value):
    return Path(value).resolve()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="mode", required=True)
    for mode in ("build", "run", "score", "validate", "compare"):
        p = commands.add_parser(mode)
        if mode == "compare":
            p.add_argument("files", nargs="+", type=absolute)
            p.add_argument("--fail-on-regression", action="store_true")
            p.add_argument("--fail-on-control-loss", action="store_true")
            continue
        p.add_argument("pack", type=absolute)
        if mode == "validate":
            continue
        p.add_argument("--cad-python", type=absolute, default=Path(sys.executable))
        if mode == "build":
            p.add_argument("--source", type=absolute)
            p.add_argument("--scans", type=absolute)
            continue
        p.add_argument("out", type=absolute)
        p.add_argument(
            "--" + ("adapter" if mode == "run" else "outputs"),
            type=absolute,
            required=True,
        )
        p.add_argument("--tool", required=True)
        p.add_argument(
            "--formats",
            nargs="+",
            choices=["stl", "npy", "xyz", "scan"],
            default=["stl", "npy"],
        )
        p.add_argument(
            "--native",
            action="store_true",
            help="Open TRUSTED FreeCAD documents to exercise variables",
        )
        p.add_argument("--jobs", type=int, default=1)
        p.add_argument("--timeout", type=int, default=360)
    args = cli.parse_args()
    if args.mode == "build":
        build(args)
    elif args.mode == "validate":
        validate(args.pack)
        print("Verified", sha(args.pack / "manifest.json"))
    elif args.mode == "compare":
        compare(args.files, args.fail_on_regression, args.fail_on_control_loss)
    else:
        execute(args)


if __name__ == "__main__":
    main()
