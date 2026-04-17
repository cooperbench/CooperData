"""Language-specific ``runner.sh`` templates.

Usage contract (same across languages):

    runner.sh <test_patch>                  # noop: apply test patch only
    runner.sh <test_patch> <feature_patch>  # oracle: apply feature then tests

A runner:
  1. resets the repo to ``HEAD``, re-exports its language's PATH (mini-swe-agent
     invokes us via ``bash -lc`` which resets PATH through ``/etc/profile``),
  2. applies the feature patch (if given) then the test patch,
  3. runs tests in the language's native test runner with verbose output,
  4. cleans up on EXIT.

Runner kind is resolved from the SWE-smith profile in :mod:`cooperdata.utils`;
there is no hand-maintained ``repo_name -> language`` mapping here.
"""
from __future__ import annotations

import base64
import textwrap

from cooperdata.eval.container import exec_in_container
from cooperdata.utils import runner_type_for_repo


# ---------------------------------------------------------------------------
# Shared header (path restoration, trap, patch application)
# ---------------------------------------------------------------------------

def _header(path_exports: str) -> str:
    """Preamble common to every runner template.

    *path_exports* is language-specific ``export PATH=...`` lines pushed
    in so that commands like ``go``, ``cargo``, ``pnpm`` stay on PATH
    even when invoked through a login shell.
    """
    return textwrap.dedent(f"""\
        #!/bin/bash
        set -e

        # mini-swe-agent uses `bash -lc`; login shells reset PATH via /etc/profile.
        # Re-export the language-specific toolchain paths here.
        {path_exports.strip()}

        cleanup() {{
            cd /workspace/repo 2>/dev/null || true
            git reset --hard HEAD 2>/dev/null || true
            git clean -fdx 2>/dev/null || true
        }}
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
    """)


# ---------------------------------------------------------------------------
# Per-language runners
# ---------------------------------------------------------------------------

RUNNER_PYTHON = _header("""\
# conda handles PATH for us — activate the testbed env used by SWE-smith Python images
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed
""") + """
# Re-install the package editable so code changes are picked up
pip install -e . 2>/dev/null || true

# Auto-detect test files from the test patch
TEST_FILES=$(grep '^diff --git a/' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's|diff --git a/\\([^ ]*\\) b/.*|\\1|')
if [[ -z "$TEST_FILES" ]]; then
    echo "Warning: could not detect test files; falling back to tests/"
    TEST_FILES="tests/"
fi

echo "Running pytest: $TEST_FILES"
python -m pytest -v $TEST_FILES

echo "Test execution completed!"
"""


RUNNER_GO = _header("""\
export PATH="/usr/local/go/bin:/go/bin:$PATH"
""") + """
TEST_FUNCS=$(grep -oE '^\\+\\s*func\\s+(Test|Benchmark)[A-Za-z0-9_]+' "/patches/$TEST_PATCH" 2>/dev/null \\
    | grep -oE '(Test|Benchmark)[A-Za-z0-9_]+' | sort -u | tr '\\n' '|' | sed 's/|$//')

echo "Running Go tests..."
if [ -n "$TEST_FUNCS" ]; then
    echo "Running test functions: $TEST_FUNCS"
    timeout 300 go test -v -run "$TEST_FUNCS" ./...
else
    echo "No added Test/Benchmark functions detected; running full suite."
    timeout 300 go test -v ./...
fi

echo "Test execution completed!"
"""


RUNNER_JS = _header("""\
# npm/node are usually already on PATH in swesmith JS/TS images; this is
# belt-and-suspenders for the common node installation locations.
export PATH="/root/.nvm/versions/node/current/bin:/usr/local/bin:$PATH"
""") + """
# Restore node_modules from cache (git clean removes it)
if [ -d "/workspace/node_modules_cache" ]; then
    cp -r /workspace/node_modules_cache node_modules
fi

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


RUNNER_RUST = _header("""\
# Cover both the swesmith image convention (/usr/local/cargo/bin) and the
# rustup default (~/.cargo/bin).
export PATH="/usr/local/cargo/bin:/root/.cargo/bin:$PATH"
""") + """
TEST_NAMES=$(grep -oE '^\\+\\s*fn\\s+(test_|it_)[A-Za-z0-9_]+' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's/^+\\s*fn\\s*//' | sort -u | tr '\\n' '|' | sed 's/|$//')

echo "Running Rust tests..."
if [ -n "$TEST_NAMES" ]; then
    timeout 600 cargo test "$TEST_NAMES" -- --nocapture 2>&1
else
    timeout 600 cargo test -- --nocapture 2>&1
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
# Lookup helpers
# ---------------------------------------------------------------------------

def runner_type_for(repo_name: str) -> str:
    """Runner kind (``python``/``go``/``js``/``rust``) for a repo_name.

    Delegates to SWE-smith's profile registry; no hand-maintained mapping.
    """
    return runner_type_for_repo(repo_name=repo_name)


def runner_for(repo_name: str) -> str:
    """Runner.sh text suitable for a given repo_name."""
    return RUNNERS_BY_TYPE[runner_type_for(repo_name)]


def install_runner(container_id: str, repo_name: str) -> None:
    """Overwrite ``/usr/local/bin/runner.sh`` inside a live container.

    Useful during verification: the runner baked into an existing image
    might be an older version, so we overwrite with the current one from
    this module without rebuilding.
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
