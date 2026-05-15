**Title**: Support for platform-specific user configuration files

Currently, Flake8 only searches for configuration in the local project directory (e.g., `.flake8`, `setup.cfg`, or `tox.ini`). It should be updated to support a global user-level configuration file located in standard platform-specific directories.

The user configuration file should be located at:
- **Windows**: `%APPDATA%\flake8\config`. If the `APPDATA` environment variable is not set, it should fallback to `~\AppData\Roaming\flake8\config`.
- **Other platforms (POSIX)**: `$XDG_CONFIG_HOME/flake8/config`. If the `XDG_CONFIG_HOME` environment variable is not set, it should fallback to `~/.config/flake8/config`.

When `load_config` is called, the following behavior should be observed:
1. If `isolated` is `True`, the user configuration file must be ignored.
2. If a user configuration file exists at the platform-specific path, it should be loaded first.
3. Project-specific configuration files (discovered via the working directory) should be loaded after the user configuration. This ensures that project-level settings override user-level settings.
4. All configuration files should be read using UTF-8 encoding.
5. The configuration discovery logic should handle cases where the provided search path is empty or null without error.

**Files to modify**: src/flake8/options/config.py