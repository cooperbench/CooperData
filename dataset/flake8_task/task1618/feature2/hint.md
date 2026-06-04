All changes go in `src/flake8/options/config.py`. Add a top-level `try/except ImportError` block to import `tomli` (falling back to `None`), then add two new public/private functions and update two existing ones:

- `is_pyproject_toml_supported()` — returns `True` iff `tomli` is not `None`.
- `_is_pyproject_config(path)` — returns `True` only if `tomli` is available, the file exists, and parsing it reveals a `"flake8"` key under `"tool"`. Swallow all exceptions and return `False`.
- `_find_config_file` — add `"pyproject.toml"` as the last candidate in the loop; if it matches, use `_is_pyproject_config` to validate it (skip/`continue` if the section is absent rather than returning `None`), and instantiate a fresh `cfg` only for non-TOML candidates.
- `load_config` — when `config` is explicitly provided and ends with `".toml"`: raise `ExecutionError` if `tomli` is `None` (message must contain `"tomli is required"`); parse with `tomli.load`; raise `ExecutionError` if `tool.flake8` is not a `dict` (message must contain `"must be a dictionary"`); wrap any other parse exception as `ExecutionError` with message starting `"Error parsing"`; convert list values to comma-joined strings and everything else via `str()` before calling `cfg.set`. The `cfg_dir` assignment must happen for the TOML branch just as it does for the normal branch.

File: `src/flake8/options/config.py`
