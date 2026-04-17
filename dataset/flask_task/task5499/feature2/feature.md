**Title**: Support for the Priority Cookie Attribute

**Pull Request Details**

**Description**:
This change introduces support for the `Priority` cookie attribute in Flask. It adds a new configuration option `SESSION_COOKIE_PRIORITY` for session cookies and updates the response object to allow setting the priority on any cookie.

**Technical Background**:
The `Priority` attribute is a cookie attribute (supported by Chromium-based browsers) that helps the browser decide which cookies to evict first when the cookie jar is full. By allowing developers to set this attribute, they can ensure that critical session cookies are less likely to be cleared by the browser compared to less important cookies.

**Solution**:
The implementation adds a new `SESSION_COOKIE_PRIORITY` configuration variable (defaulting to `None`). The `SessionInterface` was updated to retrieve this value, and `SecureCookieSessionInterface` now applies it when generating session cookies. Additionally, the `flask.Response` class was updated to override `set_cookie` and `delete_cookie`, allowing a `priority` parameter to be passed and manually appended to the `Set-Cookie` header.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/app.py`
- `src/flask/sessions.py`
- `src/flask/wrappers.py`