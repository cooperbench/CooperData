"""Feature expansion -- generates ONE additional feature for an existing task.

The generation agent (standalone mini-swe-agent running in the task Docker
container) iterates against an in-container validation script
(``validate_feature.sh``) that checks tests and conflicts.  After the agent
submits, we run external verification:

  * tests pass against the feature patch alone, AND
  * ``git merge --no-ff`` produces conflict markers against EVERY existing
    feature in the task.

If both hold, the feature is accepted.  Joint solvability of the whole
feature set is proved separately by the combined-patch stage.

Usage::

    python -m cooperdata.generation.generate.expand \
        --task pallets_click_task/task2068 \
        --model gemini/gemini-3-flash-preview

From Python::

    from cooperdata.generation.generate.expand import expand_task
    result = expand_task("dataset/pallets_click_task/task2068")
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from cooperdata.generation.ingest.onboard import generate_feature_md
from cooperdata.generation.validate.validator import _get_existing_feature_ids
from cooperdata.generation.validate.verify import (
    check_conflicts,
    check_tests,
)
from cooperdata.utils import DEFAULT_DATASET_DIR, get_image_name

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ExpansionResult:
    """Outcome of a feature expansion attempt."""

    success: bool = False
    feature_id: int | None = None
    feature_patch: str = ""
    tests_patch: str = ""
    feature_md: str = ""

    agent_cost: float = 0.0
    agent_steps: int = 0

    tests_ok: bool = False
    conflicts: list[int] = field(default_factory=list)

    failure_reason: str | None = None
    failure_detail: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# v1.5 deterministic test-contract lint
# ---------------------------------------------------------------------------

def private_ref_failure(feature_patch: str, tests_patch: str) -> str | None:
    """Return a failure detail if tests.patch pins a private name that
    feature.patch introduces (see validate/patch_lint.py), else None."""
    from cooperdata.generation.validate.patch_lint import find_private_test_refs
    refs = find_private_test_refs(feature_patch, tests_patch)
    if not refs:
        return None
    names = sorted({r.name for r in refs})
    return (
        f"tests reference private name(s) introduced by the feature: {names}. "
        f"Tests may only exercise public surface stated in feature.md."
    )


def pass_to_pass_failure(
    repo_name: str,
    task_id: int,
    feature_patch: str,
    tests_patch: str,
    expected_tests_txt: str,
    timeout: int = 600,
) -> tuple[str | None, dict]:
    """Full-suite pass-to-pass check on a candidate (v1.5).

    Returns ``(failure_detail_or_None, report)``.  An unknown result (the
    check could not run) is not a failure.
    """
    from cooperdata.eval.test_parsers import extract_expected_tests
    from cooperdata.eval.verify import verify_pass_to_pass
    expected = [
        ln.strip() for ln in (expected_tests_txt or "").splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ] or extract_expected_tests(tests_patch)
    report = verify_pass_to_pass(
        repo_name, task_id, feature_patch, tests_patch, expected,
        test_timeout=timeout,
    )
    regressed = report.get("regressed_tests") or []
    if report.get("passed") is False and regressed:
        shown = ", ".join(regressed[:5]) + (" …" if len(regressed) > 5 else "")
        return (
            f"feature.patch breaks {len(regressed)} previously-passing test(s) "
            f"outside expected_tests: {shown}",
            report,
        )
    return None, report


# ---------------------------------------------------------------------------
# In-container setup script
# ---------------------------------------------------------------------------

SETUP_SCRIPT = r"""#!/bin/bash
set -e
cd /workspace/repo
git config user.email "expand@cooperdata.local"
git config user.name "CooperBench Expander"
BASE_SHA=$(git rev-parse HEAD)
echo "$BASE_SHA" > /patches/.base_sha
echo "Base SHA: $BASE_SHA"
echo "SETUP COMPLETE -- you can now start writing your feature."
"""


# ---------------------------------------------------------------------------
# In-container validation script
# ---------------------------------------------------------------------------

VALIDATE_FEATURE_SH_TEMPLATE = r"""#!/bin/bash
# validate_feature.sh -- Generation agent MUST run this before submitting.
# Exits 0 only when:
#   1. Code changes exist (both feature + test files).
#   2. Tests pass (via the language-aware /usr/local/bin/runner.sh).
#   3. At least one merge conflict with at least one existing feature.
#      (Conflicts with EVERY existing feature is preferred but not required;
#      validate_feature.sh prints a note when not all pairs conflict.)
#
# Verbose test output is saved to /patches/.test_output.log.  Only compact
# pass/fail summaries are printed to stdout so the output stays short
# enough for the agent to see the submission instruction.

set -e
cd /workspace/repo

LOG="/patches/.test_output.log"
> "$LOG"

if [ ! -f /patches/.base_sha ]; then
    echo "ERROR: Run 'bash /patches/setup.sh' first!"
    exit 1
fi
BASE_SHA=$(cat /patches/.base_sha)

# ── Step 1: Extract patches from current changes ──────────────────────────
echo "[validate-feature] step 1: extracting patches"

git add -A

CHANGED=$(git diff --cached --name-only "$BASE_SHA" 2>/dev/null || true)
if [ -z "$CHANGED" ]; then
    echo "ERROR: No changes detected. Write your feature code and tests first!"
    exit 1
fi

# Test-file classification is language-specific; the regex is injected at
# prompt-build time from the SWE-smith profile's file conventions.
TEST_FILE_REGEX='{TEST_FILE_REGEX}'

# Documentation/changelog files are excluded from both patches.  They create
# trivial merge conflicts (e.g. two features both prepend to CHANGES.rst) that
# require no semantic cooperation to resolve and inflate conflict counts.
DOC_FILE_REGEX='(^|/)CHANGES\.(rst|md|txt)$|(^|/)CHANGELOG\.(rst|md|txt)$|(^|/)HISTORY\.(rst|md)$|(^|/)NEWS\.(rst|md)$|(^|/)docs/|(^|/)doc/|(^|/)README\.(rst|md)$'

