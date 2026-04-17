"""Go language support."""
KEY = "go"
SWESMITH_PROFILE_CLASSES = ("GoProfile",)

TEST_FILE_REGEX = r"_test\.go$"

ENV_SETUP = r"""
export PATH="/usr/local/go/bin:/go/bin:$PATH"

# Go test scoping: parse added Test/Benchmark funcs from the patch and
# inject a `-run 'TestA|TestB'` after `go test`.  Keeps the rest of the
# baked test_cmd intact (package globs, flags, etc.).
__scoped_test_cmd() {
    local test_cmd="$1" test_patch="$2"
    local funcs=$(grep -oE '^\+\s*func\s+(Test|Benchmark)[A-Za-z0-9_]+' "/patches/$test_patch" 2>/dev/null \
        | grep -oE '(Test|Benchmark)[A-Za-z0-9_]+' | sort -u | tr '\n' '|' | sed 's/|$//')
    if [ -n "$funcs" ]; then
        echo "$test_cmd" | sed "s|go test|go test -run '^($funcs)\$'|"
    else
        echo "$test_cmd"
    fi
}
"""
