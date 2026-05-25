**Title**: Add errors parameter to resource opening methods

**Pull Request Details**

**Description**:
This change adds an `errors` parameter to `Flask.open_resource`, `Flask.open_instance_resource`, and `Blueprint.open_resource`. This allows developers to specify how encoding errors should be handled when opening resource files in text mode.

**Technical Background**:
Flask provides helper methods to open files relative to the application's root or instance folder. While these methods supported specifying a file mode (text vs. binary), they did not provide a way to configure the `errors` argument used by Python's built-in `open()` function. This made it difficult to handle files with malformed encoding or specific character requirements without manually constructing file paths.

**Solution**:
The `errors` parameter was added to the signatures of the resource-opening methods in both the `Flask` and `Blueprint` classes. When a file is opened in text mode (`"r"` or `"rt"`), the `errors` argument is passed directly to the underlying `open()` call. If the file is opened in binary mode (`"rb"`), the parameter is ignored to maintain compatibility with Python's file handling logic.

**Files Modified**
- `CHANGES.rst`
- `src/flask/app.py`
- `src/flask/blueprints.py`