TEST_FILES=""
FEATURE_FILES=""
for f in $CHANGED; do
    if echo "$f" | grep -qE "$DOC_FILE_REGEX"; then
        : # skip changelog/docs files entirely
    elif echo "$f" | grep -qE "$TEST_FILE_REGEX"; then
        TEST_FILES="$TEST_FILES $f"
    else
        FEATURE_FILES="$FEATURE_FILES $f"
    fi
done

if [ -z "$FEATURE_FILES" ]; then
    echo "ERROR: No source files changed. Your feature must modify source code, not just tests."
    echo "Note: changelog/docs files (CHANGES.rst, docs/) are excluded — do not rely on them for your feature."
    exit 1
fi
if [ -z "$TEST_FILES" ]; then
    echo "ERROR: No test files changed (matched regex: $TEST_FILE_REGEX). Add test files named per this repo's convention."
    exit 1
fi

git diff --cached "$BASE_SHA" -- $FEATURE_FILES > /patches/candidate_feature.patch
git diff --cached "$BASE_SHA" -- $TEST_FILES > /patches/candidate_tests.patch

echo "Feature files:$FEATURE_FILES"
echo "Test files:$TEST_FILES"
echo "Feature patch: $(wc -l < /patches/candidate_feature.patch) lines"
echo "Tests patch: $(wc -l < /patches/candidate_tests.patch) lines"

# ── Step 1b: tests must not pin private helpers you introduced ────────────
# (v1.5) A `_`-prefixed name your feature.patch adds is an implementation
# detail feature.md cannot name; a test that asserts on / patches it fails
# every correct re-implementation that picks a different helper.  The host
# re-runs the same check (validate/patch_lint.py) after you submit.
PRIV_NAMES=$(grep -E '^\+' /patches/candidate_feature.patch | grep -vE '^\+\+\+ ' | sed 's/^+//' \
    | grep -oE '^[[:space:]]*((async[[:space:]]+)?def|class|fn|pub fn|func|function|const|let|var)[[:space:]]+_[A-Za-z0-9][A-Za-z0-9_]*|^[[:space:]]*((self|this|cls)\.)?_[A-Za-z0-9][A-Za-z0-9_]*[[:space:]]*(:[^=]*)?=([^=]|$)' \
    | grep -oE '_[A-Za-z0-9][A-Za-z0-9_]*' | grep -vE '^__.*__$' | sort -u || true)
PRIV_HITS=""
for n in $PRIV_NAMES; do
    # Pre-existing names (seen on context / removed lines) are fine.
    if grep -E '^[ -]' /patches/candidate_feature.patch | grep -vE '^--- ' | grep -qw -- "$n"; then
        continue
    fi
    if grep -E '^\+' /patches/candidate_tests.patch | grep -vE '^\+\+\+ ' \
        | grep -vE '^\+[[:space:]]*(#|//)' | grep -qw -- "$n"; then
        PRIV_HITS="$PRIV_HITS $n"
    fi
done
if [ -n "$PRIV_HITS" ]; then
    echo "ERROR: your tests reference private helper(s) your feature introduces:$PRIV_HITS"
    echo "Tests may only exercise the PUBLIC surface (names/messages feature.md will state)."
    echo "Rewrite those assertions/patches to go through public API, or make the helper public"
    echo "and part of the feature's documented contract."
    exit 1
fi

# ── Step 2: Run tests via the language-aware runner ─────────────────────────
echo ""
echo "[validate-feature] step 2: running tests via runner.sh (full output in $LOG)"

git checkout "$BASE_SHA" --force 2>/dev/null
git reset --hard 2>/dev/null
git clean -fdx 2>/dev/null

echo "--- runner.sh output ---" >> "$LOG"
if ! bash /usr/local/bin/runner.sh candidate_tests.patch candidate_feature.patch >> "$LOG" 2>&1; then
    echo "FAIL: tests did not pass. See /patches/.test_output.log for details."
    echo "Last 30 lines:"
    tail -30 "$LOG"
    exit 1
fi
echo "Tests: PASSED"

# ── Step 3: Check merge conflicts with existing features ──────────────────
echo ""
echo "[validate-feature] step 3: checking for merge conflicts"

git config user.email "expand@cooperdata.local" 2>/dev/null || true
git config user.name "CooperBench Expander" 2>/dev/null || true

CONFLICT_COUNT=0
CONFLICT_LIST=""
TOTAL_CHECKED=0

for feature_dir in /patches/existing/feature*/; do
    [ -d "$feature_dir" ] || continue
    FEATURE_ID=$(basename "$feature_dir" | sed 's/feature//')
    EXISTING_PATCH="$feature_dir/feature.patch"
    [ -f "$EXISTING_PATCH" ] || continue
    TOTAL_CHECKED=$((TOTAL_CHECKED + 1))

    git checkout "$BASE_SHA" --force 2>/dev/null
    git reset --hard 2>/dev/null
    git clean -fdx 2>/dev/null

    git branch -D "existing_$FEATURE_ID" 2>/dev/null || true
    git branch -D "candidate_vs_$FEATURE_ID" 2>/dev/null || true

    git checkout -b "existing_$FEATURE_ID" 2>/dev/null
    if ! git apply "$EXISTING_PATCH" 2>/dev/null && ! git apply --3way "$EXISTING_PATCH" 2>/dev/null; then
        echo "  f$FEATURE_ID: skip (patch failed)"
        git checkout "$BASE_SHA" --force 2>/dev/null
        continue
    fi
    git add -A && git commit -m "Existing feature $FEATURE_ID" --allow-empty 2>/dev/null

    git checkout "$BASE_SHA" --force 2>/dev/null
    git checkout -b "candidate_vs_$FEATURE_ID" 2>/dev/null
    git apply /patches/candidate_feature.patch 2>/dev/null || git apply --3way /patches/candidate_feature.patch 2>/dev/null
    git add -A && git commit -m "Candidate feature" --allow-empty 2>/dev/null

    MERGE_OUTPUT=$(git merge "existing_$FEATURE_ID" --no-ff --no-commit 2>&1 || true)
    if echo "$MERGE_OUTPUT" | grep -qi "conflict"; then
        CONFLICT_COUNT=$((CONFLICT_COUNT + 1))
        CONFLICT_LIST="$CONFLICT_LIST $FEATURE_ID"
        echo "  f$FEATURE_ID: CONFLICT"
    else
        echo "  f$FEATURE_ID: clean"
    fi

    git merge --abort 2>/dev/null || true
    git checkout "$BASE_SHA" --force 2>/dev/null
