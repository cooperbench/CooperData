#!/bin/bash
set -e

# Activate the conda env used by SWE-smith Python images.
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed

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

# Re-install in case the patch touches package files.
pip install -e . 2>/dev/null || true

# Restrict pytest to the files added/modified by the test patch so we
# don't run the whole suite (which may have flakes unrelated to the
# agent's feature).
TEST_FILES=$(grep '^+++ b/' "/patches/$TEST_PATCH" 2>/dev/null \
    | sed 's|^+++ b/||' | grep -v '^/dev/null$' | tr '\n' ' ')
if [[ -z "$TEST_FILES" ]]; then
    echo "Warning: Could not detect test files from patch; running tests/"
    TEST_FILES="tests/"
fi

echo "Running pytest on: $TEST_FILES"
# Detect optional pytest plugins so we don't pass flags that aren't recognized.
PYTEST_EXTRA=""
if python -c "import pytest_cov" 2>/dev/null; then
    PYTEST_EXTRA="$PYTEST_EXTRA --no-cov"
fi
timeout 300 python -m pytest --disable-warnings --color=no --tb=short --verbose $PYTEST_EXTRA $TEST_FILES

echo "Test execution completed!"
