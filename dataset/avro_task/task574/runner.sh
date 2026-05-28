#!/bin/bash
set -e

# hamba/avro is a Go module. Go toolchain at /usr/local/go/bin is set in
# PATH via the Dockerfile ENV, but cooperbench occasionally invokes this
# script through `bash -lc`, which sources /etc/profile and resets PATH.
# Restore the Go bin so `go` resolves in either case.
export PATH="/go/bin:/usr/local/go/bin:$PATH"

cleanup() {
    if git rev-parse --is-inside-work-tree > /dev/null 2>&1; then
        git reset --hard HEAD || true
        git clean -fdx || true
    fi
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

# Apply test patch
echo "Applying test patch: $TEST_PATCH"
if [[ -f "/patches/$TEST_PATCH" ]]; then
    git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \
        || git apply --3way "/patches/$TEST_PATCH"
else
    echo "Error: Test patch not found at /patches/$TEST_PATCH"
    exit 1
fi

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

# Detect new test functions from the patch — Go tests are
# `func TestName(t *testing.T)`. Scope the run to just those, mirroring
# the cobra runner.
NEW_FUNCS=$(grep -oE '^\+[[:space:]]*func[[:space:]]+(Test[a-zA-Z0-9_]+)' "/patches/$TEST_PATCH" 2>/dev/null \
    | sed -E 's/^\+[[:space:]]*func[[:space:]]+//' | sort -u || true)

TEST_PATTERN=""
if [ -n "$NEW_FUNCS" ]; then
    TEST_PATTERN=$(echo "$NEW_FUNCS" | tr '\n' '|' | sed 's/|$//')
    echo "Found test functions to run: $TEST_PATTERN"
fi

if [ -n "$TEST_PATTERN" ]; then
    timeout 300 go test -run "$TEST_PATTERN" ./...
else
    timeout 300 go test ./...
fi

echo "Test execution completed!"