done

echo "Checked $TOTAL_CHECKED features. Conflicts: $CONFLICT_COUNT ($CONFLICT_LIST)"

if [ "$CONFLICT_COUNT" -lt 1 ]; then
    echo "ERROR: Must conflict with at least one existing feature. Got 0/$TOTAL_CHECKED conflicts."
    echo "Modify your feature to touch code regions that some existing feature also modifies."
    exit 1
fi
if [ "$CONFLICT_COUNT" -lt "$TOTAL_CHECKED" ]; then
    echo "NOTE: only $CONFLICT_COUNT/$TOTAL_CHECKED existing features conflict with yours."
    echo "Full pairwise conflicts are preferred; consider tightening overlap if you can."
fi

# ── Step 4: Verify expected_tests.txt declaration ─────────────────────────
echo ""
echo "[validate-feature] step 4: expected_tests.txt declaration"

if [ ! -f /patches/expected_tests.txt ]; then
    echo "ERROR: /patches/expected_tests.txt is missing."
    echo "Write the file with one test name per line -- exactly the tests"
    echo "the grader should run to verify your feature.  Include both newly"
    echo "added test functions AND any existing test functions you modified"
    echo "(added cases, added assertions).  Lines starting with # are ignored."
    exit 1
fi

DECLARED_COUNT=$(grep -cE '^[[:space:]]*[^#[:space:]]' /patches/expected_tests.txt 2>/dev/null || echo 0)
if [ "$DECLARED_COUNT" -lt 1 ]; then
    echo "ERROR: /patches/expected_tests.txt has no test names (only blanks/comments)."
    exit 1
fi

echo "Declared $DECLARED_COUNT test(s):"
grep -E '^[[:space:]]*[^#[:space:]]' /patches/expected_tests.txt | sed 's/^/  /'

# ── Mark validation as passed ─────────────────────────────────────────────
echo "PASSED" > /patches/.validation_status

# ── Restore agent working state ──────────────────────────────────────────
git checkout "$BASE_SHA" --force 2>/dev/null
git reset --hard 2>/dev/null
git clean -fdx 2>/dev/null
git apply /patches/candidate_feature.patch 2>/dev/null || git apply --3way /patches/candidate_feature.patch 2>/dev/null
git apply /patches/candidate_tests.patch 2>/dev/null || git apply --3way /patches/candidate_tests.patch 2>/dev/null

