**Title**: Add --factory-arg CLI option to pass arguments to application factories

**Pull Request Details**

**Description**:
This change introduces a new `--factory-arg` CLI option to the Flask executable, allowing users to pass keyword arguments directly to an application factory function from the command line.

**Technical Background**:
Flask's CLI discovery mechanism automatically locates application instances or factory functions (e.g., `create_app()`). Previously, when Flask identified a factory function, it would call it without any arguments. This limited the ability to configure applications dynamically via the CLI without relying on environment variables or external configuration files.

**Solution**:
The implementation adds a `--factory-arg` option to the `FlaskGroup` CLI. This option can be used multiple times in the format `--factory-arg key=value`. 
- A new callback, `_factory_arg_callback`, parses these strings and attempts to evaluate the values using `ast.literal_eval` (to support types like integers or booleans) before falling back to strings.
- The `ScriptInfo` class was updated to store these arguments in a `factory_args` dictionary.
- The application discovery functions (`locate_app`, `find_best_app`, and `find_app_by_string`) were modified to accept and unpack these keyword arguments when invoking the factory function.

**Files Modified**
- `CHANGES.rst`
- `src/flask/cli.py`