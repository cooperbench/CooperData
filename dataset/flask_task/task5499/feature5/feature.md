**Title**: Add support for SameParty cookie attribute

**Pull Request Details**

**Description**:
This patch introduces support for the `SameParty` cookie attribute, allowing cookies to be shared across sites within the same First-Party Set. It adds a new configuration option for session cookies and extends the response object's cookie-handling methods.

**Technical Background**:
The `SameParty` attribute is a web standard (notably used in Chrome's First-Party Sets) that allows cookies to be treated as first-party even when accessed across different domains owned by the same entity. Since the underlying Werkzeug library may not yet support this attribute in its high-level `set_cookie` implementation, Flask provides a way to include it to ensure compatibility with modern privacy and security features.

**Solution**:
The implementation adds a `SESSION_COOKIE_SAMEPARTY` configuration setting (defaulting to `False`) and updates the `SessionInterface` to respect this value when saving or deleting sessions. Additionally, the `Response.set_cookie` and `Response.delete_cookie` methods in `wrappers.py` were overridden to accept a `sameparty` boolean; if true, the code manually appends the `; SameParty` string to the `Set-Cookie` header.

**Files Modified**
- `src/flask/app.py`
- `src/flask/sessions.py`
- `src/flask/wrappers.py`