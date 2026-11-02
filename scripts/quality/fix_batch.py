"""Run fix_feature.py over a list of features in parallel, with the same usage guard as judge_batch.py.

Usage:
    python scripts/quality/fix_batch.py --features arrow_task/task1107/feature4 cobra_task/task2231/feature2 ... \
        --judge-root quality_reports/check_b/full --out quality_reports/check_b/fix_pilot [--workers 3] [--max-util 0.75]
Re-running skips features that already have a report.md. Writes <out>/REVIEW.md (every diff + validation in one
file) and <out>/summary.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from judge_batch import fmt_reset, probe_usage  # noqa: E402
from fix_feature import render, status_of  # noqa: E402

FIX = Path(__file__).parent / "fix_feature.py"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", nargs="+", required=True, help="repo_task/taskN/featureM")
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--judge-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--max-util", type=float, default=0.75)
    ap.add_argument("--per-feature", type=float, default=0.03, help="expected usage per feature (0-1)")
    ap.add_argument("--wait-reset", action="store_true", help="when the limit is reached, wait for the window reset")
    ap.add_argument("--notes-dir", type=Path, help="<dir>/<label>/REVIEW_NOTES.md (+ fix.json) re-fixes with reviewer feedback")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    usage = dict(probe_usage() or {"utilization": None, "resets_at": None})
    usage["in_flight"] = 0
    lock = threading.Lock()
    print(f"[usage] start {usage['utilization']} (resets {fmt_reset(usage['resets_at'])}), limit {a.max_util}, "
          f"~{a.per_feature} per feature, wait_reset={a.wait_reset}", file=sys.stderr, flush=True)

    def admit() -> bool:
        """Start a feature only if current usage + every running feature's expected cost stays under the limit.
        With --wait-reset, block until the window resets instead of giving up."""
        while True:
            with lock:
                u = usage["utilization"]
                if u is None or u + (usage["in_flight"] + 1) * a.per_feature < a.max_util:
                    usage["in_flight"] += 1
                    return True
                if not a.wait_reset:
                    return False
                reset_due = usage["resets_at"] and time.time() > usage["resets_at"] + 60 and usage["in_flight"] == 0
                if reset_due:
                    pu = probe_usage()
                    if pu:
                        usage.update(pu)
                        print(f"[usage] window reset: now {pu['utilization']} (next reset {fmt_reset(pu['resets_at'])})",
                              file=sys.stderr, flush=True)
                        continue
            time.sleep(60)

    def run(label):
        if (a.out / label / "report.md").exists():
            return label, "cached", None
        if not admit():
            return label, "usage", None
        try:
            repo, task, feat = label.split("/")
            cmd = [sys.executable, str(FIX), "--task-dir", str(a.dataset / repo / task), "--feature", feat[7:],
                   "--judge", str(a.judge_root / label / "judge.json"), "--out", str(a.out)]
            notes = a.notes_dir / label / "REVIEW_NOTES.md" if a.notes_dir else None
            if notes and notes.exists():
                cmd += ["--notes", str(notes)]
            p = subprocess.run(cmd, capture_output=True, text=True)
            (a.out / label).mkdir(parents=True, exist_ok=True)
            (a.out / label / "run.log").write_text(p.stderr[-20000:])
            if p.returncode:
                return label, "error", p.stderr[-400:]
            line = p.stdout.strip().splitlines()[-1]
            r = json.loads(line)
            rl = {}
            if (a.out / label / "meta.json").exists():
                rl = json.loads((a.out / label / "meta.json").read_text()).get("fixer", {}).get("rate_limit") or {}
            with lock:
                if r.get("usage") is not None:
                    usage["utilization"] = r["usage"]
                if rl.get("resets_at"):
                    usage["resets_at"] = rl["resets_at"]
            return label, "ok", line
        finally:
            with lock:
                usage["in_flight"] -= 1

    skipped = 0
    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(run, f) for f in a.features]
        for i, fu in enumerate(as_completed(futs), 1):
            label, status, msg = fu.result()
            if status == "usage":
                skipped += 1
                continue
            print(f"[{i}/{len(a.features)}] {status:6} {label} {msg or ''} [usage {usage['utilization']}]", file=sys.stderr, flush=True)
    if skipped:
        print(f"[usage] STOPPED at {usage['utilization']}: {skipped} not started; resets {fmt_reset(usage['resets_at'])}", file=sys.stderr)

    rows, parts = [], ["# Fix review", ""]
    for label in a.features:
        d = a.out / label
        if not (d / "validation.json").exists():
            rows.append({"feature": label, "action": "PENDING" if not (d / "run.log").exists() else "ERROR"})
            continue
        fx, val, meta = (json.loads((d / n).read_text()) for n in ("fix.json", "validation.json", "meta.json"))
        val["status"], val["status_reasons"] = status_of(fx, val)  # re-apply the current rule
        val["accepted"] = val["status"] == "accepted"
        (d / "validation.json").write_text(json.dumps(val, indent=1))
        diff = (d / "changes.diff").read_text() if (d / "changes.diff").exists() else ""
        md_d, _, t_d = diff.partition("--- a/tests.patch")
        (d / "report.md").write_text(render(label, fx, val, md_d, ("--- a/tests.patch" + t_d) if t_d else "", meta))
        ces = val.get("counterexamples", [])
        rows.append({"feature": label, "action": fx["action"], "status": val["status"], "attempt": meta.get("attempt", 1),
                     "spec_changed": val.get("spec_changed"), "tests_changed": val.get("tests_changed"),
                     "gold_intact": val.get("gold_intact"), "grading_ok": val.get("grading_ok"),
                     "counterexamples": f"{sum(bool(r.get('as_expected')) for r in ces)}/{len(ces)}",
                     "leak": any(x["leaks"] for x in val.get("leak", [])),
                     "rejudge": val.get("rejudge", {}).get("verdict"), "remaining": len(val.get("rejudge", {}).get("remaining", [])),
                     "exclude_pairs": ";".join(map(str, fx["exclude_pairs"])), "cost_usd": meta.get("cost_usd")})
        parts += [(d / "report.md").read_text().replace("# Fix:", "## Fix:", 1), "---", ""]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(a.out / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)
    head = ["| feature | action | status | grading | counterex. | leak | re-judge | cost |", "|---|---|---|---|---|---|---|---|"]
    head += [f"| {r['feature']} | {r['action']} | {r.get('status', '')} | {r.get('grading_ok', '')} | {r.get('counterexamples', '')} | "
             f"{r.get('leak', '')} | {r.get('rejudge', '')} ({r.get('remaining', '')} left) | ${r.get('cost_usd') or 0:.2f} |" for r in rows]
    (a.out / "REVIEW.md").write_text("\n".join(parts[:2] + head + ["", "---", ""] + parts[2:]) + "\n")
    print(f"wrote {a.out / 'REVIEW.md'}", file=sys.stderr)


if __name__ == "__main__":
    main()
