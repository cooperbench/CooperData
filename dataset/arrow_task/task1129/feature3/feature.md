**Title**: Update Mypy configuration and refine type ignores

The project currently uses an older version of Mypy in its pre-commit hooks and lacks modern configuration options for type checking output. Additionally, some type suppression comments in the core logic are too broad.

The Mypy hook in `.pre-commit-config.yaml` should be updated from `v0.950` to `v0.982`. 

The Mypy configuration in `setup.cfg` should be updated to enable the following options:
- `pretty`: Enables colorized and more readable error output.
- `show_error_codes`: Displays the specific error code (e.g., `[attr-defined]`) for each type violation.

In `arrow/arrow.py`, existing generic `# type: ignore` comments should be refined. Specifically, where `Arrow` instances are dynamically created using `cls(*values, ...)` or `self.__class__(*values, ...)` (such as in range generation or floor calculations), the ignore comments should specifically target the `[misc]` error code.

**Files to modify**: .pre-commit-config.yaml, arrow/arrow.py, setup.cfg