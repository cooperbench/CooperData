"""JavaScript + TypeScript language support for CooperData.

Both languages share a runner: the SWE-smith images for TypeScript repos
install ``npm`` / ``pnpm`` the same way JS ones do, and test-tool discovery
is identical (pnpm → yarn → npm).
"""
from cooperdata.eval.languages._common import build_runner

KEY = "js"
SWESMITH_PROFILE_CLASSES = ("JavaScriptProfile", "TypeScriptProfile")

# `npm install` is performed by the SWE-smith image build; nothing to redo here
INSTALL_CMD_DEFAULT = ""

# Matches common JS/TS test-file conventions: *.test.ts / *.spec.tsx / foo_test.js
TEST_FILE_REGEX = r"\.(test|spec)\.(js|jsx|ts|tsx)$|_test\.(js|ts)$"

RUNNER_SH = build_runner(
    path_exports="""
# npm/node are usually already on PATH in swesmith JS/TS images; this is
# belt-and-suspenders for common installs.
export PATH="/root/.nvm/versions/node/current/bin:/usr/local/bin:$PATH"
""",
    body="""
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
""",
)
