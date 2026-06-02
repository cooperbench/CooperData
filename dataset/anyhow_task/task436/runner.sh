#!/bin/bash
set -e

# anyhow is a Rust crate. Toolchain at /usr/local/cargo/bin is set in PATH
# via the Dockerfile ENV but a few cooperbench code paths invoke this
# script through `bash -lc`, which sources /etc/profile and resets PATH.
# Restore the cargo bin so `cargo` / `rustc` resolve in either case.
export PATH="/usr/local/cargo/bin:$PATH"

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

# Optional feature patch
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

# Test patch
echo "Applying test patch: $TEST_PATCH"
if [[ -f "/patches/$TEST_PATCH" ]]; then
    git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \
        || git apply --3way "/patches/$TEST_PATCH"
else
    echo "Error: Test patch not found at /patches/$TEST_PATCH"
    exit 1
fi

# Detect new test functions from the test patch — Rust tests are
# `#[test] fn test_name()`. Filter so we only run added tests, mirroring
# the cobra runner's scoping behaviour for Go.
TEST_FUNCS=()
NEW_FUNCS=$(grep -oE '^\+[[:space:]]*fn[[:space:]]+(test[a-zA-Z0-9_]*)' "/patches/$TEST_PATCH" 2>/dev/null \
    | sed -E 's/^\+[[:space:]]*fn[[:space:]]+//' | sort -u || true)
for func in $NEW_FUNCS; do
    TEST_FUNCS+=("$func")
done

if [ ${#TEST_FUNCS[@]} -gt 0 ]; then
    echo "Running cargo tests scoped to: ${TEST_FUNCS[*]}"
    # cargo test treats positional args as a substring filter on test names.
    timeout 300 cargo test --tests --no-fail-fast -- "${TEST_FUNCS[@]}"
else
    echo "No new test functions detected; running full test suite."
    timeout 300 cargo test --tests --no-fail-fast
fi

echo "Test execution completed!"
