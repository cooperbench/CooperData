#!/bin/bash
set -e

# Activate the conda environment used by SWE-smith images
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed

cleanup() {{
    echo "Cleaning up repository..."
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

# Apply feature patch if provided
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

# Apply test patch
echo "Applying test patch: $TEST_PATCH"
if [[ -f "/patches/$TEST_PATCH" ]]; then
    git apply --ignore-whitespace --ignore-space-change "/patches/$TEST_PATCH" \
        || git apply --3way "/patches/$TEST_PATCH"
else
    echo "Error: Test patch not found at /patches/$TEST_PATCH"
    exit 1
fi

# Re-install package so code changes are picked up
pip install -e . 2>/dev/null || true

# Auto-detect test files from the test patch
TEST_FILES=$(grep '^diff --git a/' "/patches/$TEST_PATCH" 2>/dev/null \
    | sed 's|diff --git a/\([^ ]*\) b/.*|\1|')
if [[ -z "$TEST_FILES" ]]; then
    echo "Warning: Could not detect test files from patch, running tests/"
    TEST_FILES="tests/"
fi

echo "Running tests: $TEST_FILES"
python -m pytest $TEST_FILES -x -v

echo "Test execution completed!"
