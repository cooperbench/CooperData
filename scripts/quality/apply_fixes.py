"""Apply reviewed check-B repairs (fix_feature.py output) to dataset/.

Applied per feature, by the action fix_feature.py returned:
  fixed / no_change   copy feature.md and tests.patch; when tests changed, update expected_tests in
                      verification.json (test names added / removed by the new tests.patch)
  exclude_pairs       as above, plus record the unsatisfiable pairs in dataset/pair_exclusions.json and
                      verification.json["excluded_pairs"]
  drop                delete the feature directory and its records in verification.json

Only features whose recomputed status is `accepted` are applied, plus any listed with --approve (for
`needs_review` items a human signed off on). Dry run unless --write.

Usage:
    python scripts/quality/apply_fixes.py --fixes quality_reports/check_b/fix_full [--approve label ...] [--write]
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fix_feature import status_of  # noqa: E402

TODAY = datetime.date.today().isoformat()


def test_names(patch: str) -> set[str]:
    """Names of tests defined on added lines, in the format verification.json uses."""
    names, after_test_attr = set(), False
    for line in patch.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        body = line[1:]
        if m := re.match(r"\s*(?:async\s+)?def\s+(test\w*)\s*\(", body):
            names.add(m.group(1))
        elif m := re.match(r"func\s+(Test\w+)\s*\(", body):
            names.add(m.group(1))
        elif m := re.match(r"\s*(?:it|test)(?:\.\w+)?\(\s*(['\"`])(.+?)\1", body):
            names.add(m.group(2))
        if re.match(r"\s*#\[(?:\w+::)?test\]", body):
            after_test_attr = True
            continue
        if after_test_attr and (m := re.match(r"\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)", body)):
            names.add(m.group(1))
            after_test_attr = False
    return names


def recompute_summary(v: dict):
    s = v.setdefault("summary", {})
    feats, pairs = v["features"], v.get("pairs", [])
    s["features_total"] = len(feats)
    s["features_valid"] = sum(bool(f.get("verdict")) for f in feats)
    s["pairs_total"] = len(pairs)
    s["pairs_with_conflict"] = sum(bool(p.get("has_conflict")) for p in pairs)
    s["all_features_valid"] = s["features_valid"] == s["features_total"]
    s["all_pairs_conflict"] = bool(pairs) and s["pairs_with_conflict"] == s["pairs_total"]
    s["any_pair_conflict"] = s["pairs_with_conflict"] > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixes", type=Path, required=True)
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--approve", nargs="*", default=[], help="needs_review labels a human approved")
    ap.add_argument("--drop", nargs="*", default=[], help="labels a reviewer decided to delete (overrides the fix)")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    excl_file = a.dataset / "pair_exclusions.json"
    exclusions = json.loads(excl_file.read_text()) if excl_file.exists() else {}
    log, skipped = [], []
    removed_tasks = []
    for label in a.drop:
        repo_task, task, feat = label.split("/")
        fid, tdir = int(feat[7:]), a.dataset / repo_task / task
        if not (tdir / feat).exists():
            skipped.append((label, "missing", ["feature dir no longer in dataset"]))
            continue
        v = json.loads((tdir / "verification.json").read_text())
        v["features"] = [f for f in v["features"] if f["feature_id"] != fid]
        v["pairs"] = [p for p in v.get("pairs", []) if fid not in p.get("pair", [])]
        v["excluded_pairs"] = [e for e in v.get("excluded_pairs", []) if fid not in e["pair"]]
        recompute_summary(v)
        v["quality_note"] = (v.get("quality_note", "") + f" {feat} removed {TODAY}: check B reviewer decision.").strip()
        left = [p for p in tdir.glob("feature*") if p.is_dir() and p.name != feat]
        what = [f"DROP (reviewer); {len(left)} features left"]
        if a.write:
            shutil.rmtree(tdir / feat)
            (tdir / "verification.json").write_text(json.dumps(v, indent=2) + "\n")
        if len(left) < 2 or not v["summary"]["any_pair_conflict"]:
            if tdir not in removed_tasks:
                removed_tasks.append(tdir)
            what.append("task can no longer form a conflicting pair -> REMOVE TASK")
        exclusions.pop(f"{repo_task}/{task}", None) if len(left) < 2 else None
        if f"{repo_task}/{task}" in exclusions:
            exclusions[f"{repo_task}/{task}"] = [p for p in exclusions[f"{repo_task}/{task}"] if fid not in p]
        log.append((label, "dropped", what))
    dropped = set(a.drop)
    for vf in sorted(a.fixes.glob("*_task/task*/feature*/validation.json")):
        d = vf.parent
        label = str(d.relative_to(a.fixes))
        if label in dropped:
            continue
        repo_task, task, feat = label.split("/")
        fid = int(feat[7:])
        fx, val = json.loads((d / "fix.json").read_text()), json.loads(vf.read_text())
        status, reasons = status_of(fx, val)
        if not (status == "accepted" or label in a.approve):
            skipped.append((label, status, reasons))
            continue
        tdir = a.dataset / repo_task / task
        fdir = tdir / feat
        if not fdir.exists():
            skipped.append((label, "missing", ["feature dir no longer in dataset"]))
            continue
        vpath = tdir / "verification.json"
        v = json.loads(vpath.read_text())
        rec = next((f for f in v["features"] if f["feature_id"] == fid), None)
        note = {"date": TODAY, "status": status, "action": fx["action"], "approved_by_reviewer": label in a.approve}
        what = []

        if fx["action"] == "drop":
            what.append("DROP feature")
            v["features"] = [f for f in v["features"] if f["feature_id"] != fid]
            v["pairs"] = [p for p in v.get("pairs", []) if fid not in p.get("pair", [])]
            recompute_summary(v)
            v["quality_note"] = (v.get("quality_note", "") + f" {feat} removed {TODAY}: check B, no testable behaviour.").strip()
            left = v["summary"]
            if left["features_total"] < 2 or not left["any_pair_conflict"]:
                what.append(f"WARNING: task left with {left['features_total']} features / {left['pairs_with_conflict']} conflicting pairs")
            if a.write:
                shutil.rmtree(fdir)
        else:
            new_md, new_tests = (d / "feature.md").read_text(), (d / "tests.patch").read_text()
            old_tests = (fdir / "tests.patch").read_text()
            if new_md != (fdir / "feature.md").read_text():
                what.append("feature.md")
                if a.write:
                    (fdir / "feature.md").write_text(new_md)
            if new_tests != old_tests:
                added, removed = test_names(new_tests) - test_names(old_tests), test_names(old_tests) - test_names(new_tests)
                what.append(f"tests.patch (+{sorted(added)} -{sorted(removed)})")
                if rec is not None:
                    rec["expected_tests"] = sorted((set(rec.get("expected_tests", [])) - removed) | added)
                if a.write:
                    (fdir / "tests.patch").write_text(new_tests)
            if rec is not None:
                rec["quality_b"] = note | {"spec_changed": val.get("spec_changed"), "tests_changed": val.get("tests_changed")}
            for sib in fx.get("exclude_pairs", []):
                if f"{repo_task}/{task}/feature{sib}" in dropped or not (tdir / f"feature{sib}").exists():
                    continue
                pair = sorted([fid, sib])
                ex = v.setdefault("excluded_pairs", [])
                if pair not in [e["pair"] for e in ex]:
                    ex.append({"pair": pair, "reason": f"check B: no merged tree can satisfy both test suites ({TODAY})"})
                tl = exclusions.setdefault(f"{repo_task}/{task}", [])
                if pair not in tl:
                    tl.append(pair)
                what.append(f"exclude pair {pair}")
        if a.write:
            vpath.write_text(json.dumps(v, indent=2) + "\n")
        log.append((label, status, what))

    for tdir in removed_tasks:
        if a.write and tdir.exists():
            shutil.rmtree(tdir)
        log.append((str(tdir.relative_to(a.dataset)), "removed", ["whole task deleted"]))
    if a.write:
        excl_file.write_text(json.dumps({k: sorted(v) for k, v in sorted(exclusions.items())}, indent=1) + "\n")
    print(f"{'APPLIED' if a.write else 'DRY RUN'}: {len(log)} features, skipped {len(skipped)}")
    for label, status, what in log:
        print(f"  {status:12} {label}: {'; '.join(what) or 'no file changes'}")
    for label, status, reasons in skipped:
        print(f"  skip {status:12} {label}: {'; '.join(reasons)[:200]}")


if __name__ == "__main__":
    main()
