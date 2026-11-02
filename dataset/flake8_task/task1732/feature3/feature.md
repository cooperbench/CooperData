**Title**: Support environment variable expansion in configuration paths

Flake8 currently treats configuration file paths as literal strings. This prevents users from dynamically specifying configuration locations using environment variables (e.g., `--config $HOME/.flake8` or `--append-config ${PROJECT_ROOT}/tox.ini`).

The configuration loading logic should be updated to expand environment variables in all provided configuration paths. This applies to:
1. The primary configuration file path.
2. Any additional configuration files provided as "extra" paths (typically via `--append-config`).

The expansion must also be usable on its own: `flake8.options.config` should provide a module-level function `expand_config_path(path: str) -> str` that returns `path` with environment variables expanded in the usual shell forms (`$VAR` and `${VAR}`). For example, with `FOO=bar` in the environment, `expand_config_path("$FOO/baz")` returns `"bar/baz"` and `expand_config_path("${FOO}bar")` returns `"barbar"`.

If a primary configuration file is explicitly specified but the path (after environment variable expansion) does not exist on the file system, an `ExecutionError` should be raised. The error message must contain the expanded path to help users debug variable resolution.

```python
# Example behavior in load_config
# If OS environment has MY_CONF=/path/to/flake8.cfg

load_config(config="$MY_CONF", extra=[]) 
# Should resolve to /path/to/flake8.cfg

load_config(config=None, extra=["$MY_CONF"]) 
# Should resolve to /path/to/flake8.cfg
```

**Files to modify**: src/flake8/options/config.py