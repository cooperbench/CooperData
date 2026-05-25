**Title**: Add configuration for form resource limits

**Pull Request Details**

**Description**:
This change introduces `MAX_FORM_MEMORY_SIZE` and `MAX_FORM_PARTS` to the Flask configuration, allowing developers to control the resource limits for incoming form data. It also allows these limits to be overridden on a per-request basis.

**Technical Background**:
Flask's `Request` object is built on top of Werkzeug, which provides security features to prevent resource exhaustion attacks, such as sending excessively large form fields or an unreasonable number of form parts. Previously, Flask did not expose these specific Werkzeug limits through its own configuration system, making it difficult for developers to tune these parameters for their specific application needs.

**Solution**:
The implementation adds two new keys to the default Flask configuration: `MAX_FORM_MEMORY_SIZE` (defaulting to 500,000 bytes) and `MAX_FORM_PARTS` (defaulting to 1,000). The `Request` class in `flask.wrappers` was updated with properties for these limits. These properties follow a specific lookup order: they first check for an instance-level override, then look for the value in the current application's configuration, and finally fall back to Werkzeug's defaults if no application context is available. Setters were also added to the `Request` class to allow developers to dynamically adjust these limits during a request.

**Files Modified**
- `src/flask/app.py`
- `src/flask/wrappers.py`