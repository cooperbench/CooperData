"""JavaScript + TypeScript language support."""
KEY = "js"
SWESMITH_PROFILE_CLASSES = ("JavaScriptProfile", "TypeScriptProfile")

TEST_FILE_REGEX = r"\.(test|spec)\.(js|jsx|ts|tsx)$|_test\.(js|ts)$"

ENV_SETUP = r"""
export PATH="/root/.nvm/versions/node/current/bin:/usr/local/bin:$PATH"

# Restore node_modules wiped by runner.sh's `git clean -fdx`. Runs after
# patches so any package.json/lockfile change in the patch is honoured.
# Prefer `npm ci` (deterministic, refuses on lockfile drift) but fall
# back to `npm install` when a patch updates package.json without
# touching package-lock.json.
__prepare_runtime() {
    if [ -f package.json ]; then
        echo "[runner.sh] Installing JS deps …"
        if [ -f package-lock.json ]; then
            npm ci --no-audit --no-fund --silent 2>&1 | tail -20 \
                || npm install --no-audit --no-fund --silent --legacy-peer-deps 2>&1 | tail -20
        else
            npm install --no-audit --no-fund --silent --legacy-peer-deps 2>&1 | tail -20
        fi
    fi
}

# JS scoping is trickier: mocha accepts file paths, jest/vitest accept
# globs, but --grep is nearly universal for name filtering.  Play safe:
# append added test file paths; most runners treat them as file selectors.
__scoped_test_cmd() {
    local test_cmd="$1" test_patch="$2"
    local files=$(grep '^+++ b/' "/patches/$test_patch" 2>/dev/null \
        | sed 's|^+++ b/||' | tr '\n' ' ')
    if [ -n "$files" ]; then
        echo "$test_cmd $files"
    else
        echo "$test_cmd"
    fi
}
"""
