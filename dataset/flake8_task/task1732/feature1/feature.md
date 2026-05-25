**Title**: append-config should raise an error if the specified file is missing

Currently, when additional configuration files are provided via the `--append-config` command-line option (passed as the `extra` list to the configuration loading logic), Flake8 silently ignores them if the files do not exist on disk.

This behavior should be changed to ensure that all explicitly requested configuration files are present. If a file specified in the `extra` list cannot be read, Flake8 should raise a `flake8.exceptions.ExecutionError`. The error message should indicate that the specified config file does not exist and include the path to the missing file.

This change specifically targets supplemental configuration files; the behavior for the primary configuration file remains unchanged.

**Files to modify**: src/flake8/options/config.py