**Title**: Support pyproject.toml configuration files

Flake8 currently searches for configuration in `setup.cfg`, `tox.ini`, and `.flake8` files. It should be updated to support `pyproject.toml` as well, specifically looking for configuration under the `[tool.flake8]` table.

**Configuration Discovery**
When searching for a configuration file automatically, `pyproject.toml` should be included in the search order. A `pyproject.toml` file should only be considered a valid Flake8 configuration if it contains a `[tool.flake8]` section. If the file exists but lacks this section, the search should continue to the next candidate or parent directory as usual.

**Parsing and Compatibility**
TOML parsing should be handled by the `tomli` library. Because the internal configuration system relies on `configparser.RawConfigParser`, the settings found in `[tool.flake8]` must be translated:
- The `[tool.flake8]` table should be mapped to a `flake8` section in the config parser.
- TOML lists should be converted to comma-separated strings (e.g., `ignore = ["E123", "W503"]` becomes `ignore = E123,W503`).
- Other types (booleans, integers) should be converted to their string representations to maintain compatibility with existing option handling.

`tomli` is an optional dependency (it is available in the test environment and need not be added to `install_requires`): `flake8.options.config` should import it at module scope under the name `tomli`, leaving that name bound to `None` when the library is not installed. Both the automatic search and the loading of a configuration must consult that binding every time they run, so that TOML support can be switched off at runtime. While TOML support is unavailable, the automatic search must never report a `pyproject.toml` as the discovered configuration file, even one that contains `[tool.flake8]`.

**Error Handling**
- If a `.toml` file is explicitly provided via the `--config` command line option but `tomli` is not installed, an `ExecutionError` whose message contains `tomli is required` should be raised.
- If the `[tool.flake8]` entry in a TOML file is not a table (dictionary), an `ExecutionError` whose message contains `must be a dictionary` should be raised.
- Any other error encountered while parsing a TOML file should result in an `ExecutionError` whose message starts with `Error parsing <path>: `, followed by the underlying error.

**Public API**
A new helper function `is_pyproject_toml_supported()` should be available to indicate whether the environment has the necessary dependencies (`tomli`) to process TOML configuration.

**Files to modify**: src/flake8/options/config.py