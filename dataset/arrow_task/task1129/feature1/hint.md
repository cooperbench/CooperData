Five small changes across five files:

- `.pre-commit-config.yaml`: bump the mypy mirror revision from `v0.950` to `v0.982` (no quotes around the new value).
- `setup.cfg`: add `show_error_codes = True` and `pretty = True` under the `[mypy]` section, before the existing `allow_any_*` options.
- `arrow/locales.py` — `BengaliLocale._ordinal_number`: add `return ""` as the fallback at the end of the method; right now the function falls off without returning anything, which violates its `str` return type. `_ordinal_number(-1)` must return `""`, not `None`.
- `arrow/arrow.py`: two bare `# type: ignore` comments need error codes — change them to `# type: ignore[misc]` (two occurrences) and one to `# type: ignore[assignment]`.
- `arrow/parser.py`: three bare `# type: ignore` comments need error codes: `# type: ignore[assignment]`, `# type: ignore[arg-type]`, and `# type: ignore[typeddict-item]` — match each to the comment that is nearest to the relevant operation.

Files: `.pre-commit-config.yaml`, `arrow/arrow.py`, `arrow/locales.py`, `arrow/parser.py`, `setup.cfg`
