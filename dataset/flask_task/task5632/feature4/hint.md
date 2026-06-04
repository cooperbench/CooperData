Add a `SessionEncryptionSerializer` class to `src/flask/sessions.py` (just before `SecureCookieSessionInterface`) that wraps an existing serializer with a repeating-key XOR cipher: `dumps` serializes, XOR-encrypts byte-by-byte against the key cycling with `% len(key)`, then base64-encodes to a plain ASCII string; `loads` reverses this. The constructor must accept `str | bytes` for the key and normalize to bytes.

In `SecureCookieSessionInterface.get_signing_serializer`, check `app.config.get("SESSION_ENCRYPTION_KEY")` and, if set, wrap `self.serializer` in a `SessionEncryptionSerializer` before passing it to `URLSafeTimedSerializer`. Also update the `open_session` exception handler to catch `(BadSignature, BadPayload)` — using the wrong or missing encryption key produces a `BadPayload` that must fall through to a fresh empty session rather than propagating.

Finally, register `SESSION_ENCRYPTION_KEY: None` in the default config dict in `src/flask/app.py`, and add `BadPayload` to the `itsdangerous` import line in `sessions.py`.

Files: `src/flask/sessions.py`, `src/flask/app.py`