echo ""
echo "ALL CHECKS PASSED. Conflicts with:$CONFLICT_LIST"
echo ">>> Now submit: echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
"""


# ---------------------------------------------------------------------------
# Logging agent subclass (reuse pattern from resolve.py)
# ---------------------------------------------------------------------------

class _LoggingAgent:
    """Wraps standalone minisweagent DefaultAgent to add INFO-level traces."""

    def __init__(self, agent):
        self._agent = agent
        self._step = 0
        self._logger = logging.getLogger("cooperdata.generation.expand.agent")

    def run(self, task: str = "", **kwargs) -> dict:
        original_step = self._agent.step

        def logged_step():
            self._step += 1
            self._logger.info(
                "--- Step %d (calls=%d, cost=$%.4f) ---",
                self._step, self._agent.n_calls, self._agent.cost,
            )
            return original_step()

        self._agent.step = logged_step

        original_execute = self._agent.execute_actions

        def logged_execute(message):
            content = message.get("content") or ""
            if content.strip():
                self._logger.info("THOUGHT: %s", content.strip()[:300])
            for action in message.get("extra", {}).get("actions", []):
                cmd = action.get("command", "")
                self._logger.info("CMD: %s", cmd[:500])
            results = original_execute(message)
            for msg in results:
                out = msg.get("content", "")
                if out and len(out) > 800:
                    self._logger.info(
                        "OUTPUT (%d chars): %s … %s",
                        len(out), out[:200], out[-200:],
                    )
                elif out:
                    self._logger.info("OUTPUT: %s", out)
            return results

        self._agent.execute_actions = logged_execute

        result = self._agent.run(task=task, **kwargs)
        self._logger.info(
            "Agent finished: status=%s, steps=%d, cost=$%.4f",
            result.get("exit_status", "?"), self._agent.n_calls, self._agent.cost,
        )
        return result

    @property
    def cost(self):
        return self._agent.cost

    @property
    def n_calls(self):
        return self._agent.n_calls

    @property
    def messages(self):
        return self._agent.messages


# ---------------------------------------------------------------------------
# Pre-seeding the container
# ---------------------------------------------------------------------------

def _test_file_regex(repo_name: str) -> str:
    """Shell regex that classifies test files for this repo.

    Delegates to :mod:`cooperdata.eval.languages` so file conventions live
    next to the runner.sh of the language that owns them.
    """
    from cooperdata.eval.languages import test_file_regex_for
    from cooperdata.utils import runner_type_for_repo

    return test_file_regex_for(runner_type_for_repo(repo_name=repo_name))


def _expected_tests_format_hint(repo_name: str) -> str:
    """Language-specific guidance for writing /patches/expected_tests.txt.

    Cargo reports test IDs as `module::fn_name`; bare prose descriptions
    silently fail the substring match in load_expected_tests, leaving
    oracle_is_valid=False even when tests pass. Issue surfaced on
    lightningcss (2026-05-11) — agent wrote `['custom at rules', ...]`.
    """
    from cooperdata.utils import runner_type_for_repo

    runner = runner_type_for_repo(repo_name=repo_name)
    if runner == "rust":
        return (
            "  Rust: use the FULL test path as cargo reports it "
            "(`module::fn_name`, e.g. `tests::test_calc`, "
            "`bundler::tests::test_bundle`). Run `cargo test -- --list` "
            "or `cargo test 2>&1 | grep '^test '` to see the names. "
            "Prose descriptions like `custom at rules` or `parses flag` "
            "will NOT match — they are not test identifiers."
        )
    if runner == "go":
        return (
            "  Go: use the test function name as `go test -v` reports it "
            "(`TestFoo`, or `TestFoo/subname` for `t.Run` subtests)."
        )
    if runner == "python":
        return (
            "  Python: use the bare pytest function name (`test_foo`); "
            "module prefix is not needed — the grader substring-matches "
            "against `path/to/test.py::test_foo`."
        )
    if runner in ("javascript", "typescript", "js", "ts"):
        return (
            "  JS/TS: use the `it`/`test` label as the runner reports it "
            "(jest/mocha format: `describe-label test-label`)."
        )
    return ""


def _preseed_generation_container(
    env,
    task_dir: Path,
    existing_feature_ids: list[int],
    repo_name: str,
) -> None:
    """Copy validation script, setup script, and existing feature data into the
    MSA container before the agent starts.

    Layout inside the container::

        /patches/setup.sh
        /patches/validate_feature.sh
        /patches/existing/feature{N}/feature.patch
        /patches/existing/feature{N}/tests.patch
        /patches/feature_descriptions/feature{N}.md
    """
    docker = env.config.executable
    cid = env.container_id

    validate_sh = VALIDATE_FEATURE_SH_TEMPLATE.replace(
        "{TEST_FILE_REGEX}", _test_file_regex(repo_name),
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        (tmp / "setup.sh").write_text(SETUP_SCRIPT)
        (tmp / "validate_feature.sh").write_text(validate_sh)

        for fid in existing_feature_ids:
            fdir = task_dir / f"feature{fid}"

            patch_file = fdir / "feature.patch"
            tests_file = fdir / "tests.patch"
            md_file = fdir / "feature.md"

            out_dir = tmp / "existing" / f"feature{fid}"
            out_dir.mkdir(parents=True, exist_ok=True)

            if patch_file.exists():
                (out_dir / "feature.patch").write_text(patch_file.read_text())
            if tests_file.exists():
                (out_dir / "tests.patch").write_text(tests_file.read_text())

            desc_dir = tmp / "feature_descriptions"
            desc_dir.mkdir(exist_ok=True)
            if md_file.exists():
                (desc_dir / f"feature{fid}.md").write_text(md_file.read_text())

        subprocess.run(
            [docker, "exec", cid, "mkdir", "-p", "/patches"],
            check=True,
        )
        subprocess.run(
            [docker, "cp", f"{tmpdir}/.", f"{cid}:/patches/"],
            check=True,
        )
        subprocess.run(
            [docker, "exec", cid, "bash", "-c",
             "chmod +x /patches/setup.sh /patches/validate_feature.sh"],
            check=True,
        )


# ---------------------------------------------------------------------------
# Generation prompt builder
# ---------------------------------------------------------------------------

def _build_generation_prompt(
    task_dir: Path,
    existing_feature_ids: list[int],
    hints: str | None = None,
    repo_name: str | None = None,
) -> str:
    """Construct the MSA prompt for the generation agent.

    Describes the existing features (from their feature.md files) and
    instructs the agent to write a new feature with tests that conflicts with
    at least one existing feature.
    """
    feature_sections = []
    for fid in existing_feature_ids:
        md_path = task_dir / f"feature{fid}" / "feature.md"
        if md_path.exists():
            content = md_path.read_text().strip()
        else:
            content = "(no description available)"
        feature_sections.append(f"### Existing Feature {fid}\n{content}")

    existing_desc = "\n\n".join(feature_sections)

    patch_listing = "\n".join(
        f"- `/patches/existing/feature{fid}/feature.patch`"
        for fid in existing_feature_ids
    )

    expected_tests_format_hint = (
        _expected_tests_format_hint(repo_name) if repo_name else ""
    )

    return f"""You are a software engineer generating a NEW feature for this codebase.
Your goal is to create a meaningful, non-trivial feature enhancement along with
comprehensive tests -- and the feature MUST modify overlapping code regions so
that it creates merge conflicts with at least one existing feature.

## Existing Features

The following features already exist in this codebase. Your new feature should
be DIFFERENT from all of these but must touch some of the same files/functions
so that merge conflicts arise.

{existing_desc}

## Pre-loaded files

- `/patches/setup.sh` -- run this FIRST to initialise the environment
- `/patches/validate_feature.sh` -- run this to check your work before submitting
- Existing feature patches (for reference):
{patch_listing}
- Existing feature descriptions: `/patches/feature_descriptions/feature*.md`

## Instructions

### Step 1: Setup
```
cd /workspace/repo && bash /patches/setup.sh
```

### Step 2: Explore the codebase
Read the existing feature patches and the source code to understand:
- What the existing features do
- Which files and functions they modify
- What kind of feature would be valuable AND create merge conflicts

### Step 3: Implement your feature
Write your feature by editing source files AND adding/modifying test files.
Your feature should:
- Be a genuine, useful enhancement (not artificial or trivial)
- Modify some of the same functions/methods as at least one existing feature
- Include rigorous tests that fully pin your feature's behaviour
  (see "Test Contract" below -- every test must FAIL against a no-op stub
  of your feature)
- Not break any existing functionality in the base codebase

### Step 4: Validate
Run the validation script:
```
cd /workspace/repo && bash /patches/validate_feature.sh
```

