"""Check A, native: grade every feature with CooperBench's own `run_patch_test`.

Same three runs as check_gradeability_docker.py, but through the cooperbench package instead of a
replica of its grading code:

  gold      run_patch_test(..., agent_patch=None)           -> uses feature.patch, must pass
  noop      run_patch_test(..., agent_patch=<no-op patch>)  -> must fail
  combined  run_patch_test(..., agent_patch=combined.patch) -> must pass

The no-op patch only adds an untracked file at the repo root (the harness rejects an empty agent patch).

Run with the CooperBench checkout's environment, e.g.:
    cd ~/CooperBench && COOPERBENCH_IMAGE_OVERRIDES=... uv run python \
        ~/CooperData/scripts/quality/check_gradeability_native.py --dataset ~/CooperData/dataset --out <dir>
Results are appended to <out>/native_runs.jsonl (resumable).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cooperbench.eval.sandbox import run_patch_test
from cooperbench.utils import get_image_name

NOOP_PATCH = """diff --git a/COOPERBENCH_NOOP b/COOPERBENCH_NOOP
new file mode 100644
index 0000000..e69de29
"""

LOCK = threading.Lock()


def record(out: Path, row: dict) -> None:
    with LOCK, open(out / "native_runs.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")


def ensure_image(image: str) -> None:
    # The docker SDK pulls the host platform; these images are amd64-only.
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode != 0:
        subprocess.run(["docker", "pull", "-q", "--platform", "linux/amd64", image], capture_output=True, check=True)


def grade_task(tdir: Path, dataset: Path, out: Path, done: set, timeout: int) -> None:
    repo, task_id = tdir.parent.name, int(tdir.name.removeprefix("task"))
    key = f"{repo}/{tdir.name}"
    image = get_image_name(repo, task_id)
    ensure_image(image)
    combined = tdir / "combined.patch"
    for fdir in sorted(tdir.glob("feature*"), key=lambda p: int(p.name[7:])):
        fid = int(fdir.name[7:])
        modes = {"gold": None, "noop": NOOP_PATCH}
        if combined.exists():
            modes["combined"] = combined
        for mode, patch in modes.items():
            if (key, fid, mode) in done:
                continue
            t0 = time.time()
            r = run_patch_test(repo, task_id, fid, agent_patch=patch, timeout=timeout, backend="docker", dataset_dir=dataset)
            row = dict(task=key, feature=fid, mode=mode, image=image, passed=r.get("passed"),
                       tests_passed=r.get("tests_passed"), tests_failed=r.get("tests_failed"),
                       error=r.get("error"), seconds=round(time.time() - t0, 1),
                       tail=(r.get("output") or "")[-3000:])
            record(out, row)
            print(f"[{time.strftime('%H:%M:%S')}] {key} f{fid} {mode}: passed={row['passed']} "
                  f"({row['tests_passed']}/{row['tests_failed']}) err={row['error']}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    done = set()
    if (a.out / "native_runs.jsonl").exists():
        for line in (a.out / "native_runs.jsonl").read_text().splitlines():
            r = json.loads(line)
            if not r.get("error"):
                done.add((r["task"], r["feature"], r["mode"]))
    tasks = [t for t in sorted(a.dataset.resolve().glob("*_task/task*"))
             if not a.only or t.parent.name in a.only or f"{t.parent.name}/{t.name}" in a.only]

    def run(t: Path) -> None:
        try:
            grade_task(t, a.dataset.resolve(), a.out, done, a.timeout)
        except Exception as e:  # keep the sweep going
            record(a.out, dict(task=f"{t.parent.name}/{t.name}", feature=None, mode="exception", error=repr(e)[-500:]))

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(run, tasks))


if __name__ == "__main__":
    main()
