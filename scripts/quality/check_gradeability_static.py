"""Check A (static half): gradeability problems detectable without running containers.

Mirrors how the CooperBench harness grades (cooperbench/eval/sandbox.py):
agent patches are stripped of test-path files, then `runner.sh tests.patch agent.patch`
runs in the task image, and a feature passes iff exit==0 and >0 tests were parsed as passed.

Usage:
    python scripts/quality/check_gradeability_static.py --dataset dataset --out <dir>
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

# Same regexes as cooperbench.eval.sandbox._is_test_path
_TEST_DIR_RE = re.compile(r"/(tests?|__tests__|spec|testdata)/")
_TEST_FILE_RE = re.compile(
    r"(^|/)(test_[^/]+|[^/]+_test\.[A-Za-z0-9]+|[^/]+\.(test|spec)\.[A-Za-z0-9]+|[^/]*Test[s]?\.(java|kt|cs|scala)|tests?\.py)$"
)


def is_test_path(p: str) -> bool:
    return bool(_TEST_DIR_RE.search("/" + p) or _TEST_FILE_RE.search(p))


def patch_files(text: str) -> list[str]:
    return re.findall(r"^diff --git a/\S+ b/(\S+)", text, re.M)


TEST_DEF = re.compile(r"^([+-])\s*(?:async\s+)?(?:def\s+(test\w*)|func\s+(Test\w*)|fn\s+(\w+)\s*\()", re.M)
RUST_TEST_ATTR = re.compile(r"^\+\s*#\[(?:tokio::)?test\]\s*\n(?:\+\s*#\[.*\]\s*\n)*\+\s*(?:async\s+)?fn\s+(\w+)", re.M)
JS_TEST = re.compile(r"^([+-])\s*(?:it|test)\s*\(\s*(['\"`])(.+?)\2", re.M)
ASSERT = re.compile(r"\b(assert\w*|expect\(|pytest\.raises|assert_eq!|assert!|t\.(?:Error|Fatal)\w*|require\.\w+)")
SKIP = re.compile(r"^\+.*(@pytest\.mark\.(skip|xfail)|pytest\.skip\(|t\.Skip\(|#\[ignore\]|\b(it|test|describe)\.skip\(|\.only\()", re.M)


def test_defs(tp: str, sign: str) -> set[str]:
    out = set()
    for m in TEST_DEF.finditer(tp):
        if m.group(1) == sign:
            name = m.group(2) or m.group(3) or m.group(4)
            if name and (m.group(4) is None or name.startswith("test")):
                out.add(name)
    for m in JS_TEST.finditer(tp):
        if m.group(1) == sign:
            out.add(m.group(3))
    return out


def runner_kind(text: str) -> str:
    if "cargo test" in text:
        return "rust-legacy"
    if re.search(r"(^|\s)go test", text, re.M):
        return "go-legacy"
    if "/etc/cooperdata/test_cmd" in text:
        return "universal"
    if re.search(r"pytest \$TEST_FILES -x", text):
        return "pytest-x"
    if "pytest" in text:
        return "pytest-verbose"
    return "other"


def check_feature(task_dir: Path, fdir: Path, vfeat: dict | None, rkind: str) -> list[dict]:
    issues = []
    fp = (fdir / "feature.patch").read_text(errors="replace")
    tp = (fdir / "tests.patch").read_text(errors="replace")

    def add(code, severity, detail):
        issues.append(dict(code=code, severity=severity, detail=detail))

    # S1: harness strips test-path files from the graded patch -> gold gets mutilated
    stripped = [f for f in patch_files(fp) if is_test_path(f)]
    if stripped:
        add("gold_touches_test_path", "high", f"feature.patch edits {stripped}; harness strips these before grading")
    # S2: tests.patch editing non-test files (it is applied on top of the agent patch)
    nontest = [f for f in patch_files(tp) if not is_test_path(f)]
    if nontest:
        add("tests_patch_touches_nontest", "medium", f"tests.patch edits non-test paths {nontest}")
    if not patch_files(tp):
        add("tests_patch_empty", "high", "tests.patch has no file diffs")
    # S3: hygiene — removed tests, removed asserts, skip markers
    removed = test_defs(tp, "-") - test_defs(tp, "+")
    if removed:
        add("tests_removed", "high", f"tests.patch deletes existing tests {sorted(removed)}")
    rm_asserts = sum(1 for l in tp.splitlines() if l.startswith("-") and not l.startswith("---") and ASSERT.search(l))
    add_asserts = sum(1 for l in tp.splitlines() if l.startswith("+") and not l.startswith("+++") and ASSERT.search(l))
    if rm_asserts > add_asserts:
        add("asserts_net_removed", "medium", f"tests.patch removes {rm_asserts} assert lines, adds {add_asserts}")
    if SKIP.search(tp):
        add("skip_marker_added", "medium", "tests.patch adds skip/xfail/only markers: " + SKIP.search(tp).group(0)[:120])
    added = test_defs(tp, "+")
    if not added:
        add("no_new_test_functions", "low", "tests.patch only modifies existing tests")
    # S5: runner-specific selection hazards
    if rkind == "rust-legacy":
        rust_tests = set(RUST_TEST_ATTR.findall(tp))
        unselected = sorted(t for t in rust_tests if not t.startswith("test"))
        if unselected and not any(t.startswith("test") for t in rust_tests):
            add("runner_misses_tests", "high", f"rust runner only selects fn test*; new tests {unselected} -> falls back to full suite")
        elif unselected:
            add("runner_misses_tests", "high", f"rust runner only selects fn test*; new tests {unselected} are never run")
    if rkind == "go-legacy":
        add("go_unanchored_run", "low", "go runner uses unanchored -run without -v; no-match exits 0")
    # S4: evidence from the pipeline's own verification.json
    if vfeat is None:
        add("no_verification_record", "high", "feature missing from verification.json")
    else:
        if not vfeat.get("verdict"):
            add("pipeline_verdict_false", "high", "verification.json verdict=false")
        exp = vfeat.get("expected_tests") or []
        if not exp:
            add("no_expected_tests", "medium", "expected_tests empty -> noop is vacuously valid")
        noop = vfeat.get("noop", {}).get("parsed", {})
        st = noop.get("statuses", {})
        # every parsed instance (incl. parametrizations) of an expected test
        new_passing = []
        for e in exp:
            hits = [s for k, s in st.items() if k.endswith("::" + e) or re.search(r"(::|^|\s)" + re.escape(e) + r"(\[|$)", k)]
            if hits and all(s == "PASSED" for s in hits) and e in added:
                new_passing.append(e)
        if new_passing:
            add("new_test_passes_on_base", "low", f"newly added tests already pass without the feature: {new_passing}")
        undeclared = sorted(a for a in added if a not in exp and not any(a in x for x in exp))
        if undeclared and exp:
            add("added_tests_not_in_expected", "low", f"new tests not graded by pipeline: {undeclared[:8]}")
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("dataset"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows, task_rows = [], []
    for tdir in sorted(a.dataset.glob("*_task/task*")):
        vpath = tdir / "verification.json"
        v = json.loads(vpath.read_text()) if vpath.exists() else {}
        vfeats = {f["feature_id"]: f for f in v.get("features", [])}
        rtext = (tdir / "runner.sh").read_text()
        rkind = runner_kind(rtext)
        summ = v.get("summary", {})
        task_rows.append(dict(task=str(tdir.relative_to(a.dataset)), runner=rkind,
                              combined_verified=summ.get("combined_verified"),
                              all_features_valid=summ.get("all_features_valid"),
                              any_pair_conflict=summ.get("any_pair_conflict"),
                              breaks_base_suite=summ.get("combined_breaks_base_suite")))
        for fdir in sorted(tdir.glob("feature*"), key=lambda p: int(p.name[7:])):
            fid = int(fdir.name[7:])
            for iss in check_feature(tdir, fdir, vfeats.get(fid), rkind):
                rows.append(dict(task=str(tdir.relative_to(a.dataset)), feature=fid, runner=rkind, **iss))
    (a.out / "static_issues.json").write_text(json.dumps(rows, indent=1))
    (a.out / "static_tasks.json").write_text(json.dumps(task_rows, indent=1))
    print("runner kinds:", Counter(t["runner"] for t in task_rows))
    print("task summary flags false:", {k: sum(1 for t in task_rows if t[k] is False) for k in ["combined_verified", "all_features_valid", "any_pair_conflict"]},
          "breaks_base_suite true:", sum(1 for t in task_rows if t["breaks_base_suite"]))
    c = Counter((r["severity"], r["code"]) for r in rows)
    for (sev, code), n in sorted(c.items()):
        feats = len({(r["task"], r["feature"]) for r in rows if r["code"] == code})
        print(f"{sev:6} {code:30} {n:4} issues / {feats} features")


if __name__ == "__main__":
    main()