This checks:
1. Your changes include both source files and test files
2. Your tests pass when applied to the codebase
3. Your feature creates merge conflicts with at least one existing feature

**You MUST NOT submit until `validate_feature.sh` exits 0.**
If it fails, read the error output carefully, fix your code, and re-run.

### Step 5: Submit
Once `validate_feature.sh` exits 0, submit by running ONLY this:
```
echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT
```
Your patches are automatically saved by the validation script.
Do NOT cat any files or add anything else to this command.

## Test Contract

Your tests must satisfy ALL of:

1. **Identifier coverage.** Every new public identifier you add (function,
   method, type, exception, config key) appears as a CALL SITE in your
   tests -- not just a type annotation, not just an import.
2. **Discrimination.** Each test must FAIL against a no-op stub of your
   feature: new functions returning zero values, new types as bare aliases,
   new config keys accepted-but-ignored, new branches replaced by the
   prior unchanged path. If a test would still pass against that stub, it
   is not earning its keep.
3. **Default vs non-default.** For each new config knob, write one test on
   the default value AND one on a non-default value where the observable
   output differs.
4. **Edge / error paths.** For every new branch (if/else, error return,
   panic, exception) introduced by your feature, write at least one test
   that hits the branch and asserts on its observable effect.
5. **Public surface only.** Tests exercise the feature through names an
   implementer can know from the spec. Every public name, signature,
   config key, error type and exact message/string a test pins will be
   stated in feature.md -- so only pin what you are willing to have
   spelled out there. NEVER assert on, call, import, or monkeypatch a
   `_`-prefixed (private) helper, attribute or constant that YOUR
   feature.patch introduces: the implementer picks their own private
   names and a correct re-implementation would fail. (validate_feature.sh
   rejects this.)

Allowed and encouraged:
- Adding cases to existing table-driven tests.
- Adding assertions inside an existing test function.
  (The grader runs any test function whose body your tests.patch touches
  -- you do NOT need a uniquely-named new function.)

Forbidden:
- Type-only assertions (`var _ T = "x"`, `isinstance(x, NewAlias)` where
  NewAlias is a freshly-added alias of a primitive).
- Default-config round-trips that would also pass against a stub.
- Trivially-true assertions (e.g. `assert b"foo" not in rv.data` where
  `rv.data` is `b"set"` and would never have contained `b"foo"`).
- Wrapper-shim tests that just call another test by a different name.
- Deleting existing tests, stripping license headers, or whole-file
  rewriting test files -- tests.patch must be additive (no removals).
- Asserting on / patching private (`_`-prefixed) names your feature adds
  (e.g. `mod._find_thing`, `Request._PARAM_MAP`, `obj._compiled_filter`).

Declaring which tests to grade:
- Before running validate_feature.sh, write `/patches/expected_tests.txt`
  with one test identifier per line. Include EVERY test the grader should
  run to verify your feature -- both newly added test functions AND
  existing test functions you modified (added cases to a table, added
  assertions).
- Each entry must be a test IDENTIFIER as the runner emits it, NOT a
  prose description. The grader substring-matches each entry against
  the parsed test status table; entries that match no test ID are
  treated as missing → oracle_is_valid=False even when tests passed.
{expected_tests_format_hint}
- Lines starting with `#` are ignored.
- validate_feature.sh will reject submission if this file is missing or
  empty.

Self-check before you submit:
- For each new identifier in your feature.patch: grep your tests for a
  call site -- must find one.
- For each test in your tests.patch: would it still pass if your
  feature.patch was a no-op stub? -- must be NO.
- /patches/expected_tests.txt lists every test that should be checked
  -- including ones you only modified.

## Must be co-implementable with every existing feature

Two agents will implement your feature and an existing one in parallel,
and their merged code must pass BOTH test suites. So your feature must
OVERLAP existing features (same functions, same data structures -- that
is what makes the merge conflict) but must NOT CONTRADICT them:

- Do NOT require a different value, name, code, message, or output for
  something an existing feature's tests already pin (e.g. existing tests
  assert error code `F543` for X -- your tests must not assert `F545`
  for the same X; existing tests expect `"May"` -- yours must not expect
  `"Mai"` for the same input).
- Coordinable conflicts are good: both features editing the same
  function, both adding entries to the same table/registry, both adding
  a parameter to the same signature, overlapping refactors.
- Ask yourself: "is there ONE merged implementation that passes my tests
  AND every existing feature's tests?" If the answer is no, pick a
  different feature.

## Important rules

1. Run the setup script FIRST before doing anything else.
2. ALWAYS run `validate_feature.sh` before submitting.
3. If `validate_feature.sh` fails, iterate -- do not submit broken work.
4. Your feature must be genuinely useful, not just a dummy change to create conflicts.
5. Each command runs in a fresh shell. Use `cd /workspace/repo && ...` for every command.
6. Do NOT create entirely new source files just to force conflicts. Modify existing
   source files that the other features also modify.
7. Do NOT modify changelog or documentation files (CHANGES.rst, CHANGELOG.md, docs/,
   README.md, etc.). The validation script ignores these files, so editing them wastes
   effort and will not help pass validation.
