**Title**: Add --priority option to override selection and ignore rules

Currently, Flake8 determines whether to report a violation based on a combination of `--select` and `--ignore` (and their extended variants). If a code is ignored or not selected, it is suppressed. There is no mechanism to "force" specific codes to be reported if they fall under a broader ignored category or are excluded from the selection set.

A new `--priority` option should be added to allow specific error codes to always be reported.

- The option should accept a comma-separated list of error codes.
- It should be available as a CLI flag (`--priority`) and be parseable from Flake8 configuration files.
- It should take precedence over all other filtering logic: if a violation code starts with any string provided in `--priority`, that violation must be reported, even if it is explicitly ignored via `--ignore` or excluded by `--select`.
- The precedence is decided by the decision engine itself: for any code starting with one of the priority prefixes, `flake8.style_guide.DecisionEngine.decision_for(code)` returns `Decision.Selected`, whatever `--select`/`--ignore`/`--extend-select`/`--extend-ignore` contain.
- If a violation code does not match the priority list, the standard selection and ignore logic applies.
- The option defaults to no priority codes: the value `None`, an empty list, or an options namespace that carries no `priority` attribute at all must all behave exactly as if no priority codes were given, leaving the existing selection and ignore behaviour unchanged.

Example behavior:
```bash
# Report E111 even though all E errors are ignored
flake8 --ignore E --priority E111

# Report all E1 errors even if E12 is ignored and only F is selected
flake8 --select F --ignore E12 --priority E1
```

**Files to modify**: src/flake8/main/options.py, src/flake8/style_guide.py