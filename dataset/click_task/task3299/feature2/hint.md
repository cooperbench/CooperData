All changes are in the `make_metavar`/help-record block of `Option` in `src/click/core.py` — specifically in the section that builds `default_string` inside `get_help_record`.

- Extend the `show_default` type annotation in `__init__` to accept `t.Callable[[t.Any], str | None]` alongside `bool | str | None`.
- In the `default_string` assembly block, add a branch for `callable(show_default) and not isinstance(show_default, type)` before the `isinstance(default_value, (list, tuple))` check. Call it with `default_value`; if it returns `None`, the default should be omitted from the help text (leave `default_string` falsy/empty or skip).
- For empty list/tuple defaults (when `show_default=True`), produce `"[]"` or `"()"` rather than joining an empty sequence.
- The existing `elif default_value == ""` guard only catches empty strings — broaden it so any `str` default uses `str(default_value)` normally, while an empty string specifically maps to `'""'`. This also covers non-empty string defaults that previously fell through to the bare `str()` branch.
- Empty dicts (`{}`) are not a `list` or `tuple`, so they'll fall to the final `str(default_value)` branch — `str({})` already gives `"{}"`, so no special case is needed there.

File: `src/click/core.py`
