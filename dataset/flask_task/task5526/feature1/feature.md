**Title**: Add encoding parameter to open_resource and open_instance_resource

**Pull Request Details**

**Description**:
This change adds an `encoding` parameter to the `open_resource` and `open_instance_resource` methods in both the Flask application and Blueprints. This allows users to specify a character encoding when opening resource files in text mode.

**Technical Background**:
Flask provides helper methods to read files relative to the application's root or instance folders. Previously, these methods only accepted a `mode` parameter and relied on default behavior when opening files in text mode. This made it difficult to reliably read non-binary resources that used specific encodings (like UTF-16) without manually handling the file path and the built-in `open()` function.

**Solution**:
The `open_resource` and `open_instance_resource` methods were updated to include an `encoding` parameter, which defaults to `"utf-8"` for text-based instance resources and blueprints. The implementation logic ensures that the `encoding` argument is only passed to the underlying `open()` call when the file is opened in text mode (`"r"` or `"rt"`); it is ignored when opening in binary mode (`"rb"`).

**Files Modified**
- `CHANGES.rst`
- `src/flask/app.py`
- `src/flask/blueprints.py`