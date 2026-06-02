**Title**: Add newline parameter to resource opening methods

**Pull Request Details**

**Description**:
This change adds a `newline` parameter to `Flask.open_resource`, `Flask.open_instance_resource`, and `Blueprint.open_resource`. This allows developers to control how line endings are handled when opening resource files in text mode.

**Technical Background**:
Flask provides helper methods to open files relative to an application's root or instance folder, or a blueprint's root. These methods wrap Python's built-in `open()` function but previously only exposed the `resource` path and the `mode`. This limitation prevented users from configuring newline translation (e.g., preserving `\r\n` sequences) when reading text-based resources.

**Solution**:
The `newline` parameter was added to the signatures of `open_resource` and `open_instance_resource` in both the `Flask` and `Blueprint` classes. When these methods are called in text mode (`"r"` or `"rt"`), the `newline` argument is passed directly to the underlying `open()` call. The parameter is ignored when opening files in binary mode to maintain compatibility with standard library behavior.

**Files Modified**
- `CHANGES.rst`
- `src/flask/app.py`
- `src/flask/blueprints.py`