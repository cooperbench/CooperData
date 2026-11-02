"""Run judge_spec.py over a sample of features in parallel, then write a summary.

Sampling: shuffle features with a fixed seed, then take them round-robin across repos so a small sample
covers as many repos as possible.

Usage:
    python scripts/quality/judge_batch.py --dataset dataset --n 30 --out quality_reports/check_b/sample30 [--workers 6]
    python scripts/quality/judge_batch.py --dataset dataset --all --out quality_reports/check_b/full --max-util 0.9
Re-running skips features that already have a report.md.

Usage guard: every claude call reports the subscription's rolling-window utilization. Once the latest reading
is >= --max-util, no new feature is started (features already running finish). A cheap haiku probe reads the
level before the first feature. Re-run the same command after the window resets to continue. Writes <out>/sample.json, <out>/summary.csv,
<out>/SUMMARY.md and one directory per feature (see judge_spec.py).
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from judge_spec import checkout, resolve_base  # noqa: E402

JUDGE = Path(__file__).parent / "judge_spec.py"


def all_features(dataset: Path) -> list[tuple[Path, int]]:
    out = []
    for fdir in sorted(dataset.glob("*_task/task*/feature*")):
        if (fdir / "feature.md").exists() and fdir.name[7:].isdigit():
            out.append((fdir.parent, int(fdir.name[7:])))
    return out


def sample(feats, n, seed):
    rng = random.Random(seed)
    by_repo = collections.defaultdict(list)
    for t, f in feats:
        by_repo[t.parent.name].append((t, f))
    for v in by_repo.values():
        rng.shuffle(v)
    repos = sorted(by_repo)
    rng.shuffle(repos)
    picked = []
    while len(picked) < n and any(by_repo.values()):
        for r in repos:
            if by_repo[r] and len(picked) < n:
                picked.append(by_repo[r].pop())
    return picked


def probe_usage() -> dict | None:
    """One tiny haiku call, only to read the current rate_limit_event."""
    p = subprocess.run(["claude", "-p", "Reply with OK.", "--model", "haiku", "--restricted", "--tools", "",
                        "--strict-mcp-config", "--no-session-persistence", "--output-format", "stream-json", "--verbose"],
                       capture_output=True, text=True, cwd=Path.home())
    for line in reversed(p.stdout.splitlines()):
        if '"rate_limit_event"' in line:
            info = json.loads(line)["rate_limit_info"]
            w = info.get("unifiedWindows") or {}
            return {"utilization": max((v.get("utilization") or 0) for v in w.values()) if w else None,
                    "resets_at": info.get("resetsAt")}
    return None


def fmt_reset(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--all", action="store_true", help="every feature in the dataset (ignores --n)")
    ap.add_argument("--max-util", type=float, default=0.9, help="stop starting features at this usage (0-1)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--model", default="opus")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    feats = all_features(a.dataset.resolve())
    picked = feats if a.all else sample(feats, a.n, a.seed)
    (a.out / "sample.json").write_text(json.dumps([f"{t.parent.name}/{t.name}/feature{f}" for t, f in picked], indent=1))

    # checkouts are created serially: two workers on the same repo would race on `git worktree add`
    repos = {}
    for t, _ in picked:
        if t not in repos:
            repos[t] = checkout(*resolve_base(t))
            print(f"[checkout] {t.parent.name}/{t.name} -> {repos[t]}", file=sys.stderr)

    usage = {"utilization": None, "resets_at": None}
    lock = threading.Lock()
    pu = probe_usage()
    if pu:
        usage.update(pu)
    print(f"[usage] start {usage['utilization']} (resets {fmt_reset(usage['resets_at'])}), limit {a.max_util}",
          file=sys.stderr, flush=True)

    def run(t, f):
        label = f"{t.parent.name}/{t.name}/feature{f}"
        if (a.out / label / "report.md").exists():
            return label, "cached", None
        with lock:
            u = usage["utilization"]
        if u is not None and u >= a.max_util:
            return label, "usage", f"skipped: usage {u:.2f} >= {a.max_util}"
        p = subprocess.run([sys.executable, str(JUDGE), "--task-dir", str(t), "--feature", str(f), "--out", str(a.out),
                            "--repo-dir", str(repos[t]), "--model", a.model], capture_output=True, text=True)
        if p.returncode != 0:
            (a.out / label).mkdir(parents=True, exist_ok=True)
            (a.out / label / "error.txt").write_text(p.stderr[-5000:] + "\n" + p.stdout[-5000:])
            return label, "error", p.stderr[-300:]
        line = p.stdout.strip().splitlines()[-1]
        try:
            r = json.loads(line)
            if r.get("usage") is not None:
                with lock:
                    usage["utilization"], usage["resets_at"] = r["usage"], r.get("resets_at")
        except json.JSONDecodeError:
            pass
        return label, "ok", line

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(run, t, f) for t, f in picked]
        n_usage = 0
        for i, fu in enumerate(as_completed(futs), 1):
            label, status, msg = fu.result()
            if status == "usage":
                n_usage += 1
                continue
            print(f"[{i}/{len(picked)}] {status:6} {label} {msg or ''}", file=sys.stderr, flush=True)
    if n_usage:
        print(f"[usage] STOPPED at {usage['utilization']}: {n_usage} features not started. Window resets "
              f"{fmt_reset(usage['resets_at'])}; re-run the same command after that to continue.", file=sys.stderr)

    rows = []
    for t, f in picked:
        label = f"{t.parent.name}/{t.name}/feature{f}"
        d = a.out / label
        if not (d / "judge.json").exists():
            rows.append(dict(feature=label, verdict="ERROR" if (d / "error.txt").exists() else "PENDING"))
            continue
        j, m = json.loads((d / "judge.json").read_text()), json.loads((d / "meta.json").read_text())
        leak = json.loads((d / "leak.json").read_text()) if (d / "leak.json").exists() else {"amendments": []}
        sev = collections.Counter(x["severity"] for x in j["issues"])
        cls = collections.Counter(x["class"] for x in j["assertions"])
        rows.append(dict(
            feature=label, verdict=j["verdict"], blocker=sev["blocker"], major=sev["major"], minor=sev["minor"],
            issue_types=";".join(f"{x['severity'][0].upper()}:{x['type']}" for x in j["issues"]
                                 if x["severity"] != "minor"),
            n_req=len(j["requirements"]), n_beh=len(j["behaviours"]), n_assert=len(j["assertions"]),
            **{f"a_{c}": cls[c] for c in ("derivable", "stated", "arbitrary_unstated", "over_tight", "wrong", "vacuous")},
            amendments=len(leak["amendments"]), amendments_leaking=sum(x["leaks"] for x in leak["amendments"]),
            cost_usd=m["cost_usd"], judge_wall_s=m["judge"]["wall_s"], judge_rounds=m["judge"]["api_rounds"],
            judge_tool_calls=m["judge"]["tool_calls"], judge_out_tokens=m["judge"]["output_tokens"],
            summary=j["summary"]))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(a.out / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)

    ok = [r for r in rows if r["verdict"] not in ("ERROR", "PENDING")]
    vc = collections.Counter(r["verdict"] for r in rows)
    it = collections.Counter(t for r in ok for t in r["issue_types"].split(";") if t)
    L = [f"# Check B judge — {len(rows)} sampled features", "",
         f"Verdicts: " + ", ".join(f"{k} {v}" for k, v in vc.most_common()), "",
         f"Cost ${sum(r['cost_usd'] for r in ok):.2f} total, ${sum(r['cost_usd'] for r in ok) / max(len(ok), 1):.2f} / feature; "
         f"judge wall {sum(r['judge_wall_s'] for r in ok) / max(len(ok), 1):.0f} s / feature", "",
         "## Blocker / major issue types", "", "| type | count |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in it.most_common()]
    L += ["", "## Per feature", "", "| feature | verdict | B/M/m | blocker+major issues | leaking amendments | cost |",
          "|---|---|---|---|---|---|"]
    for r in rows:
        if r["verdict"] in ("ERROR", "PENDING"):
            L.append(f"| {r['feature']} | {r['verdict']} | | | | |")
            continue
        L.append(f"| [{r['feature']}]({r['feature']}/report.md) | {r['verdict']} | {r['blocker']}/{r['major']}/{r['minor']} | "
                 f"{r['issue_types'].replace(';', '<br>') or '—'} | {r['amendments_leaking']}/{r['amendments']} | ${r['cost_usd']:.2f} |")
    (a.out / "SUMMARY.md").write_text("\n".join(L) + "\n")
    print(f"wrote {a.out / 'SUMMARY.md'}", file=sys.stderr)


if __name__ == "__main__":
    main()
