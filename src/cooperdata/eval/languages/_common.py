"""Shared pieces used to build every language-specific runner.sh."""
from __future__ import annotations

import textwrap


def build_runner(path_exports: str, body: str) -> str:
    """Assemble a runner.sh from a PATH-export block and a test-execution body.

    The common preamble:
      1. Re-exports the language's toolchain paths (needed because
         mini-swe-agent invokes us through ``bash -lc`` which resets PATH
         via ``/etc/profile``).
      2. Installs an EXIT trap that resets + cleans the repo.
      3. Applies the feature patch (optional) then the test patch.
    """
    return textwrap.dedent(f"""\
        #!/bin/bash
        set -e

        # mini-swe-agent uses `bash -lc`; login shells reset PATH via /etc/profile.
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
    """) + body
