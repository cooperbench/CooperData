Two things to add in `arrow/formatter.py`, plus a constant export in `arrow/__init__.py`:

- Add `FORMAT_QUARTERLY: Final[str] = "YYYY-[Q]Q"` alongside the other format constants in `formatter.py`, then import and export it in `__init__.py` just like `FORMAT_W3C`.
- Extend `_FORMAT_RE` so it optionally matches an `!t` prefix before any existing token — wrap the existing token alternatives in a group and prepend `(!t)?`.
- In the `format` method, replace the bare lambda with a helper that checks whether the matched token starts with `!t`; if so, strip the prefix, call `_format_token`, and apply `.capitalize()` to the result.
- Add a `Q` branch in `_format_token` (after the `a`/`A` meridian block and before the `W` block) that returns `str((dt.month - 1) // 3 + 1)`.

The `!t` modifier must use Python's `.capitalize()` (first char upper, rest lowered), not `.title()`. Quarter values must be `"1"`–`"4"` as plain strings. `FORMAT_QUARTERLY` must produce output like `"2023-Q2"` — the literal `Q` in brackets is already escaped, so `Q` outside brackets is the token.

Files: `arrow/formatter.py`, `arrow/__init__.py`
