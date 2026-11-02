"""Check F: is a feature's grade stable across repeats, a later clock and no network?

The reward is binary (CooperBench: exit 0 and >0 tests passed), so a feature whose gold flips between
pass and fail gives a noisy reward. For each feature, in its task image with the image's own runner.sh,
gold (test files filtered as CooperBench does) is graded:

  rep1..repN  plain, N times in one container          -> nondeterminism
  future      with libfaketime FAKETIME=+400d           -> tests that hard-code "today" (no effect on Go)
  nonet       in a second container with --network none -> tests or runners that need the network

Timezone is not varied: grading always runs in the same image with its UTC clock.

Usage:
    python scripts/quality/stability.py --dataset dataset --subset train_d \
        --faketime quality_reports/check_f/faketime --out quality_reports/check_f [--reps 3] [--workers 4]
--faketime is a directory holding an amd64 Ubuntu 22.04 libfaketime.so.1.
Resumable: (feature, variant) rows already in <out>/runs.jsonl are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_gradeability_docker import docker_exec, filter_test_files, image_for, parse_results, sh, write_patch  # noqa: E402

LOCK = threading.Lock()
ANSI = re.compile(r"\x1b\[[0-9;]*m")
FUTURE_ENV = "LD_PRELOAD=/ft/libfaketime.so.1 FAKETIME=+400d FAKETIME_DONT_FAKE_MONOTONIC=1"


def failed_tests(out: str) -> list[str]:
    out = ANSI.sub("", out)
    names = set(re.findall(r"^FAILED (\S+::\S+)", out, re.M))
    names |= set(re.findall(r"^ERROR (\S+::\S+)", out, re.M))
    names |= set(re.findall(r"--- FAIL: (\S+)", out))
    names |= set(re.findall(r"^test (\S+) \.\.\. FAILED", out, re.M))
    names |= {s.strip() for s in re.findall(r"^\s*(?:×|✗|FAIL)\s+.*? > (.+?)(?:\s+\d+ms)?$", out, re.M)}
    return sorted(names)


def grade(cid, tests, gold, timeout, env=""):
    write_patch(cid, "tests.patch", tests)
    write_patch(cid, "agent.patch", gold)
    t0 = time.time()
    code, out = docker_exec(cid, f"{env} bash /usr/local/bin/runner.sh tests.patch agent.patch", timeout)
    pr = parse_results(out)
    return dict(exit_code=code, **pr, passed_grade=(code == 0 and pr["passed"] > 0), failed_tests=failed_tests(out),
                seconds=round(time.time() - t0, 1), tail=out[-3000:])


def start(img, ft: Path, network: bool):
    args = ["docker", "run", "-d", "--platform", "linux/amd64", "--entrypoint", "", "-v", f"{ft.resolve()}:/ft:ro"]
    if not network:
        args += ["--network", "none"]
    r = sh(args + [img, "sleep", "infinity"], timeout=300)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])
    return r.stdout.strip()


def process_task(task_dir: Path, fids: list[int], a, done: set):
    key = f"{task_dir.parent.name}/{task_dir.name}"
    variants = [f"rep{i + 1}" for i in range(a.reps)] + ["future", "nonet"]
    todo = [(f, v) for f in fids for v in variants if (f"{key}/feature{f}", v) not in done]
    if not todo:
        return
    img = image_for(task_dir.parent.name, task_dir.name)
    cids = {}
    try:
        cids["net"] = start(img, a.faketime, True)
        cids["nonet"] = start(img, a.faketime, False)
        for fid, v in todo:
            fd = task_dir / f"feature{fid}"
            tests, gold = (fd / "tests.patch").read_text(errors="replace"), filter_test_files((fd / "feature.patch").read_text(errors="replace"))
            cid = cids["nonet" if v == "nonet" else "net"]
            res = grade(cid, tests, gold, a.timeout, FUTURE_ENV if v == "future" else "")
            row = dict(feature=f"{key}/feature{fid}", variant=v, **res)
            with LOCK, open(a.out / "runs.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{row['feature']} {v} {'PASS' if res['passed_grade'] else 'FAIL'} {res['seconds']}s", flush=True)
    except Exception as e:  # image or container failure: record it and move on to the next task
        with LOCK, open(a.out / "runs.jsonl", "a") as f:
            f.write(json.dumps(dict(feature=f"{key}/*", variant="error", error=str(e)[-500:])) + "\n")
    finally:
        for cid in cids.values():
            sh(["docker", "rm", "-f", cid], timeout=120)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--subset", default=None)
    ap.add_argument("--faketime", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", nargs="*", help="repo_task/taskN keys")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    by_task: dict[Path, set[int]] = defaultdict(set)
    if a.subset:
        sub = json.loads((a.dataset / "subsets" / f"{a.subset}.json").read_text())
        for t in sub["tasks"]:
            for p in t["pairs"]:
                by_task[a.dataset / t["repo"] / f"task{t['task_id']}"].update(p)
    else:
        for fd in a.dataset.glob("*_task/task*/feature*"):
            by_task[fd.parent].add(int(fd.name[7:]))
    if a.only:
        by_task = {k: v for k, v in by_task.items() if f"{k.parent.name}/{k.name}" in a.only}

    runs = a.out / "runs.jsonl"
    done = {(r["feature"], r["variant"]) for r in map(json.loads, runs.read_text().splitlines())} if runs.exists() else set()
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda kv: process_task(kv[0], sorted(kv[1]), a, done), sorted(by_task.items(), key=lambda kv: -len(kv[1]))))


if __name__ == "__main__":
    os.environ.setdefault("COOPERBENCH_IMAGE_OVERRIDES", "/Users/wenyl/CooperData/quality_reports/check_a/image_fixes/image_overrides.json")
    os.environ.setdefault("DOCKER_HOST", f"unix://{os.environ['HOME']}/.docker/run/docker.sock")
    main()
