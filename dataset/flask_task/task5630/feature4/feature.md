**Title**: Add --config CLI option to load application configuration

**Pull Request Details**

**Description**:
This change adds a new `--config` (or `-c`) command-line option to the Flask CLI, allowing users to load configuration files directly into the application instance. The option supports both Python (`.py`) and JSON (`.json`) file formats.

**Technical Background**:
Flask applications typically load configuration through environment variables or internal logic within an app factory. Providing a standardized CLI flag simplifies the process of running the application with different configuration sets (e.g., for local testing vs. staging) without requiring the user to modify environment variables or application source code.

**Solution**:
The `ScriptInfo` class was updated to include a `config_file` attribute, and its `load_app` method was modified to apply the configuration after the app is created. If the provided file path ends in `.json`, the CLI uses `app.config.from_file` with the JSON loader; otherwise, it defaults to `app.config.from_pyfile`. A new eager Click option was added to `FlaskGroup` to ensure the configuration path is captured and processed during the application discovery phase.

**Files Modified**
- `CHANGES.rst`
- `src/flask/cli.py`