"""Go language support for CooperData."""
from cooperdata.eval.languages._common import build_runner

KEY = "go"
SWESMITH_PROFILE_CLASSES = ("GoProfile",)

# go test compiles on demand — nothing to install at stage 3
INSTALL_CMD_DEFAULT = ""

# Go convention: <file>_test.go
TEST_FILE_REGEX = r"_test\.go$"

RUNNER_SH = build_runner(
    path_exports="""
export PATH="/usr/local/go/bin:/go/bin:$PATH"
""",
    body="""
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
""",
)
