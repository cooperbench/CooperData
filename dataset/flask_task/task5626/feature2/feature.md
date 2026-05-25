**Title**: Allow per-request max_content_length configuration

**Pull Request Details**

**Description**:
This update enables setting the `max_content_length` limit on individual request objects, overriding the global application configuration. This allows developers to enforce more granular control over the maximum allowed size of request bodies for specific routes or views.

**Technical Background**:
Flask uses the `MAX_CONTENT_LENGTH` configuration to protect against large request payloads that could exhaust server resources. Previously, this property on the `Request` object was a read-only view of the application's global configuration. This made it difficult to support scenarios where most endpoints require strict limits while specific endpoints (like file uploads) require larger thresholds.

**Solution**:
The `Request` class was modified to include a setter for the `max_content_length` property, supported by a new internal `_max_content_length` attribute. The property getter was updated to prioritize this instance-level override if it has been set; otherwise, it falls back to the application's global `MAX_CONTENT_LENGTH` config or the default Werkzeug behavior.

**Files Modified**
- `src/flask/wrappers.py`