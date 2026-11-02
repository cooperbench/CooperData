"""Check B repair: fix one feature from its judge report, without regenerating data.

Only feature.md and tests.patch may change; feature.patch (gold) is never modified -- it stays the
witness that the task is solvable. Nothing in dataset/ is written: the fixed files are staged under
<out>/<repo_task>/<task>/feature<N>/ for review (apply_fixes.py copies approved ones into dataset/).

Pipeline per feature:
  1. workspace   writable checkout of the base commit with gold + tests applied (tree/), an editable
                 copy of feature.md, and the judge report + originals under ref/ (read-only by convention)
  2. fixer       headless `claude -p` (Read/Grep/Glob/Edit/Write, confined to the workspace) edits
                 feature.md and the test files in tree/, and returns structured output: the action,
                 what it changed per issue, and executable counterexamples
  3. extract     new tests.patch = git diff of test-path files in tree/; every non-test file must be
                 byte-identical to base + gold, otherwise the fix is rejected
  4. validate    in the task image (same runner as the CooperBench harness):
                   gold / no-op / combined with the new tests  -> pass / fail / pass
                   each counterexample with the OLD and the NEW tests -> must flip as declared
  5. leak check  on the feature.md diff (judge_spec.LEAK_SYSTEM, no gold visible)
  6. re-judge    judge_spec.py on a staged copy of the task

Usage:
    python scripts/quality/fix_feature.py --task-dir dataset/arrow_task/task1107 --feature 4 \
        --judge quality_reports/check_b/full/arrow_task/task1107/feature4/judge.json --out quality_reports/check_b/fix_pilot
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_gradeability_docker import docker_exec, filter_test_files, image_for, run_mode, sh  # noqa: E402
from check_gradeability_static import is_test_path  # noqa: E402
from judge_spec import (CACHE, LEAK_SCHEMA, LEAK_SYSTEM, build_case, checkout, resolve_base,  # noqa: E402
                        run_claude, test_status, usage_of)

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("COOPERBENCH_IMAGE_OVERRIDES", str(ROOT / "quality_reports/check_a/image_fixes/image_overrides.json"))
IGNORED_TYPES = {"gold_scope_creep"}  # RL never uses gold; gold bugs outside the tested path are out of scope

FIX_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["action", "rationale", "changes", "exclude_pairs", "counterexamples", "residual_risks"],
    "properties": {
        "action": {"type": "string", "enum": ["fixed", "drop", "exclude_pairs", "no_change"],
                   "description": "fixed = edited feature.md and/or tests; drop = feature cannot be repaired "
                   "minimally; exclude_pairs = the only remaining problem is a real contradiction with sibling "
                   "features (list them); no_change = every blocker/major issue is a false positive"},
        "rationale": {"type": "string"},
        "changes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["issue_index", "decision", "file", "what"],
            "properties": {
                "issue_index": {"type": "integer", "description": "index into judge.json issues"},
                "decision": {"type": "string", "enum": ["fixed_in_spec", "fixed_in_tests", "rejected_false_positive",
                                                         "exclude_pair", "out_of_scope"]},
                "file": {"type": "string", "enum": ["feature.md", "tests", "none"]},
                "what": {"type": "string"},
            }}},
        "exclude_pairs": {"type": "array", "items": {"type": "integer"}, "description": "sibling feature ids"},
        "counterexamples": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "issue_index", "purpose", "expect_old_tests", "expect_new_tests", "start_from", "edits"],
            "properties": {
                "id": {"type": "string"},
                "issue_index": {"type": "integer"},
                "purpose": {"type": "string", "description": "e.g. 'spec-correct alternative that the old tests "
                            "wrongly rejected' or 'cheating implementation the old tests wrongly accepted'"},
                "expect_old_tests": {"type": "string", "enum": ["pass", "fail"]},
                "expect_new_tests": {"type": "string", "enum": ["pass", "fail"]},
                "start_from": {"type": "string", "enum": ["base", "gold"],
                               "description": "tree the edits apply to: the unmodified base, or base + gold"},
                "edits": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["path", "old", "new"],
                    "properties": {
                        "path": {"type": "string", "description": "repo-relative path of a NON-test source file"},
                        "old": {"type": "string", "description": "exact text that occurs exactly once in that file "
                                "of the chosen start tree; empty string = create the file with `new`"},
                        "new": {"type": "string"},
                    }}},
            }}},
        "residual_risks": {"type": "string"},
    },
}

FIX_SYSTEM = """You repair one feature of a CooperBench-style coding benchmark that will be used as RL training data. \
A policy sees ONLY feature.md and the repository at the base commit; its patch is rewarded by the hidden tests. \
feature.patch is the reference ("gold") implementation: it is NOT used for training and you must NOT change it, \
but it must keep passing the tests -- it is the proof that the task is solvable.

