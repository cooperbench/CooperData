**Title**: Refactor Dotenv Loading Logic in Flask CLI

**Pull Request Details**

**Description**:
This update refactors the Flask CLI to better manage environment variable loading by centralizing the logic within `ScriptInfo` and the CLI callback. It introduces more granular control over whether default `.env` and `.flaskenv` files are loaded alongside user-specified files.

**Technical Background**:
Flask's CLI automatically searches for and loads `.env` and `.flaskenv` files if `python-dotenv` is installed. Previously, the loading of these default files and user-specified files (via the `--env-file` option) occurred in separate stages of the CLI lifecycle. This made it difficult to coordinate behavior, such as suppressing default files when a specific path was provided or managing loading state when using `FlaskGroup` programmatically.

**Solution**:
The `ScriptInfo` class was updated to take a `load_dotenv_defaults: bool = True` keyword parameter in its constructor and to store it on an attribute of the same name, which tracks whether the standard `.env` and `.flaskenv` files should be processed (`FLASK_SKIP_DOTENV` can still disable it). The `FlaskGroup.make_context` method no longer loads anything itself: it constructs its `ScriptInfo` with `load_dotenv_defaults=` set to the group's own `load_dotenv` value, and defers the actual loading of environment variables to the eager `--env-file` callback (`_env_file_callback`). That callback performs exactly one `load_dotenv(value, load_defaults=<the ScriptInfo flag>)` call whenever an `--env-file` value was given or default loading is enabled; when no value was given and default loading is disabled it attempts no dotenv loading at all (no `load_dotenv` call, and no "pip install python-dotenv" tip). Additionally, the `load_dotenv` utility function was modified to accept a `load_defaults: bool = True` parameter in its public signature, so that a caller can express in one call whether the default files should be considered alongside an explicit path; callers that do not pass it keep the existing behaviour.

**Files Modified**
- `src/flask/cli.py`