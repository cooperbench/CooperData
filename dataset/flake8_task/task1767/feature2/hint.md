Two places to touch. First, in `register_default_options` in `options.py`, add a new `--minimal` option using the existing `add_option` pattern: `action="store_true"`, `default=False`, and crucially `parse_from_config=True` so it works in config files.

Second, in `DecisionEngine.__init__` in `style_guide.py`, add an early branch that checks `getattr(options, "minimal", False)`. When true, bypass all the `_explicitly_chosen` / `_select_ignore` calls and hard-wire the four attributes directly: `selected_explicitly = ("F",)`, `ignored_explicitly = ()`, `selected = ("F",)`, `ignored = ()`. The else branch is the existing code, unchanged.

Key behavioral requirements: when `minimal=True`, any `F`-prefixed code must resolve to `Selected.Explicitly` (i.e. `was_selected` returns `Selected.Explicitly`), and non-F codes (E, W, etc.) must be ignored regardless of what `--select`, `--ignore`, `--extend-select`, or `--extend-ignore` say.

Files: `src/flake8/main/options.py`, `src/flake8/style_guide.py`
