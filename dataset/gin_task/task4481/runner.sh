#!/bin/bash
# CooperData runner.sh — applies patches then runs the repo-specific test
# command baked at /etc/cooperdata/test_cmd.  Language-specific env setup
# (PATH exports, conda activation) lives in /etc/cooperdata/env.sh.
set -e

# Load language env (sets PATH / activates conda / etc).  mini-swe-agent
# invokes us via ``bash -lc`` which resets PATH through /etc/profile, so
# this is required even when the base image has PATH via ENV.
if [ -f /etc/cooperdata/env.sh ]; then
    # shellcheck source=/dev/null
    source /etc/cooperdata/env.sh
fi

cleanup() {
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

if [[ -n "$FEATURE_PATCH" ]]; then
    echo "Applying feature patch: $FEATURE_PATCH"
    if [[ -f "/patches/$FEATURE_PATCH" ]]; then
        git apply --ignore-whitespace --ignore-space-change "/patches/$FEATURE_PATCH" \
            || git apply --3way "/patches/$FEATURE_PATCH"
    else
        echo "Error: Feature patch not found at /patches/$FEATURE_PATCH"
        exit 1
    fi
fi

echo "Applying test patch: $TEST_PATCH"
if [[ -f "/patches/$TEST_PATCH" ]]; then
    git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \
        || git apply --3way "/patches/$TEST_PATCH"
else
    echo "Error: Test patch not found at /patches/$TEST_PATCH"
    exit 1
fi

if [ ! -f /etc/cooperdata/test_cmd ]; then
    echo "Error: /etc/cooperdata/test_cmd missing — image was not built by 'convert_swesmith base'."
    exit 1
fi
TEST_CMD=$(cat /etc/cooperdata/test_cmd)

# Language-specific runtime prep, defined by env.sh (e.g. JS: `npm install`
# to restore node_modules wiped by `git clean -fdx` above). Runs AFTER
# patches so package.json edits in the patch are honoured; runs BEFORE
# __scoped_test_cmd so any newly-installed test files exist on disk.
if declare -F __prepare_runtime >/dev/null 2>&1; then
    __prepare_runtime
fi

# If env.sh defined a language-specific __scoped_test_cmd, use it to
# scope the test run to only the tests added by this patch.  This is
# critical because many swesmith-tracked repos have pre-existing flaky
# tests in their main branch — running the full suite would fail on
# noise unrelated to the agent's feature.
if declare -F __scoped_test_cmd >/dev/null 2>&1; then
    TEST_CMD=$(__scoped_test_cmd "$TEST_CMD" "$TEST_PATCH")
fi

echo "+ $TEST_CMD"
# Clear positional args so commands inside TEST_CMD (notably Python's
# `source .../activate`) don't receive the runner's $1/$2.
set --
eval "$TEST_CMD"

echo "Test execution completed!"
