Two places in `src/click/core.py` need touching. First, add `show_default_format: str | None = None` to both `Context.__init__` and `Option.__init__`, store it as `self.show_default_format`, and in `Context.__init__` inherit it from the parent context (mirror the existing `show_default` parent-inheritance pattern just above where `self.show_default` is assigned).

Second, in `Option.make_metavar`/help-formatting logic, replace the hardcoded `_("default: {default}").format(...)` line with a three-step resolution: option's own `show_default_format` → context's `show_default_format` → fallback to `_("default: {default}")`, then call `.format(default=...)` on whichever wins.

Third, the guard `elif default_value == "":` that forces the display to `'""'` must only apply when `self.show_default_format is None` — otherwise a custom format should be used even when the default is an empty string.

Files: `src/click/core.py`
