**Title**: Hierarchical configuration and pyproject.toml support

Flake8 currently searches for a single configuration file by walking up the directory tree and stopping at the first `setup.cfg`, `tox.ini`, or `.flake8` file it finds that contains a `[flake8]` section. This prevents users from having a base configuration at the project root with specific overrides in subdirectories. Additionally, Flake8 does not currently support `pyproject.toml`.

The configuration loading logic should be updated to support hierarchical discovery and `pyproject.toml` files.

### Hierarchical Discovery
Instead of stopping at the first configuration file found, Flake8 should collect all valid configuration files from the current working directory up to the root of the filesystem or the user's home directory. 

- Discovery should start at the current working directory and move upwards.
- The search should stop if it reaches the user's home directory (unless the search started there) or the filesystem root.
- Configuration files found further up the tree (closer to the root/home) should be loaded first, and files closer to the current directory should be loaded later so that their values override the more general ones.
- A new public function `is_hierarchical_config_supported()` should be added to the `flake8.options.config` module and return `True`.

### pyproject.toml Support
`pyproject.toml` should be added to the list of candidate configuration files.
- It is only considered a valid Flake8 configuration if it contains a `[tool.flake8]` section.
- The `tomli` library should be used to parse the TOML content.
- Keys under `[tool.flake8]` should be mapped to the `flake8` section of the internal configuration.
- If a value in the TOML file is a list, it should be converted to a comma-separated string to maintain compatibility with Flake8's existing option parsing.

### Configuration Merging
When multiple configuration files are found:
- They should be merged into a single configuration object.
- If a specific config file is provided via the `--config` command-line option, hierarchical discovery is bypassed, and only that file (plus any `extra` configs) is loaded.
- If a `pyproject.toml` contains an invalid `tool.flake8` section (e.g., not a table/dictionary), an `ExecutionError` should be raised.

**Files to modify**: src/flake8/options/config.py