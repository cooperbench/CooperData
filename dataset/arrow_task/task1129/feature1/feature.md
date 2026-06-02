**Title**: Upgrade mypy and refine type annotations and configuration

The project should upgrade its `mypy` version to `v0.982` in `.pre-commit-config.yaml`. To support better debugging and type maintenance, the `mypy` configuration in `setup.cfg` should be updated to enable `show_error_codes` and `pretty` output.

In `arrow/locales.py`, the `BengaliLocale._ordinal_number` method currently returns `None` for inputs that do not match its specific case logic (such as negative numbers). This is inconsistent with the `str` return type hint and the behavior of other locales. It should be changed to return an empty string `""` for unhandled cases.

Existing `# type: ignore` comments in `arrow/arrow.py`, `arrow/parser.py`, and other files should be updated to include specific error codes (e.g., `# type: ignore[misc]` or `# type: ignore[assignment]`). This ensures that only the intended type errors are suppressed and prevents the accidental masking of new issues introduced by the `mypy` upgrade.

**Files to modify**: .pre-commit-config.yaml, arrow/arrow.py, arrow/locales.py, arrow/parser.py, setup.cfg