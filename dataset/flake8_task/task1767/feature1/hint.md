Three small changes across three files. In `defaults.py`, remove the `SELECT = ("E", "F", "W", "C90")` constant entirely. In `style_guide.py`, the `StyleGuide.__init__` call to `_select_ignore` passes `default=defaults.SELECT` — change that to `default=()`. In `main/options.py`, update the help strings for both `--select` and `--extend-select` to say they are usually unnecessary because the default now includes all installed plugin codes.

One non-obvious requirement: `extended_default_select` in tests is set to `["C90", "F", "E", "W"]` — this means the built-in codes are shifted to `extended_default_select` rather than the `SELECT` default, so the `default=()` change is what lets plugins through while `extended_default_select` still carries the old built-ins. Don't remove or change how `extended_default_select` is wired; only the `default` argument and the `SELECT` constant change.

Files: `src/flake8/defaults.py`, `src/flake8/style_guide.py`, `src/flake8/main/options.py`
