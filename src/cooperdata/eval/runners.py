"""Language-specific ``runner.sh`` templates.

One source of truth for every shell runner we use.  Consumed by:

  * ``generation.ingest.convert_swesmith`` — injects a runner into the
    per-repo SWE-smith base image at build time.
  * ``eval.verify`` — overrides the baked-in runner with a verbose version
    at verification time so we get per-test PASS/FAIL output.

Both the "standard" and "verbose" runners share the same semantics:

    runner.sh <test_patch>                  → noop: apply only test patch, run tests
    runner.sh <test_patch> <feature_patch>  → oracle: apply feature then tests

The verbose variants add framework-specific flags (``-v`` for ``go test``,
``-v`` for ``pytest``, ``--reporter=verbose`` for ``pnpm test``) so each
test case is reported individually.
"""
from __future__ import annotations

import base64
import textwrap

from cooperdata.eval.container import exec_in_container


# ---------------------------------------------------------------------------
# Standard runners — baked into SWE-smith base images
# ---------------------------------------------------------------------------

_COMMON_HEADER = """\
#!/bin/bash
set -e

cleanup() {
    echo "Cleaning up repository..."
    cd /workspace/repo 2>/dev/null || true
    git reset --hard HEAD 2>/dev/null || true
    git clean -fdx 2>/dev/null || true
}
trap cleanup EXIT INT TERM

TEST_PATCH="$1"
FEATURE_PATCH="$2"

if [[ -z "$TEST_PATCH" ]]; then
    echo "Usage: runner.sh <test_patch> [feature_patch]"
    exit 1
fi

cd /workspace/repo
git reset --hard HEAD
git clean -fdx
"""


_PATCH_APPLY_BLOCK = """\
if [[ -n "$FEATURE_PATCH" ]]; then
    echo "Applying feature patch: $FEATURE_PATCH"
    if [[ -f "/patches/$FEATURE_PATCH" ]]; then
        git apply --ignore-whitespace --ignore-space-change "/patches/$FEATURE_PATCH" \\
            || git apply --3way "/patches/$FEATURE_PATCH"
    else
        echo "Error: Feature patch not found at /patches/$FEATURE_PATCH"
        exit 1
    fi
fi

echo "Applying test patch: $TEST_PATCH"
if [[ -f "/patches/$TEST_PATCH" ]]; then
    git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \\
        || git apply --3way "/patches/$TEST_PATCH"
else
    echo "Error: Test patch not found at /patches/$TEST_PATCH"
    exit 1
fi
"""


RUNNER_PYTHON = textwrap.dedent("""\
    #!/bin/bash
    set -e
    source /opt/miniconda3/etc/profile.d/conda.sh
    conda activate testbed
""") + _COMMON_HEADER.removeprefix("#!/bin/bash\nset -e\n\n") + _PATCH_APPLY_BLOCK + """\

# Re-install package (editable) so any code changes are picked up
pip install -e . 2>/dev/null || true

# Auto-detect test files from the test patch
TEST_FILES=$(grep '^diff --git a/' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's|diff --git a/\\([^ ]*\\) b/.*|\\1|')
if [[ -z "$TEST_FILES" ]]; then
    echo "Warning: Could not detect test files from patch, running tests/"
    TEST_FILES="tests/"
fi

echo "Running tests: $TEST_FILES"
python -m pytest -v $TEST_FILES

echo "Test execution completed!"
"""


RUNNER_GO = _COMMON_HEADER + _PATCH_APPLY_BLOCK + """\

# Extract test function names from ADDED lines of the patch (both Test and Benchmark)
TEST_FUNCS=$(grep -oE '^\\+\\s*func\\s+(Test|Benchmark)[A-Za-z0-9_]+' "/patches/$TEST_PATCH" 2>/dev/null \\
    | grep -oE '(Test|Benchmark)[A-Za-z0-9_]+' | sort -u | tr '\\n' '|' | sed 's/|$//')

echo "Running Go tests..."
if [ -n "$TEST_FUNCS" ]; then
    echo "Running test functions: $TEST_FUNCS"
    timeout 300 go test -v -run "$TEST_FUNCS" ./...
else
    echo "No added test functions detected; running full suite (verbose)"
    timeout 300 go test -v ./...
fi

echo "Test execution completed!"
"""


