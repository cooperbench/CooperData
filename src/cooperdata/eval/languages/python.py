"""Python language support for CooperData.

SWE-smith Python images ship a conda env named ``testbed`` at
``/opt/miniconda3/envs/testbed`` with pytest + the repo's deps
pre-installed.  We activate it rather than fighting PATH.
"""
from cooperdata.eval.languages._common import build_runner

KEY = "python"
SWESMITH_PROFILE_CLASSES = ("PythonProfile",)

# stage-3 install: re-install the package editable so the agent's code is picked up
INSTALL_CMD_DEFAULT = 'pip install -e . 2>/dev/null || true'

# Matches pytest conventions: files like test_foo.py, dir tests/, /test/ subdir
TEST_FILE_REGEX = r"_test\.py$|^test_|/test_"

RUNNER_SH = build_runner(
    path_exports="""
# conda activate handles PATH for us — it prepends testbed/bin.
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed
""",
    body="""
# Re-install package (editable) so code changes are picked up
pip install -e . 2>/dev/null || true

# Auto-detect test files from the test patch
TEST_FILES=$(grep '^diff --git a/' "/patches/$TEST_PATCH" 2>/dev/null \\
    | sed 's|diff --git a/\\([^ ]*\\) b/.*|\\1|')
if [[ -z "$TEST_FILES" ]]; then
    echo "Warning: could not detect test files; falling back to tests/"
    TEST_FILES="tests/"
fi

echo "Running pytest: $TEST_FILES"
python -m pytest -v $TEST_FILES

echo "Test execution completed!"
""",
)
