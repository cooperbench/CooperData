**Title**: Upgrade mypy and refine type annotations and configuration

The project should upgrade its `mypy` version to `v0.982` in `.pre-commit-config.yaml`: the `rev` of the `https://github.com/pre-commit/mirrors-mypy` hook should select `v0.982` (the quoting style of the value is not prescribed). To support better debugging and type maintenance, the `mypy` configuration in `setup.cfg` should be updated to enable `show_error_codes` and `pretty` output, i.e. both options should be set to `True` in the `[mypy]` section.

In `arrow/locales.py`, the `BengaliLocale._ordinal_number` method currently returns `None` for inputs that do not match its specific case logic (such as negative numbers). This is inconsistent with the `str` return type hint and the behavior of other locales. It should be changed to return an empty string `""` for unhandled cases.

Existing bare `# type: ignore` comments in the `arrow` package (they occur in `arrow/arrow.py` and `arrow/parser.py`) should be updated to include specific error codes, so that afterwards no bare `# type: ignore` comment remains anywhere in the package. The particular code attached at each site is not prescribed — any bracketed code (e.g., `# type: ignore[misc]` or `# type: ignore[assignment]`) that suppresses the error reported there is acceptable. This ensures that only the intended type errors are suppressed and prevents the accidental masking of new issues introduced by the `mypy` upgrade.

**Files to modify**: .pre-commit-config.yaml, arrow/arrow.py, arrow/locales.py, arrow/parser.py, setup.cfg