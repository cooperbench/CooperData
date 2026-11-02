"""Check A (container half): re-grade every feature exactly the way the CooperBench harness does.

For each feature i of each task, in the published task image (akhatua/cooperbench-<repo>:task<id>),
using the image's own baked /usr/local/bin/runner.sh:

  gold      runner.sh tests_i  filter(feature_i)   -> must PASS
  noop      runner.sh tests_i                      -> must FAIL
  combined  runner.sh tests_i  filter(combined)    -> must PASS   (feature i's tests survive the
                                                                   other features' code; this is
                                                                   the tree a successful coop pair
                                                                   approximates)
  gold_raw  runner.sh tests_i  feature_i           -> only when filter() changed feature_i

PASS == exit 0 and >0 tests parsed as passed (cooperbench.eval.sandbox semantics). Each failing gold or
combined run is retried once to separate flakiness from real defects.

Usage:
    python scripts/quality/check_gradeability_docker.py --dataset dataset --out <dir> [--workers 3] [--only repo_task ...]
Results are appended to <out>/runs.jsonl (resumable: finished (task, feature, mode) rows are skipped).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_gradeability_static import is_test_path  # noqa: E402

LOCK = threading.Lock()


def image_for(repo_dir: str, task: str) -> str:
    """Same resolution as cooperbench.utils.get_image_name (incl. its env overrides)."""
    overrides = os.environ.get("COOPERBENCH_IMAGE_OVERRIDES")
    if overrides:
        hit = json.loads(Path(overrides).read_text()).get(f"{repo_dir}/{task}")
        if hit:
            return hit
    registry = os.environ.get("COOPERBENCH_REGISTRY") or "akhatua"
    return f"{registry}/cooperbench-{repo_dir.removesuffix('_task').replace('_', '-')}:{task}"


def filter_test_files(patch: str) -> str:
    """cooperbench.eval.sandbox._filter_test_files"""
    out, skip = [], False
    for line in patch.split("\n"):
        if line.startswith("diff --git"):
            skip = any(is_test_path(p) for p in re.findall(r"[ab]/(\S+)", line))
        if not skip:
            out.append(line)
    r = "\n".join(out)
    return r + "\n" if r and not r.endswith("\n") else r


def parse_results(output: str) -> dict:
    """cooperbench.eval.sandbox._parse_results"""
    m = re.search(r"Tests:\s*(?:(\d+)\s*failed,\s*)?(\d+)\s*passed", output)
    if m:
        return {"passed": int(m.group(2)), "failed": int(m.group(1) or 0)}
    p, f, e = re.search(r"(\d+) passed", output), re.search(r"(\d+) failed", output), re.search(r"(\d+) error", output)
    passed = int(p.group(1)) if p else 0
    failed = (int(f.group(1)) if f else 0) + (int(e.group(1)) if e else 0)
    if passed or failed:
        return {"passed": passed, "failed": failed}
    gp, gf = len(re.findall(r"--- PASS:", output)), len(re.findall(r"--- FAIL:", output))
    if gp or gf:
        return {"passed": gp, "failed": gf}
    ok, bad = len(re.findall(r"^ok\s+\S+", output, re.M)), len(re.findall(r"^FAIL\s+\S+", output, re.M))
    if ok or bad:
        return {"passed": ok if bad == 0 else 0, "failed": bad}
    c = re.search(r"test result:.*?(\d+) passed.*?(\d+) failed", output)
    if c:
        return {"passed": int(c.group(1)), "failed": int(c.group(2))}
    return {"passed": 0, "failed": 0}


def sh(args, timeout=None, input=None):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=input)


def docker_exec(cid, cmd, timeout):
    try:
        r = sh(["docker", "exec", cid, "bash", "-c", cmd], timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, out + "\n[check_gradeability] TIMEOUT"


def write_patch(cid, name, content):
    b64 = base64.b64encode(content.encode()).decode()
    r = sh(["docker", "exec", "-i", cid, "bash", "-c", f"mkdir -p /patches && base64 -d > /patches/{name}"], input=b64, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr)


def record(out: Path, row: dict):
    with LOCK, open(out / "runs.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")


def run_mode(cid, tests, agent, timeout):
    write_patch(cid, "tests.patch", tests)
    if agent:
        write_patch(cid, "agent.patch", agent)
        cmd = "bash /usr/local/bin/runner.sh tests.patch agent.patch"
    else:
        cmd = "bash /usr/local/bin/runner.sh tests.patch"
    t0 = time.time()
    code, out = docker_exec(cid, cmd, timeout)
    pr = parse_results(out)
    return dict(exit_code=code, **pr, passed_grade=(code == 0 and pr["passed"] > 0),
                seconds=round(time.time() - t0, 1), tail=out[-3000:])


def process_task(tdir: Path, out: Path, done: set, timeout: int):
    repo, task = tdir.parent.name, tdir.name
    key = f"{repo}/{task}"
    fdirs = sorted((p for p in tdir.glob("feature*") if (p / "feature.patch").exists()), key=lambda p: int(p.name[7:]))
    combined = (tdir / "combined.patch").read_text(errors="replace") if (tdir / "combined.patch").exists() else None
    todo = []
    for fd in fdirs:
        fid = int(fd.name[7:])
        fp = fd.joinpath("feature.patch").read_text(errors="replace")
        tp = fd.joinpath("tests.patch").read_text(errors="replace")
        modes = [("gold", filter_test_files(fp)), ("noop", None)]
        if combined:
            modes.append(("combined", filter_test_files(combined)))
        if filter_test_files(fp) != fp:
            modes.append(("gold_raw", fp))
        todo += [(fid, m, tp, ag) for m, ag in modes if (key, fid, m) not in done]
    if not todo:
        return
    img = image_for(repo, task)
    have_local = sh(["docker", "image", "inspect", img], timeout=60).returncode == 0
    pull = None if have_local else sh(["docker", "pull", "--platform", "linux/amd64", "-q", img], timeout=3600)
    if pull is not None and pull.returncode:
        record(out, dict(task=key, feature=None, mode="pull", error=pull.stderr[-500:]))
        return
    r = sh(["docker", "run", "-d", "--platform", "linux/amd64", "--entrypoint", "", img, "sleep", "infinity"], timeout=300)
    if r.returncode:
        record(out, dict(task=key, feature=None, mode="start", error=r.stderr[-500:]))
        return
    cid = r.stdout.strip()
    try:
        _, baked = docker_exec(cid, "cat /usr/local/bin/runner.sh", 30)
        same = hashlib.md5(baked.encode()).hexdigest() == hashlib.md5((tdir / "runner.sh").read_text().encode()).hexdigest()
        if (key, None, "runner_match") not in done:
            record(out, dict(task=key, feature=None, mode="runner_match", same=same))
        for fid, mode, tp, agent in todo:
            res = run_mode(cid, tp, agent, timeout)
            if mode in ("gold", "combined") and not res["passed_grade"]:
                retry = run_mode(cid, tp, agent, timeout)
                res["retry_passed_grade"] = retry["passed_grade"]
            record(out, dict(task=key, feature=fid, mode=mode, image=img, **res))
            print(f"[{time.strftime('%H:%M:%S')}] {key} f{fid} {mode}: exit={res['exit_code']} "
                  f"p={res['passed']} f={res['failed']} grade={res['passed_grade']} ({res['seconds']}s)", flush=True)
    finally:
        sh(["docker", "rm", "-f", cid], timeout=120)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--rmi", action="store_true", help="delete task images after grading (saves disk, costs re-pulls)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    done = set()
    if (a.out / "runs.jsonl").exists():
        for line in (a.out / "runs.jsonl").read_text().splitlines():
            r = json.loads(line)
            if "error" not in r:
                done.add((r["task"], r["feature"], r["mode"]))
    by_repo = defaultdict(list)
    for tdir in sorted(a.dataset.glob("*_task/task*")):
        if a.only and tdir.parent.name not in a.only and f"{tdir.parent.name}/{tdir.name}" not in a.only:
            continue
        by_repo[tdir.parent.name].append(tdir)

    def do_repo(repo):
        for tdir in by_repo[repo]:
            try:
                process_task(tdir, a.out, done, a.timeout)
            except Exception as e:  # keep the sweep going
                record(a.out, dict(task=f"{repo}/{tdir.name}", feature=None, mode="exception", error=repr(e)[-500:]))
        if a.rmi:  # free disk: drop this repo's task images once all its tasks are graded
            for tdir in by_repo[repo]:
                sh(["docker", "rmi", image_for(repo, tdir.name)], timeout=300)

    # largest repos first so the long tail is short
    repos = sorted(by_repo, key=lambda r: -sum(len(list(t.glob("feature*"))) for t in by_repo[r]))
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(do_repo, repos))


if __name__ == "__main__":
    main()