RUNNER_JS = _COMMON_HEADER + """\

# Restore node_modules from cache (git clean removes it)
if [ -d "/workspace/node_modules_cache" ]; then
    cp -r /workspace/node_modules_cache node_modules
fi

""" + _PATCH_APPLY_BLOCK + """\

# Auto-detect test files from the test patch
TEST_FILES=$(grep '^+++ b/' "/patches/$TEST_PATCH" 2>/dev/null | sed 's|+++ b/||' | tr '\\n' ' ')

echo "Running JS/TS tests..."
if command -v pnpm &>/dev/null; then
    pnpm test --reporter=verbose $TEST_FILES 2>&1 || pnpm test 2>&1
elif command -v yarn &>/dev/null; then
    yarn test $TEST_FILES 2>&1 || yarn test 2>&1
else
    npm test $TEST_FILES 2>&1 || npm test 2>&1
fi

echo "Test execution completed!"
"""


RUNNER_RUST = _COMMON_HEADER + _PATCH_APPLY_BLOCK + """\

# Extract test names from the patch (including #[tokio::test] and plain #[test])
TEST_NAMES=$(grep -oE '^\\+\\s*fn\\s+(test_|it_)[A-Za-z0-9_]+' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's/^+\\s*fn\\s*//' | sort -u | tr '\\n' '|' | sed 's/|$//')

echo "Running Rust tests..."
if [ -n "$TEST_NAMES" ]; then
    timeout 600 cargo test "$TEST_NAMES" 2>&1
else
    timeout 600 cargo test 2>&1
fi

echo "Test execution completed!"
"""


RUNNERS_BY_TYPE: dict[str, str] = {
    "python": RUNNER_PYTHON,
    "go":     RUNNER_GO,
    "js":     RUNNER_JS,
    "rust":   RUNNER_RUST,
}


# ---------------------------------------------------------------------------
# Per-repo language classification
# ---------------------------------------------------------------------------

_GO_REPOS = {"gin_task", "cobra_task", "echo_task"}
_JS_REPOS = {"express_task", "axios_task", "marked_task"}
_RUST_REPOS: set[str] = set()


def runner_type_for(repo_name: str) -> str:
    """Return the runner kind (``python``/``go``/``js``/``rust``) for a repo."""
    if repo_name in _GO_REPOS:
        return "go"
    if repo_name in _JS_REPOS:
        return "js"
    if repo_name in _RUST_REPOS:
        return "rust"
    return "python"


def runner_for(repo_name: str) -> str:
    """Return the runner.sh text suitable for a given repo."""
    return RUNNERS_BY_TYPE[runner_type_for(repo_name)]


# ---------------------------------------------------------------------------
# Container-time installation (verify flow)
# ---------------------------------------------------------------------------

def install_runner(container_id: str, repo_name: str) -> None:
    """Overwrite ``/usr/local/bin/runner.sh`` inside a fresh container.

    The existing image may have an older, non-verbose runner baked in.  For
    verification we want the current (verbose) version from this module,
    without needing to rebuild every task image.
    """
    runner = runner_for(repo_name)
    encoded = base64.b64encode(runner.encode()).decode()
    r = exec_in_container(
        container_id,
        f"echo '{encoded}' | base64 -d > /usr/local/bin/runner.sh "
        f"&& chmod +x /usr/local/bin/runner.sh",
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"install_runner failed: {r.stderr[:200]}")


__all__ = [
    "RUNNER_PYTHON", "RUNNER_GO", "RUNNER_JS", "RUNNER_RUST",
    "RUNNERS_BY_TYPE",
    "runner_type_for", "runner_for", "install_runner",
]
