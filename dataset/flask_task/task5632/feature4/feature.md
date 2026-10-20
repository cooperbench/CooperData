**Title**: Add support for session data encryption

**Pull Request Details**

**Description**:
This change introduces the `SESSION_ENCRYPTION_KEY` configuration option, allowing Flask to encrypt session cookie data in addition to signing it. This ensures that session contents remain private and cannot be read by the client.

**Technical Background**:
By default, Flask's `SecureCookieSessionInterface` uses `itsdangerous` to sign session cookies. While this prevents users from tampering with the data, the contents are still Base64-encoded and visible to anyone with access to the cookie. For applications storing sensitive information in the session, an encryption layer is necessary to maintain confidentiality.

**Solution**:
A new `SessionEncryptionSerializer` class was implemented to wrap the standard session serializer. If `SESSION_ENCRYPTION_KEY` is defined in the application configuration, the `SecureCookieSessionInterface` uses this wrapper to apply a symmetric XOR-based encryption to the serialized data before it is signed. The session loading logic was also updated to handle potential decryption failures by catching `BadPayload` exceptions alongside `BadSignature`.

The wrapper is constructed as `SessionEncryptionSerializer(serializer, key)`, taking the serializer it wraps first and the key second, and accepting the key as either `str` or `bytes`. It behaves like a text serializer: `dumps(obj)` returns the encrypted bytes Base64-encoded as a plain ASCII `str`, and `loads(data)` accepts that value as `str` or `bytes` and returns the original object, raising an error when the data was encrypted under a different key.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `get_signing_serializer.txt`
- `session_encryption_serializer.txt`
- `src/flask/app.py`
- `src/flask/sessions.py`