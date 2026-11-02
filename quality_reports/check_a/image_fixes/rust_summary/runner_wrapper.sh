#!/bin/bash
# Class 2 fix: `cargo test` prints one "test result:" line per test binary, and most binaries
# filter every test out ("0 passed"). CooperBench's parser takes the FIRST "N passed" in the
# output, so a passing run scored 0 passed -> fail. Run the original runner, then print one
# aggregated line BEFORE its output so the first match is the true total.
out=$(bash /usr/local/bin/runner.inner.sh "$@" 2>&1)
rc=$?
passed=0; failed=0
while read -r p f; do passed=$((passed + p)); failed=$((failed + f)); done < <(
    printf '%s\n' "$out" | sed -nE 's/^test result: [A-Za-z]+\. ([0-9]+) passed; ([0-9]+) failed.*/\1 \2/p')
echo "cooperbench cargo summary: test result: $passed passed; $failed failed"
printf '%s\n' "$out"
if [ "$rc" -eq 0 ] && [ "$passed" -eq 0 ]; then
    echo "cooperbench cargo summary: no tests ran"
    exit 1
fi
exit $rc
