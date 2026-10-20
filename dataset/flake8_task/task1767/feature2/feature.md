**Title**: Add --minimal flag to report only Pyflakes errors

Flake8 currently determines which codes to report based on a combination of default selects, user-provided `--select`/`--ignore` flags, and plugin-specific defaults. There is no simple way to toggle a "minimal" mode that only focuses on functional errors from Pyflakes.

A new `--minimal` boolean option should be introduced. When this flag is enabled, Flake8 should exclusively report Pyflakes (`F`) errors. This flag should override all other selection-related configuration:
- Only codes starting with `F` are selected.
- Any other codes (e.g., `E`, `W`) are ignored, regardless of whether they appear in `--select` or `--extend-select`.
- Any existing ignores (e.g., `--ignore`, `--extend-ignore`) are bypassed for `F` codes.
- `F` codes count as *explicitly* selected and as not ignored at all: for any code starting with `F`, `DecisionEngine.was_selected(code)` returns `Selected.Explicitly` and `DecisionEngine.was_ignored(code)` returns `Selected.Implicitly`, whatever `--select`/`--ignore`/`--extend-select`/`--extend-ignore` contain.

The option should be available via the command line and supported in configuration files. It is off unless it is passed (so the parsed options expose `minimal` as `False` when the flag is absent), and when it is off the existing selection behaviour is unchanged.

```bash
# Only Pyflakes errors are reported
flake8 --minimal path/to/code.py

# --minimal takes precedence over other flags
flake8 --minimal --select=E111 path/to/code.py  # Still only reports F codes
```

**Files to modify**: src/flake8/main/options.py, src/flake8/style_guide.py