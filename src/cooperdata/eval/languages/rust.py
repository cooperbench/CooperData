"""Rust language support for CooperData."""
from cooperdata.eval.languages._common import build_runner

KEY = "rust"
SWESMITH_PROFILE_CLASSES = ("RustProfile",)

# cargo test builds on demand — nothing to install at stage 3
INSTALL_CMD_DEFAULT = ""

# Rust test convention: integration tests under tests/ or files named
# <mod>_test.rs (less common but seen in the wild).
TEST_FILE_REGEX = r"_test\.rs$"

RUNNER_SH = build_runner(
    path_exports="""
# Cover swesmith's (/usr/local/cargo/bin) and rustup's default (~/.cargo/bin) paths
export PATH="/usr/local/cargo/bin:/root/.cargo/bin:$PATH"
""",
    body="""
TEST_NAMES=$(grep -oE '^\\+\\s*fn\\s+(test_|it_)[A-Za-z0-9_]+' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's/^+\\s*fn\\s*//' | sort -u | tr '\\n' '|' | sed 's/|$//')

echo "Running Rust tests..."
if [ -n "$TEST_NAMES" ]; then
    timeout 600 cargo test "$TEST_NAMES" -- --nocapture 2>&1
else
    timeout 600 cargo test -- --nocapture 2>&1
fi

echo "Test execution completed!"
""",
)