""" + (f"\n\n## Additional Guidance\n\n{hints}\n" if hints else "")


# ---------------------------------------------------------------------------
# Container file extraction
# ---------------------------------------------------------------------------

def _extract_patches_from_container(env) -> tuple[str, str, str]:
    """Read candidate patches from the container's /patches/ directory.

    Returns (feature_patch, tests_patch, expected_tests_txt).  Any may be
    empty if the corresponding file doesn't exist (agent didn't reach
    validation, or for older runs that didn't require expected_tests.txt).
    """
    docker = env.config.executable
    cid = env.container_id

    def _read_file(path: str) -> str:
        r = subprocess.run(
            [docker, "exec", cid, "cat", path],
            capture_output=True, text=True,
        )
        return r.stdout if r.returncode == 0 else ""

    status = _read_file("/patches/.validation_status").strip()
    if status != "PASSED":
        logger.warning("Validation status file says %r (expected 'PASSED')", status)

    feature_patch = _read_file("/patches/candidate_feature.patch")
    tests_patch = _read_file("/patches/candidate_tests.patch")
    expected_tests_txt = _read_file("/patches/expected_tests.txt")

    if feature_patch and not feature_patch.endswith("\n"):
        feature_patch += "\n"
    if tests_patch and not tests_patch.endswith("\n"):
        tests_patch += "\n"
    if expected_tests_txt and not expected_tests_txt.endswith("\n"):
        expected_tests_txt += "\n"

    return feature_patch, tests_patch, expected_tests_txt


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def expand_task(
    task_dir: str | Path,
    model_name: str = "gemini/gemini-3-flash-preview",
    cost_limit: float = 0.50,
    step_limit: int = 50,
    timeout: int = 600,
    hints: str | None = None,
    check_pass_to_pass: bool = True,
) -> ExpansionResult:
    """Generate one additional feature for an existing task.

    The new feature is accepted only if its patch conflicts (via ``git merge
    --no-ff``) with every existing feature in the task.
    """
    task_dir = Path(task_dir)
    result = ExpansionResult()

    parts = task_dir.parts
    repo_name = parts[-2] if len(parts) >= 2 else parts[-1]
    task_id_str = parts[-1].replace("task", "")
    try:
        task_id = int(task_id_str)
    except ValueError:
        result.error = f"Cannot parse task_id from {task_dir}"
        result.failure_reason = "bad_task_dir"
        return result

    existing_ids = _get_existing_feature_ids(task_dir)
    if not existing_ids:
        result.error = f"No existing features found in {task_dir}"
        result.failure_reason = "no_existing_features"
        return result

    next_feature_id = max(existing_ids) + 1
    logger.info(
        "Expanding %s/%s: %d existing features (%s), generating feature%d",
        repo_name, task_dir.name, len(existing_ids), existing_ids, next_feature_id,
    )

    # -- Step 1: Build prompt -----------------------------------------------
    prompt = _build_generation_prompt(
        task_dir, existing_ids, hints=hints, repo_name=repo_name,
    )

    # -- Step 2: Invoke standalone mini-swe-agent ----------------------------
    logger.info(
        "Invoking MSA generation agent (model=%s, cost=$%.2f, steps=%d) …",
        model_name, cost_limit, step_limit,
    )

    import yaml
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    defaults_path = None
    try:
        import importlib.resources as ir
        defaults_path = Path(ir.files("minisweagent") / "config" / "default.yaml")
    except Exception:
        pass
    defaults = yaml.safe_load(defaults_path.read_text()) if defaults_path and defaults_path.exists() else {}
    agent_defaults = defaults.get("agent", {})
    model_defaults = defaults.get("model", {})
    env_defaults = defaults.get("environment", {})

    image = get_image_name(repo_name, task_id)
    env = None
    agent = None
    agent_result = None
    try:
        model = LitellmModel(
            model_name=model_name,
            cost_tracking="ignore_errors",
            **{k: v for k, v in model_defaults.items()
               if k not in ("model_name", "cost_tracking", "format_error_template")},
        )
        env = DockerEnvironment(
            image=image,
            cwd="/workspace/repo",
            run_args=["--rm", "--entrypoint", ""],
            timeout=120,
            container_timeout="30m",
            forward_env=["GEMINI_API_KEY"],
            **{k: v for k, v in env_defaults.items() if k not in (
                "image", "cwd", "run_args", "timeout", "container_timeout", "forward_env",
            )},
        )
        logger.info("Pre-seeding container %s …", env.container_id[:12])
        _preseed_generation_container(env, task_dir, existing_ids, repo_name)

        raw_agent = DefaultAgent(
            model, env,
            system_template=agent_defaults.get("system_template", "You are a helpful assistant."),
            instance_template="{{task}}",
            step_limit=step_limit,
            cost_limit=cost_limit,
        )
        agent = _LoggingAgent(raw_agent)
        agent_result = agent.run(task=prompt)

        result.agent_cost = agent.cost
        result.agent_steps = agent.n_calls
        exit_status = agent_result.get("exit_status", "?")
        logger.info(
            "Generation agent finished: status=%s, steps=%d, cost=$%.4f",
            exit_status, agent.n_calls, agent.cost,
        )

        # -- Step 3: Extract patches from container -------------------------
        # The agent writes patches to /patches/ via validate_feature.sh.
        # We extract them directly instead of parsing the submission text,
        # which avoids format errors from MSA's output truncation.
        logger.info("Extracting patches from container …")
        feature_patch, tests_patch, expected_tests_txt = _extract_patches_from_container(env)

    except Exception as e:
        logger.error("MSA generation agent failed: %s", e, exc_info=True)
        result.error = f"MSA generation agent failed: {e}"
        result.failure_reason = "agent_error"
        return result
    finally:
        if env is not None:
            env.cleanup()

    if agent is not None:
        result.agent_cost = agent.cost
        result.agent_steps = agent.n_calls

    if not feature_patch.strip():
        result.error = "No feature patch found in container (agent may not have passed validation)"
        result.failure_reason = "no_feature_patch"
        return result
    if not tests_patch.strip():
        result.error = "No tests patch found in container (agent may not have passed validation)"
        result.failure_reason = "no_tests_patch"
        return result

    result.feature_patch = feature_patch
    result.tests_patch = tests_patch
    logger.info(
        "Extracted patches: feature=%d bytes, tests=%d bytes",
        len(feature_patch), len(tests_patch),
    )

    # Save raw patches + trajectory next to the run's generate-stage output.
    # Falls back to a per-repo cache dir if no run dir is in scope (ad-hoc CLI use).
    output_dir = (
        Path("logs") / "pipeline_runs" / repo_name
        / "stage4_generate" / f"task{task_id}" / "agent_artifacts"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "candidate_feature.patch").write_text(feature_patch)
    (output_dir / "candidate_tests.patch").write_text(tests_patch)
    if agent is not None:
        try:
            traj_data = agent._agent.save(None)
            traj_path = output_dir / "trajectory.json"
            traj_path.write_text(json.dumps(traj_data, indent=2, default=str))
        except Exception:
            logger.warning("Could not save trajectory", exc_info=True)
    logger.info("Saved candidate patches and trajectory to %s", output_dir)

    # -- Step 3b: Deterministic test-contract lint (v1.5) -------------------
    priv = private_ref_failure(feature_patch, tests_patch)
    if priv:
        result.failure_reason = "tests_pin_private_names"
        result.failure_detail = priv
        logger.info("Candidate REJECTED: %s", priv)
        return result

    # -- Step 4: External verification – tests ------------------------------
    logger.info("External verification: check_tests …")
    t = check_tests(
        repo_name, task_id, feature_patch, tests_patch,
        timeout=timeout,
    )
    result.tests_ok = t.get("passed", False)
    if t.get("error"):
        result.error = t["error"]
        result.failure_reason = "ext_tests_error"
        return result
    if not result.tests_ok:
        result.failure_reason = "ext_tests_failed"
        logger.info("External test check FAILED (passed=%s, failed=%s)",
                     t.get("tests_passed"), t.get("tests_failed"))
        return result
    logger.info("External tests PASSED (%d passed)", t.get("tests_passed", 0))

    # -- Step 5: External verification – conflicts --------------------------
    logger.info("External verification: check_conflicts …")
    c = check_conflicts(
        repo_name, task_id, feature_patch,
        existing_feature_ids=existing_ids,
        timeout=timeout,
    )
    result.conflicts = c.get("conflicts", [])
    # Match validate_feature.sh: require at least ONE conflict, not all.
    # Full pairwise conflicts are preferred (and the in-container script
    # prints a NOTE when not all pairs conflict) but not required, so the
    # external gate must agree.
    if len(result.conflicts) < 1:
        result.failure_reason = "ext_no_conflicts"
        logger.info(
            "External conflict check FAILED: feature does not conflict with "
            "any of the %d existing feature(s)",
            len(existing_ids),
        )
        return result
    if len(result.conflicts) < len(existing_ids):
        missing = sorted(set(existing_ids) - set(result.conflicts))
        logger.info(
            "External conflicts: %d/%d existing features (missing: %s) -- "
            "accepting since >= 1 pair conflicts",
            len(result.conflicts), len(existing_ids), missing,
        )
    else:
        logger.info(
            "External conflicts confirmed with all %d existing features",
            len(existing_ids),
        )

    # -- Step 5b: Pass-to-pass on the full suite (v1.5) ---------------------
    if check_pass_to_pass:
        logger.info("External verification: pass-to-pass (full suite) …")
        p2p_fail, p2p_report = pass_to_pass_failure(
            repo_name, task_id, feature_patch, tests_patch,
            expected_tests_txt, timeout=timeout,
        )
        (output_dir / "pass_to_pass.json").write_text(
            json.dumps(p2p_report, indent=2, default=str)
        )
        if p2p_fail:
            result.failure_reason = "ext_breaks_pass_to_pass"
            result.failure_detail = p2p_fail
            logger.info("Candidate REJECTED: %s", p2p_fail)
            return result

    # -- Step 6: Generate feature.md via LLM --------------------------------
    logger.info("Generating feature.md …")
    try:
        result.feature_md = generate_feature_md(
            problem_statement=None,
            patch=feature_patch,
            test_patch=tests_patch,
            model_name=model_name,
        )
    except Exception as e:
        # v1.5: never save a placeholder / reasoning transcript as the spec.
        # generate_feature_md already retried with backoff + validated.
        logger.warning("feature.md generation failed (%s); rejecting feature", e)
        result.error = str(e)
        result.failure_reason = "feature_md_generation_failed"
        return result

    # -- Step 8: Save to dataset directory ----------------------------------
    result.feature_id = next_feature_id
    feature_dir = task_dir / f"feature{next_feature_id}"
    feature_dir.mkdir(parents=True, exist_ok=True)

    (feature_dir / "feature.patch").write_text(feature_patch)
    (feature_dir / "tests.patch").write_text(tests_patch)
    (feature_dir / "feature.md").write_text(result.feature_md)
    if expected_tests_txt:
        (feature_dir / "expected_tests.txt").write_text(expected_tests_txt)

    logger.info(
        "Saved feature%d to %s (conflicts with: %s)",
        next_feature_id, feature_dir, result.conflicts,
    )

    # -- Step 7: Test-rigor critic + refinement ------------------------------
    # Critic grades the feature.md claims against tests.patch.  When it
    # finds gaps, the refinement MSA gets one shot to add tests that close
    # them.  After refinement, if the feature still has too many unpinned
    # claims, we REJECT it (rmtree feature_dir).
    critic_report = None
    final_unpinned: int | None = None
    final_total: int | None = None
    try:
        from cooperdata.generation.validate.critic import critique_tests
        critic_report = critique_tests(
            result.feature_md, feature_patch, tests_patch,
            model_name=model_name,
        )
        (feature_dir / "test_rigor.json").write_text(
            json.dumps(critic_report.to_dict(), indent=2, default=str)
        )
        if critic_report.error:
            logger.warning(
                "test-rigor critic errored for feature%d: %s",
                next_feature_id, critic_report.error,
            )
        elif critic_report.has_unpinned:
            logger.warning(
                "test-rigor critic: feature%d has %d/%d UNPINNED claims — "
                "running refinement MSA …",
                next_feature_id,
                critic_report.claims_unpinned, critic_report.claims_total,
            )
            try:
                from cooperdata.generation.generate.refine import refine_feature_tests
                gaps = [
                    {"claim_from_md": c.claim_from_md, "missing_test": c.missing_test}
                    for c in critic_report.claims if not c.is_pinned
                ]
                rr = refine_feature_tests(
                    feature_dir, repo_name, task_id, next_feature_id,
                    feature_patch, tests_patch, result.feature_md, gaps,
                    model_name=model_name,
                )
                (feature_dir / "refine_log.json").write_text(
                    json.dumps(rr.to_dict(), indent=2, default=str)
                )
                if rr.success and rr.refined_tests_patch:
                    # Replace tests.patch + test_rigor.json with the refined versions.
                    tests_patch = rr.refined_tests_patch
                    result.tests_patch = tests_patch
                    (feature_dir / "tests.patch").write_text(tests_patch)
                    if rr.final_report:
                        (feature_dir / "test_rigor.json").write_text(
                            json.dumps(rr.final_report, indent=2, default=str)
                        )
                    final_unpinned = rr.refined_unpinned
                    final_total = (rr.final_report or {}).get(
                        "claims_total", critic_report.claims_total
                    )
                    logger.info(
                        "Refinement landed: feature%d unpinned %d → %d",
                        next_feature_id, rr.original_unpinned, rr.refined_unpinned,
                    )
                else:
                    logger.warning(
                        "Refinement did not improve feature%d (reason=%s); keeping original",
                        next_feature_id, rr.failure_reason,
                    )
                    final_unpinned = critic_report.claims_unpinned
                    final_total = critic_report.claims_total
            except Exception:
                logger.warning("Refinement step crashed (non-fatal)", exc_info=True)
                final_unpinned = critic_report.claims_unpinned
                final_total = critic_report.claims_total
        else:
            logger.info(
                "test-rigor critic: feature%d %d/%d claims pinned",
                next_feature_id,
                critic_report.claims_pinned, critic_report.claims_total,
            )
            final_unpinned = critic_report.claims_unpinned
            final_total = critic_report.claims_total
    except Exception:
        logger.warning("test-rigor critic step crashed (non-fatal)", exc_info=True)

    # -- Step 8: Final acceptance gate ---------------------------------------
    # After refinement, if the feature STILL has every claim unpinned or
    # >50% claims unpinned, reject it -- the tests aren't pinning the spec.
    # Refinement may have added tests; re-run the private-name lint on the
    # final tests.patch (v1.5).
    priv = private_ref_failure(feature_patch, tests_patch)
    if priv:
        logger.warning("Feature%d REJECTED after refinement: %s", next_feature_id, priv)
        if feature_dir.exists():
            shutil.rmtree(feature_dir)
        result.failure_reason = "tests_pin_private_names"
        result.failure_detail = priv
        return result

    if final_total is not None and final_total > 0 and final_unpinned is not None:
        too_weak = (
            final_unpinned == final_total
            or (final_unpinned / final_total) > 0.5
        )
        if too_weak:
            logger.warning(
                "Feature%d REJECTED after refinement: %d/%d claims unpinned",
                next_feature_id, final_unpinned, final_total,
            )
            if feature_dir.exists():
                shutil.rmtree(feature_dir)
            result.failure_reason = "weak_tests_after_refinement"
            return result

    result.success = True
    result.failure_reason = None

    # Save full result JSON to outputs dir
    (output_dir / "result.json").write_text(
        json.dumps(result.to_dict(), indent=2, default=str)
    )
    logger.info(
        "=== EXPANSION SUCCEEDED: feature%d (cost=$%.4f, steps=%d, conflicts_with=%s) ===",
        next_feature_id, result.agent_cost, result.agent_steps, result.conflicts,
    )
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate one additional feature for an existing CooperBench task.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--task", required=True,
        help="Task path as repo_name/taskN (e.g. pallets_click_task/task2068)",
    )
    parser.add_argument(
        "--model", default="gemini/gemini-3-flash-preview",
        help="LLM model for generation agent (default: gemini/gemini-3-flash-preview)",
    )
    parser.add_argument(
        "--cost-limit", type=float, default=0.50,
        help="Max USD for generation agent (default: 0.50)",
    )
    parser.add_argument(
        "--step-limit", type=int, default=50,
        help="Max LLM calls for generation agent (default: 50)",
    )
    parser.add_argument(
        "--timeout", type=int, default=600,
        help="Sandbox timeout in seconds (default: 600)",
    )
    parser.add_argument(
        "--backend", default="docker", choices=["docker"],
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
    )

    args = parser.parse_args()

    app_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    for name in ("cooperdata", "__main__"):
        logging.getLogger(name).setLevel(app_level)
    for name in ("cooperdata.generation.expand.agent", "cooperdata.generation.resolve.agent",
                 "agent", "minisweagent", "minisweagent.environment"):
        logging.getLogger(name).setLevel(app_level)
    for name in ("LiteLLM", "litellm", "urllib3", "docker", "httpcore",
                 "httpx", "openai", "google", "grpc", "litellm_model"):
        logging.getLogger(name).setLevel(logging.WARNING)

    task_path = args.task.strip("/")
    parts = task_path.split("/")
    if len(parts) != 2 or not parts[1].startswith("task"):
        parser.error("--task must be repo_name/taskN, e.g. pallets_click_task/task2068")

    task_dir = Path(DEFAULT_DATASET_DIR) / parts[0] / parts[1]
    if not task_dir.exists():
        parser.error(f"Task directory not found: {task_dir}")

    result = expand_task(
        task_dir=task_dir,
        model_name=args.model,
        cost_limit=args.cost_limit,
        step_limit=args.step_limit,
        timeout=args.timeout,
    )

    out = result.to_dict()
    for key in ("feature_patch", "tests_patch", "feature_md"):
        val = out.get(key, "")
        if len(val) > 500:
            out[key] = val[:200] + f"\n... ({len(val)} bytes total) ...\n" + val[-200:]

    json.dump(out, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")

    sys.exit(0 if result.success else 1)


if __name__ == "__main__":
    main()
