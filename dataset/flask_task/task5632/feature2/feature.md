**Title**: Configure Session Cookie Signing via App Config

**Pull Request Details**

**Description**:
This change introduces two new configuration options, `SESSION_KEY_DERIVATION` and `SESSION_DIGEST_METHOD`, to allow fine-grained control over how session cookies are signed. These settings enable developers to customize the security parameters of the underlying serializer used for session management directly through the application config.

**Technical Background**:
Flask uses `itsdangerous.URLSafeTimedSerializer` to sign session cookies, ensuring they cannot be tampered with by the client. Previously, the key derivation and digest methods used by this serializer were defined as class attributes on the session interface, making them difficult to change without subclassing. Providing these as configuration options allows developers to easily upgrade security (e.g., moving from SHA-1 to SHA-256) or maintain compatibility with specific cryptographic requirements.

**Solution**:
The `SecureCookieSessionInterface` was updated to prioritize values from `app.config` when creating the signing serializer. 
- `SESSION_KEY_DERIVATION`: Controls how the secret key is derived (defaults to `"hmac"`, supports `"concat"`, `"django-concat"`, or `"none"`).
- `SESSION_DIGEST_METHOD`: Sets the hash function used for the signature (defaults to `hashlib.sha1` via the interface, but can now be set to functions like `hashlib.sha256`).

Both keys are present in `Flask.default_config`, so `app.config["SESSION_KEY_DERIVATION"]` is `"hmac"` and `app.config["SESSION_DIGEST_METHOD"]` is `None` on a fresh app; a falsy value for either key keeps the session interface's own `key_derivation` / `digest_method` (HMAC and SHA-1). Because both options take part in signing, a session cookie written under one setting no longer validates after that setting is changed, and the session is then read back as empty.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/app.py`
- `src/flask/sessions.py`