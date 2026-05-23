
# Activate conda testbed so pytest + the repo's deps resolve correctly.
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate testbed

# __scoped_test_cmd scopes the baked test_cmd to the files added by the
# test patch so we don't rerun the entire suite on every iteration.
# pytest accepts file paths as trailing args; we just append them.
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
