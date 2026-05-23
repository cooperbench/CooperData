**Title**: Update CI linting toolchain and fix resulting style violations

The CI linting task currently fails due to incompatibilities with newer versions of `flake8` plugins and formatting tools. The project should update its linting dependencies and adjust the codebase to comply with the updated rules.

In `.pre-commit-config.yaml`, the following hook versions should be updated:
- `pre-commit-hooks` to `v4.2.0`
- `pyupgrade` to `v2.32.0`
- `black` to `22.3.0`
- `mypy` to `v0.950`

The following code style changes are required to pass the updated checks:
- Combined raw and format strings should use the `rf""` prefix instead of `fr""`.
- Exponentiation operators should not have surrounding whitespace (e.g., `2 ** 32` should be written as `2**32`).
- The `flake8` configuration in `tox.ini` should be updated to ignore `ANN401` (disallowing `Any` types), as this rule is currently too restrictive for the codebase.

**Files to modify**: .pre-commit-config.yaml, arrow/arrow.py, arrow/constants.py, tox.ini