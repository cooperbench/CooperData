Add a new module-level function `_get_user_config_file() -> Optional[str]` in `src/flake8/options/config.py` that returns the platform-specific user config path (or `None` if the file doesn't exist). Use `os.name == "nt"` to branch: on Windows prefer `APPDATA` env var, falling back to `~\AppData\Roaming\flake8\config`; on POSIX prefer `XDG_CONFIG_HOME`, falling back to `~/.config/flake8/config`. Only return the path if `os.path.isfile(path)` is true.

Then wire it into `load_config`: call `_get_user_config_file()` (only when `isolated` is `False`) and, if it returns a path, read it into the `RawConfigParser` with `encoding="UTF-8"` *before* reading the project config — so project settings win. Also add an early `if not path: return None` guard at the top of `_find_config_file` so it handles both empty-string and `None` inputs without error.

File: `src/flake8/options/config.py`
