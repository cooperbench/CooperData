**Title**: Add support for the Comment cookie attribute

**Pull Request Details**

**Description**:
This patch introduces support for the `Comment` attribute in HTTP cookies. It allows developers to specify a description for cookies via a new configuration setting for sessions or as a parameter when manually setting cookies on a response.

**Technical Background**:
The `Comment` attribute is an optional cookie property used to describe a cookie's purpose to the user. While Flask previously supported standard attributes like `Secure`, `HttpOnly`, and `SameSite`, it lacked a built-in mechanism to include the `Comment` field. This change ensures that Flask's session handling and response utilities are aligned with broader cookie specification capabilities.

**Solution**:
The implementation adds a `SESSION_COOKIE_COMMENT` configuration variable to the Flask application. The `SessionInterface` was updated to include a `get_cookie_comment` method, which `SecureCookieSessionInterface` uses to apply the comment attribute during session creation or deletion. Furthermore, the `Response` class in `flask.wrappers` was extended to support a `comment` argument in `set_cookie` and `delete_cookie`. Because the underlying library may not natively support this attribute in its primary `set_cookie` signature, the implementation manually appends the `; Comment=<value>` string to the `Set-Cookie` header.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/app.py`
- `src/flask/sessions.py`
- `src/flask/wrappers.py`