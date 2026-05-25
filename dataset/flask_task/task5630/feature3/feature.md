**Title**: Refactor Dotenv Loading Logic in Flask CLI

**Pull Request Details**

**Description**:
This update refactors the Flask CLI to better manage environment variable loading by centralizing the logic within `ScriptInfo` and the CLI callback. It introduces more granular control over whether default `.env` and `.flaskenv` files are loaded alongside user-specified files.

**Technical Background**:
Flask's CLI automatically searches for and loads `.env` and `.flaskenv` files if `python-dotenv` is installed. Previously, the loading of these default files and user-specified files (via the `--env-file` option) occurred in separate stages of the CLI lifecycle. This made it difficult to coordinate behavior, such as suppressing default files when a specific path was provided or managing loading state when using `FlaskGroup` programmatically.

**Solution**:
The `ScriptInfo` class was updated to include a `load_dotenv_defaults` attribute, which tracks whether the standard `.env` and `.flaskenv` files should be processed. The `FlaskGroup.make_context` method now defers the actual loading of environment variables to the `_env_file_callback` function. Additionally, the `load_dotenv` utility function was modified to accept a `load_defaults` parameter, allowing the CLI to handle both specific file paths and default file discovery in a single, consistent pass.

**Files Modified**
- `src/flask/cli.py`