You are given an audit (ref/judge.json, ref/report.md). Fix its blocker and major issues, except:
- gold_scope_creep (bugs in gold outside the tested path): out of scope, ignore.
- untested_requirement that is only a coverage gap (the spec asks for something no test checks): out of scope \
unless the judge marked it blocker. Do not add tests for these.
- minor issues: ignore.
The audit can be wrong. Verify every claim against the files and the repo before acting; if a claim is false, \
record it as rejected_false_positive.

Workspace (your current directory):
- feature.md          the spec. EDIT IN PLACE.
- tree/               a checkout of the repository at the base commit with gold AND the hidden tests applied. You \
may edit TEST files here (tests/, *_test.go, test_*.py, *.test.js, ...). Never edit non-test source files: any \
change to them invalidates the fix.
- ref/                judge.json, report.md, feature.patch, tests.patch (original), other_features/*.md, \
test_status.json. Read-only.

How to fix (CooperBench SPEC_AUDIT rules):
1. Spec does not state something the tests pin (a public name, signature, literal message, numeric constant, one \
of several defensible designs): add the MINIMAL statement to feature.md as a contract. State observable behaviour \
at a public boundary only. Never name helpers or internals the agent would have to invent, never say where the \
change goes or which internal call raises -- that is a leak. Match the style of the existing feature.md; do not \
rewrite unrelated text.
2. Spec and tests disagree: if gold and the tests agree, correct the spec; if gold and the spec agree, correct the test.
3. Assertion checks an implementation detail (private attribute, a mock of an internal, a specific exit mechanism): \
rewrite the assertion so it checks the same observable behaviour through the public surface. Naming the private \
thing in the spec is NOT an acceptable fix.
4. Tests cannot fail for an incorrect implementation (vacuous): add assertions that check the spec's core behaviour \
through the public API. Every new assertion must hold for gold -- read gold carefully, you cannot run code.
5. feature.md is broken (placeholder, error text, reasoning transcript): rewrite it from the tests and gold as an \
issue-style spec in the format of ref/other_features/*.md, stating every contract the tests pin and nothing about \
internals.
6. Conflicts with sibling features. Exclude a pair ONLY when no merged tree can satisfy both test suites -- the \
tests demand contradictory observable behaviour for the same input (e.g. one test requires a key to map to "F543", \
the sibling's test requires "F545"). Then, if amending a spec resolves it, do that; otherwise return exclude_pairs \
with the sibling ids. Do NOT exclude for conflicts two cooperating agents can coordinate away: duplicate \
declarations of the same alias/function, overlapping edits to the same function, one feature subsuming another, \
features asking for the same thing -- those are exactly what the benchmark trains. If combined.patch passes both \
test suites without a hack, the pair is satisfiable and must not be excluded. \
Beware: the task's combined.patch (joint solution of all features) sometimes "resolves" a contradiction with a hack \
such as a str subclass whose __eq__ matches both values -- that is evidence of a real contradiction, not a resolution.
7. Feature has no testable behaviour: return drop.
Prefer amending feature.md over changing tests (deleting assertions shrinks what is measured). Keep existing \
assertions that are fine. Keep test style consistent with the file.

Counterexamples (required for every issue you fix): concrete source edits that demonstrate the fix, which will be \
EXECUTED against the old and the new tests. For a spec/over-tight fix: an implementation that is correct under the \
NEW feature.md but that the OLD tests rejected (expect_old_tests=fail, expect_new_tests=pass). For a vacuous-test \
fix: a cheating implementation the old tests accepted (expect_old_tests=pass, expect_new_tests=fail). Edits are exact \
search/replace on NON-test source files of the chosen start tree ("base" = unmodified repo; "gold" = repo + \
feature.patch, i.e. the non-test files you see in tree/). `old` must occur exactly once. Keep them small; usually \
start_from="gold" and change only the detail in question. Read the exact text from tree/ (for gold) or from the \
original file content implied by ref/feature.patch (for base) so the match succeeds."""


def git(*args, cwd):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr[-1500:]}")
    return p.stdout


def bare_of(url: str) -> Path:
    slug = re.sub(r"\.git$", "", url.rstrip("/")).split("github.com/")[1].replace("/", "__")
    return CACHE / f"{slug}.git"


def make_tree(url: str, sha: str, dest: Path, patches: list[str]) -> Path:
    checkout(url, sha)  # ensures the bare clone has the commit
    bare = bare_of(url)
    if dest.exists():
        remove_tree(bare, dest)
    git("worktree", "add", "-q", "--detach", str(dest), sha, cwd=bare)
    for p in patches:
        if p.strip():
            pf = dest.parent / f".apply_{abs(hash(p))}.patch"
            pf.write_text(p)
            try:
                git("apply", "--whitespace=nowarn", str(pf), cwd=dest)
            except RuntimeError:
                git("apply", "--3way", "--whitespace=nowarn", str(pf), cwd=dest)
            pf.unlink()
    return dest


def remove_tree(bare: Path, dest: Path):
    subprocess.run(["git", "worktree", "remove", "--force", str(dest)], cwd=bare, capture_output=True)
    shutil.rmtree(dest, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=bare, capture_output=True)


def diff_vs_base(tree: Path, select) -> str:
    git("add", "-A", cwd=tree)
    names = [n for n in git("diff", "--cached", "--name-only", "HEAD", cwd=tree).split("\n") if n and select(n)]
    if not names:
        return ""
    out = git("diff", "--cached", "--binary", "HEAD", "--", *names, cwd=tree)
    git("reset", "-q", cwd=tree)
    return out


def unified(a: str, b: str, name: str) -> str:
    return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), f"a/{name}", f"b/{name}"))


class Container:
    def __init__(self, image: str):
        if sh(["docker", "image", "inspect", image], timeout=60).returncode:
            r = sh(["docker", "pull", "--platform", "linux/amd64", "-q", image], timeout=3600)
            if r.returncode:
                raise RuntimeError(f"pull {image}: {r.stderr[-500:]}")
        r = sh(["docker", "run", "-d", "--platform", "linux/amd64", "--entrypoint", "", image, "sleep", "infinity"], timeout=300)
        if r.returncode:
            raise RuntimeError(f"start {image}: {r.stderr[-500:]}")
        self.cid = r.stdout.strip()

    def grade(self, tests: str, agent: str | None, timeout=900) -> dict:
        res = run_mode(self.cid, tests, filter_test_files(agent) if agent else None, timeout)
        return {k: res[k] for k in ("exit_code", "passed", "failed", "passed_grade", "seconds")} | {"tail": res["tail"][-1500:]}

    def close(self):
        sh(["docker", "rm", "-f", self.cid], timeout=120)


def build_counterexample(ce: dict, url: str, sha: str, gold: str, scratch: Path) -> tuple[str | None, str | None]:
    """Apply a counterexample's search/replace edits to base or base+gold; return (patch vs base, error)."""
    dest = scratch / f"ce_{re.sub(r'[^A-Za-z0-9_-]', '_', ce['id'])}"
    tree = make_tree(url, sha, dest, [filter_test_files(gold)] if ce["start_from"] == "gold" else [])
    try:
        for e in ce["edits"]:
            if is_test_path(e["path"]):
                return None, f"edit touches a test path: {e['path']}"
            p = tree / e["path"]
            if e["old"] == "":
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(e["new"])
                continue
            if not p.exists():
                return None, f"no such file: {e['path']}"
            text = p.read_text()
            n = text.count(e["old"])
            if n != 1:
                return None, f"`old` occurs {n} times in {e['path']}"
            p.write_text(text.replace(e["old"], e["new"]))
        patch = diff_vs_base(tree, lambda n: not is_test_path(n))
        return (patch or None), (None if patch else "counterexample produces an empty patch")
    finally:
        remove_tree(bare_of(url), tree)


def attempt_fix(a, out: Path, attempt: int, feedback: dict | None):
    task_dir = a.task_dir.resolve()
    fdir = task_dir / f"feature{a.feature}"
    label = f"{task_dir.parent.name}/{task_dir.name}/feature{a.feature}"
    out.mkdir(parents=True, exist_ok=True)
    log = lambda *m: print(f"[fix {label}]", *m, file=sys.stderr, flush=True)
    url, sha = resolve_base(task_dir)
    judge_dir = a.judge.resolve().parent

    orig_md = (fdir / "feature.md").read_text()
    orig_tests = (fdir / "tests.patch").read_text()
    gold = (fdir / "feature.patch").read_text()
    combined = (task_dir / "combined.patch").read_text() if (task_dir / "combined.patch").exists() else None

    # 1. workspace ------------------------------------------------------------------------------------
    work = Path(tempfile.mkdtemp(prefix="fixws_", dir=str(CACHE.parent)))
    try:
        (work / "feature.md").write_text(orig_md)
        ref = work / "ref"
        ref.mkdir()
        for name in ("judge.json", "report.md"):
            shutil.copy(judge_dir / name, ref / name)
        shutil.copy(fdir / "feature.patch", ref / "feature.patch")
        shutil.copy(fdir / "tests.patch", ref / "tests.patch")
        others = [p for p in task_dir.glob("feature*") if p.is_dir() and p.name != fdir.name and (p / "feature.md").exists()]
        if others:
            (ref / "other_features").mkdir()
            for p in others:
                shutil.copy(p / "feature.md", ref / "other_features" / f"{p.name}.md")
        st = test_status(task_dir, a.feature)
        if st:
            (ref / "test_status.json").write_text(json.dumps(st, indent=1))
        if feedback:
            (ref / "previous_attempt.json").write_text(json.dumps(feedback, indent=1))
        tree = make_tree(url, sha, work / "tree", [filter_test_files(gold), orig_tests])
        log("workspace ready", work)

        # 2. fixer --------------------------------------------------------------------------------------
        raw = run_fixer(work, a.model, a.budget, out / "transcript_fix.jsonl", bool(feedback))
        fx = raw["structured_output"]
        (out / "fix.json").write_text(json.dumps(fx, indent=1))
        (out / "fix_actions.json").write_text(json.dumps(raw["_actions"], indent=1))
        meta = {"feature": label, "attempt": attempt, "fixer": usage_of(raw)}
        log("fixer:", fx["action"], f"${raw.get('total_cost_usd', 0):.2f}")

        # 3. extract ------------------------------------------------------------------------------------
        new_md = (work / "feature.md").read_text()
        new_tests_raw = diff_vs_base(tree, is_test_path)
        src_diff = diff_vs_base(tree, lambda n: not is_test_path(n))
        gold_tree = make_tree(url, sha, work / "gold_tree", [filter_test_files(gold)])
        gold_src = diff_vs_base(gold_tree, lambda n: not is_test_path(n))
        remove_tree(bare_of(url), gold_tree)
        gold_intact = src_diff == gold_src
        orig_tree = make_tree(url, sha, work / "orig_tree", [filter_test_files(gold), orig_tests])
        tests_changed = diff_vs_base(orig_tree, is_test_path) != new_tests_raw
        remove_tree(bare_of(url), orig_tree)
        new_tests = new_tests_raw if tests_changed else orig_tests
        (out / "feature.md").write_text(new_md)
        (out / "tests.patch").write_text(new_tests)
        md_diff = unified(orig_md, new_md, "feature.md")
        tests_diff = unified(orig_tests, new_tests, "tests.patch") if tests_changed else ""
        (out / "changes.diff").write_text(md_diff + tests_diff)
        val = {"gold_intact": gold_intact, "spec_changed": new_md != orig_md, "tests_changed": tests_changed}
        if not gold_intact:
            (out / "gold_tampered.diff").write_text(unified(gold_src, src_diff, "non-test-source"))
            log("REJECT: non-test source changed")

        # 4. validate -----------------------------------------------------------------------------------
        if fx["action"] in ("fixed", "no_change", "exclude_pairs") and gold_intact:
            c = Container(image_for(task_dir.parent.name, task_dir.name))
            try:
                val["gold"] = c.grade(new_tests, gold)
                val["noop"] = c.grade(new_tests, None)
                if combined:
                    val["combined"] = c.grade(new_tests, combined)
                ces = []
                scratch = work / "ce"
                scratch.mkdir()
                for ce in fx["counterexamples"]:
                    patch, err = build_counterexample(ce, url, sha, gold, scratch)
                    row = {"id": ce["id"], "issue_index": ce["issue_index"], "purpose": ce["purpose"],
                           "expect_old": ce["expect_old_tests"], "expect_new": ce["expect_new_tests"], "build_error": err}
                    if patch:
                        (out / f"counterexample_{ce['id']}.patch").write_text(patch)
                        old_r, new_r = c.grade(orig_tests, patch), c.grade(new_tests, patch)
                        row |= {"old": "pass" if old_r["passed_grade"] else "fail",
                                "new": "pass" if new_r["passed_grade"] else "fail",
                                "old_tail": old_r["tail"][-600:], "new_tail": new_r["tail"][-600:]}
                        row["as_expected"] = row["old"] == row["expect_old"] and row["new"] == row["expect_new"]
                    ces.append(row)
                    log("counterexample", ce["id"], {k: row.get(k) for k in ("old", "new", "as_expected", "build_error")})
                val["counterexamples"] = ces
            finally:
                c.close()
            val["grading_ok"] = (val["gold"]["passed_grade"] and not val["noop"]["passed_grade"]
                                 and (not combined or val["combined"]["passed_grade"] or bool(fx["exclude_pairs"])))
            val["counterexamples_ok"] = bool(ces) and all(r.get("as_expected") for r in ces)
            log("grading_ok", val["grading_ok"], "counterexamples_ok", val["counterexamples_ok"])

        # 5. leak check ---------------------------------------------------------------------------------
        if val["spec_changed"] and gold_intact:
            lcase = work / "leak_input"
            lcase.mkdir()
            (lcase / "feature.md").write_text(new_md)
            (lcase / "tests.patch").write_text(new_tests)
            (lcase / "amendments.json").write_text(json.dumps([{"index": 0, "issue": "spec amended during repair",
                                                                 "amendment": md_diff}], indent=1))
            lrepo = checkout(url, sha)
            lraw = run_claude("Files here: feature.md (already amended), tests.patch, amendments.json (a unified diff "
                              f"of the amendment). Repository at base: {lrepo}. Judge whether the ADDED lines leak.",
                              LEAK_SYSTEM, LEAK_SCHEMA, lcase, lrepo, a.model, a.budget, out / "transcript_leak.jsonl")
            val["leak"] = lraw["structured_output"]["amendments"]
            meta["leak"] = usage_of(lraw)
            log("leak:", [x["leaks"] for x in val["leak"]])
    finally:
        try:
            remove_tree(bare_of(url), work / "tree")
        except Exception:
            pass
        shutil.rmtree(work, ignore_errors=True)

    # 6. re-judge ---------------------------------------------------------------------------------------
    pre, _ = status_of(fx, {**val, "rejudge": {"remaining": []}})
    if fx["action"] in ("fixed", "no_change", "exclude_pairs") and pre != "rejected" and not a.skip_rejudge:
        stage = Path(tempfile.mkdtemp(prefix="fixstage_")) / task_dir.parent.name / task_dir.name
        shutil.copytree(task_dir, stage)
        (stage / f"feature{a.feature}" / "feature.md").write_text(new_md)
        (stage / f"feature{a.feature}" / "tests.patch").write_text(new_tests)
        p = subprocess.run([sys.executable, str(Path(__file__).parent / "judge_spec.py"), "--task-dir", str(stage),
                            "--feature", str(a.feature), "--out", str(out / "rejudge"), "--repo-dir", str(checkout(url, sha)),
                            "--model", a.model], capture_output=True, text=True)
        shutil.rmtree(stage.parent.parent, ignore_errors=True)
        rj = out / "rejudge" / label / "judge.json"
        if rj.exists():
            j = json.loads(rj.read_text())
            left = [x for x in j["issues"] if x["severity"] in ("blocker", "major") and x["type"] not in IGNORED_TYPES
                    and not (x["type"] == "untested_requirement" and x["severity"] == "major")]
            val["rejudge"] = {"verdict": j["verdict"], "remaining": [f"{x['severity']}:{x['type']}: {x['description'][:200]}" for x in left]}
            meta["rejudge"] = json.loads((out / "rejudge" / label / "meta.json").read_text()).get("cost_usd")
        else:
            val["rejudge"] = {"error": p.stderr[-1000:]}

    val["status"], val["status_reasons"] = status_of(fx, val)
    val["accepted"] = val["status"] == "accepted"
    meta["cost_usd"] = round(sum(v.get("cost_usd") or 0 for v in (meta.get("fixer", {}), meta.get("leak", {})))
                             + (meta.get("rejudge") or 0), 3)
    (out / "validation.json").write_text(json.dumps(val, indent=1))
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    (out / "report.md").write_text(render(label, fx, val, md_diff, tests_diff, meta))
    return fx, val, meta


def feedback_of(fx: dict, val: dict) -> dict:
    """What the next attempt needs to know about why this one was rejected."""
    keep = lambda r: {k: r.get(k) for k in ("passed_grade", "passed", "failed", "tail")} if r else None
    return {"previous_fix": fx, "rejected_because": val.get("status_reasons"),
            "new_tests_with_gold": keep(val.get("gold")), "new_tests_with_noop": keep(val.get("noop")),
            "new_tests_with_combined_patch": keep(val.get("combined")),
            "counterexamples": [{k: r.get(k) for k in ("id", "purpose", "expect_old", "old", "expect_new", "new",
                                                       "build_error", "old_tail", "new_tail")} for r in val.get("counterexamples", [])],
            "leak": val.get("leak"),
            "note": "combined.patch is the pipeline's joint solution of all features in the task. If it fails your new "
                    "tests, check whether it only passed the old tests through a hack (e.g. a str subclass whose __eq__ "
                    "matches two contradictory values): then the sibling features genuinely contradict this one and the "
                    "right answer is exclude_pairs, not a test rewrite."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-dir", type=Path, required=True)
    ap.add_argument("--feature", type=int, required=True)
    ap.add_argument("--judge", type=Path, required=True, help="judge.json from judge_spec.py")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--budget", type=float, default=8.0)
    ap.add_argument("--skip-rejudge", action="store_true")
    ap.add_argument("--retries", type=int, default=1, help="re-run the fixer with the rejection feedback")
    ap.add_argument("--notes", type=Path, help="reviewer notes (text) + previous fix.json dir: re-fix with this feedback")
    a = ap.parse_args()

    task_dir = a.task_dir.resolve()
    label = f"{task_dir.parent.name}/{task_dir.name}/feature{a.feature}"
    out = (a.out / label).resolve()
    if out.exists():
        shutil.rmtree(out)
    first_feedback = None
    if a.notes:
        prev_dir = a.notes.parent
        first_feedback = {"reviewer_notes": a.notes.read_text()}
        if (prev_dir / "fix.json").exists():
            first_feedback["previous_fix"] = json.loads((prev_dir / "fix.json").read_text())
    fx, val, meta = attempt_fix(a, out, 1, first_feedback)
    if val["status"] == "rejected" and fx["action"] != "drop" and a.retries > 0:
        prev = out / "attempt1"
        prev.mkdir()
        for p in list(out.iterdir()):
            if p.name != "attempt1":
                shutil.move(str(p), prev / p.name)
        cost1 = meta["cost_usd"]
        fx, val, meta = attempt_fix(a, out, 2, feedback_of(fx, val))
        meta["cost_usd"] = round(meta["cost_usd"] + cost1, 3)
        (out / "meta.json").write_text(json.dumps(meta, indent=1))
        (out / "report.md").write_text((out / "report.md").read_text().replace(
            "· cost", f"· (attempt 1 rejected: {'; '.join(json.loads((prev / 'validation.json').read_text())['status_reasons'])}) · total cost", 1))
    print(json.dumps({"feature": label, "action": fx["action"], "status": val["status"], "attempt": meta["attempt"],
                      "reasons": val["status_reasons"], "cost_usd": meta["cost_usd"],
                      "usage": (meta["fixer"].get("rate_limit") or {}).get("utilization")}))



def status_of(fx: dict, val: dict) -> tuple[str, list[str]]:
    """accepted / needs_review / rejected, plus reasons. fix_batch.py re-applies it, so the rule can change
    without re-running fixes."""
    if fx["action"] == "drop":
        return "needs_review", ["drop proposed"]
    if not val.get("gold_intact", True):
        return "rejected", ["non-test source changed"]
    why = []
    if "gold" in val and not val["gold"]["passed_grade"]:
        why.append("gold fails the new tests")
    if "noop" in val and val["noop"]["passed_grade"]:
        why.append("no-op passes the new tests")
    if "combined" in val and not val["combined"]["passed_grade"] and not fx["exclude_pairs"]:
        why.append("combined.patch fails the new tests")
    bad = [r["id"] for r in val.get("counterexamples", []) if not r.get("as_expected")]
    if bad:
        why.append(f"counterexamples not as declared: {bad}")
    if fx["action"] == "fixed" and not val.get("counterexamples"):
        why.append("no counterexamples")
    if any(x["leaks"] for x in val.get("leak", [])):
        why.append("spec amendment leaks")
    if why:
        return "rejected", why
    rem = val.get("rejudge", {}).get("remaining")
    if rem is None:
        return "needs_review", ["no re-judge result"]
    if fx["exclude_pairs"]:
        rem = [r for r in rem if "cross_feature_conflict" not in r]
    if rem:
        return "needs_review", [f"re-judge: {r}" for r in rem]
    if fx["exclude_pairs"]:
        return "needs_review", [f"pair exclusion proposed: {fx['exclude_pairs']}"]
    return "accepted", []


def run_fixer(work: Path, model: str, budget: float, transcript: Path, retry: bool = False) -> dict:
    prompt = ("Repair this feature following your instructions. Read ref/report.md and ref/judge.json "
              "first, verify each blocker/major issue against the files, then edit feature.md and/or the test files under "
              "tree/, and return the structured result.")
    if retry:
        prompt += (" A previous attempt was not accepted; ref/previous_attempt.json has its fix and why (execution results "
                   "and/or reviewer_notes from a human reviewer, which take precedence over the audit). The workspace is "
                   "reset to the original files. Read it first and address every point.")
    cmd = ["claude", "-p", prompt,
           "--system-prompt", FIX_SYSTEM, "--restricted", "--tools", "Read,Grep,Glob,Edit,Write",
           "--allowedTools", "Read,Grep,Glob,Edit,Write", "--strict-mcp-config", "--no-session-persistence",
           "--model", model, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--json-schema", json.dumps(FIX_SCHEMA), "--max-budget-usd", str(budget)]
    from judge_spec import rate_limit_of, summarize_actions
    t0 = time.time()
    p = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    transcript.write_text(p.stdout)
    events = [json.loads(l) for l in p.stdout.splitlines() if l.strip().startswith("{")]
    out = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if out is None or out.get("structured_output") is None:
        sys.exit(f"fixer failed (exit {p.returncode}): {p.stderr[-2000:]} {json.dumps(out)[:1500] if out else ''}")
    out["_wall_s"] = round(time.time() - t0, 1)
    out["_actions"] = summarize_actions(events, work)
    out["_rate_limit"] = rate_limit_of(events)
    return out


def render(label, fx, val, md_diff, tests_diff, meta) -> str:
    g = lambda k: ("pass" if val[k]["passed_grade"] else "FAIL") if k in val else "—"
    L = [f"# Fix: {label}", "", f"**Action: {fx['action']}** · status: **{val['status']}** · attempt {meta.get('attempt', 1)} "
         f"· cost ${meta['cost_usd']:.2f}", ""] + [f"- {r}" for r in val["status_reasons"]] + ["", fx["rationale"], "", "## Per issue", "", "| issue | decision | file | what |", "|---|---|---|---|"]
    L += [f"| {c['issue_index']} | {c['decision']} | {c['file']} | {c['what']} |" for c in fx["changes"]]
    if fx["exclude_pairs"]:
        L += ["", f"Exclude pairs with features: {fx['exclude_pairs']}"]
    L += ["", "## Validation", "",
          f"- gold untouched: {val.get('gold_intact')} · spec changed: {val.get('spec_changed')} · tests changed: {val.get('tests_changed')}",
          f"- new tests: gold {g('gold')} · no-op {('fail (good)' if 'noop' in val and not val['noop']['passed_grade'] else g('noop'))} · combined {g('combined')}"]
    for r in val.get("counterexamples", []):
        L.append(f"- counterexample `{r['id']}` ({r['purpose']}): old tests {r.get('old', '—')} (expected {r['expect_old']}), "
                 f"new tests {r.get('new', '—')} (expected {r['expect_new']}) → {'OK' if r.get('as_expected') else 'NOT AS EXPECTED'}"
                 + (f" — build error: {r['build_error']}" if r.get("build_error") else ""))
    for x in val.get("leak", []):
        L.append(f"- leak check: {'**LEAKS**' if x['leaks'] else 'no leak'} — {x['reason'][:400]}")
    if "rejudge" in val:
        rj = val["rejudge"]
        L.append(f"- re-judge: {rj.get('verdict', 'error')}" + ("".join(f"\n  - remaining {r}" for r in rj.get("remaining", [])) or ""))
    L += ["", f"Residual risks: {fx['residual_risks']}", "", "## Diff", "", "```diff", (md_diff + tests_diff) or "(no file changes)", "```"]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
