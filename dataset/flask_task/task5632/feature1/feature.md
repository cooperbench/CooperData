**Title**: Support Secret Key Rotation via SECRET_KEY_FALLBACKS

**Pull Request Details**

**Description**:
This feature introduces a new configuration option, `SECRET_KEY_FALLBACKS`, which allows Flask to maintain a list of secondary secret keys for unsigning data. This enables seamless secret key rotation by allowing the application to verify existing session cookies signed with older keys while using a new primary key for all new signatures.

**Technical Background**:
Flask uses the `ItsDangerous` library to sign and verify session cookies. Previously, Flask only supported a single `SECRET_KEY`, meaning that rotating the key would immediately invalidate all active user sessions. Since `ItsDangerous` 2.0 supports passing a list of keys to its serializers, Flask can now leverage this to provide a migration path during key rotation.

**Solution**:
The `SECRET_KEY_FALLBACKS` configuration variable was added to the default Flask application settings. The `SecureCookieSessionInterface` was updated to construct a list of keys—starting with the primary `SECRET_KEY` followed by any keys defined in the fallback list—and pass them to the `URLSafeTimedSerializer`. This allows the session interface to attempt unsigning a cookie with each key in order until one succeeds or all fail.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `pyproject.toml`
- `src/flask/app.py`
- `src/flask/sessions.py`