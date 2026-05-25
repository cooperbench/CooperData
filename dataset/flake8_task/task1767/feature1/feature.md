**Title**: Change --select default to include all plugin codes

Currently, Flake8 defaults the `--select` option to a hardcoded list of error code prefixes: `E,F,W,C90`. This behavior is restrictive because codes from newly installed plugins are not reported unless the user explicitly adds their prefixes to `--select` or uses `--extend-select`.

Flake8 should be changed to select all codes from all installed plugins by default. The hardcoded default list should be removed from the configuration and the style guide initialization. When no explicit selection is provided by the user, the system should default to an empty selection list, which effectively allows all codes (including those registered by plugins) to be reported.

The help strings for the `--select` and `--extend-select` command-line options should be updated to reflect this. They should communicate that these options are usually unnecessary because the default behavior now encompasses all installed plugin codes.

**Files to modify**: src/flake8/defaults.py, src/flake8/main/options.py, src/flake8/style_guide.py