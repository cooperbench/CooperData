**Title**: Update environment file precedence and loading logic in Flask CLI

**Pull Request Details**

**Description**:
This change updates the precedence of environment variables loaded via the Flask CLI, ensuring that files specified with the `-e` or `--env-file` option take priority over default `.env` and `.flaskenv` files. It also refactors the loading mechanism to allow both custom paths and default files to be loaded in a single pass.

**Technical Background**:
Previously, the precedence of environment variables in Flask was inconsistent, with explicitly provided environment files (`-e path`) often having lower priority than default files. Additionally, the CLI would either load the custom path or the defaults, but not both. To provide a more intuitive developer experience, the hierarchy needed to be strictly defined as: `os.environ` (highest) > `-e path` > `.env` > `.flaskenv` (lowest).

**Solution**:
The implementation refactors `load_dotenv` to aggregate values from `.flaskenv`, `.env`, and the user-provided path into a single dictionary (where later files overwrite earlier ones) before applying them to `os.environ` without overwriting existing system variables. 
- `load_dotenv(path=None, load_defaults=True)` gains a `load_defaults` keyword argument. With `load_defaults=False`, only the given `path` is loaded and the default `.env` / `.flaskenv` files are not searched.
- `ScriptInfo` now includes a `load_dotenv_defaults` attribute to track configuration.
- The `_env_file_callback` was updated to be the primary driver for loading environment variables, ensuring that `load_dotenv` is called even when the `-e` flag is absent (to handle default files).
- `FlaskGroup.make_context` was simplified to delegate the loading responsibility to the eager callback mechanism.

**Files Modified**
- `CHANGES.rst`
- `src/flask/cli.py`