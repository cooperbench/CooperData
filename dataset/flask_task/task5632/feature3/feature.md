**Title**: Add support for SESSION_NAMESPACE to isolate session cookies

**Pull Request Details**

**Description**:
This patch introduces the `SESSION_NAMESPACE` configuration option to Flask's session management. It allows developers to isolate session cookies between different applications or environments that share the same secret key by modifying the cryptographic salt.

**Technical Background**:
Flask's `SecureCookieSessionInterface` uses a `SECRET_KEY` and a static salt to sign session data. In scenarios where multiple applications or deployment environments (such as staging and production) share the same secret key, session cookies from one could potentially be valid in another. This can lead to security risks or unexpected behavior if the session structures differ.

**Solution**:
The `SESSION_NAMESPACE` configuration value was added to the default application configuration. The `SecureCookieSessionInterface.get_signing_serializer` method was updated to check for this value; if present, it is appended to the default salt (e.g., `cookie-session-{namespace}`). This ensures that the `URLSafeTimedSerializer` produces unique signatures for each namespace, effectively preventing one application from reading or validating sessions created by another.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/app.py`
- `src/flask/sessions.py`