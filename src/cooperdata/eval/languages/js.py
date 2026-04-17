"""JavaScript + TypeScript language support."""
KEY = "js"
SWESMITH_PROFILE_CLASSES = ("JavaScriptProfile", "TypeScriptProfile")

TEST_FILE_REGEX = r"\.(test|spec)\.(js|jsx|ts|tsx)$|_test\.(js|ts)$"

ENV_SETUP = r"""
export PATH="/root/.nvm/versions/node/current/bin:/usr/local/bin:$PATH"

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
