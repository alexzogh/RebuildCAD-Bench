"""Run an adapter on all T-LESS inputs. Keep failures in the denominator."""

import argparse
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench as b


def run(inputs, out, adapter, jobs, timeout):
    cases = b.read(inputs / "pairs.json")["cases"]
    b.check(
        [x["case"] for x in cases] == [f"{i:03}-scan" for i in range(1, 31)],
        "Bad pair list",
    )
    out.mkdir(parents=True)

    def one(c):
        key = c["case"]
        job = out / key
        job.mkdir()
        source = job / "scan.npy"
        shutil.copyfile(inputs / key / "scan.npy", source)
        b.check(c["input"] == b.sha(source), "Changed cloud")
        cmd = [adapter, source, job]
        if adapter.suffix == ".py":
            cmd.insert(0, sys.executable)
        status = b.launch(cmd, job, job / "adapter.log", timeout)
        if not source.exists() or b.sha(source) != c["input"]:
            status = "input_changed"
        step = job / "model.step"
        if status != "ok" and step.exists():
            step.rename(job / "discard.step")
        if status == "ok" and not step.is_file():
            status = "missing_step"
        print(key, status, flush=True)
        return dict(case=key, status=status)

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, cases))
    b.write(
        out / "run.json",
        dict(
            adapter=b.sha(adapter),
            pairs=b.sha(inputs / "pairs.json"),
            timeout=timeout,
            jobs=jobs,
            rows=rows,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("inputs", "out", "adapter"):
        p.add_argument(k, type=lambda x: Path(x).resolve())
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--timeout", type=int, default=360)
    run(**vars(p.parse_args()))
