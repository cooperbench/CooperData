**Title**: AccessTokenEndpoint should validate signature methods

Currently, the OAuth 1.0 Access Token endpoint validates the request signature but does not provide a dedicated mechanism to reject specific signature methods (e.g., rejecting `PLAINTEXT` or `HMAC-SHA1` in favor of `RSA-SHA256`) before or during the verification process.

A new exception `SignatureMethodNotAllowedError` should be added to `oauthlib.oauth1.rfc5849.errors` with the error code `signature_method_not_allowed`.

The `RequestValidator` should be updated to support signature method validation with the following:
- A property `enforce_signature_method_check` which returns a boolean (defaulting to `True`).
- A method `check_signature_method(signature_method)` to determine if a signature method is supported by the provider.
- A method `validate_signature_method(client_key, signature_method, request)` to determine if a signature method is allowed for a specific client.

Both `check_signature_method` and `validate_signature_method` must have working default implementations on the base `RequestValidator` (rather than raising `NotImplementedError`): each returns whether the given signature method is one of the validator's `allowed_signature_methods`.

In `AccessTokenEndpoint`, when processing an access token request:
1. If `enforce_signature_method_check` is enabled, the endpoint should perform an early check using `check_signature_method`. If this returns `False`, it should raise `SignatureMethodNotAllowedError`.
2. If `enforce_signature_method_check` is enabled, the endpoint should also call `validate_signature_method(client_key, signature_method, request)` during the credential verification phase (where client keys, resource owner keys, and verifiers are validated). When `enforce_signature_method_check` is disabled, neither the early check nor `validate_signature_method` is performed and the signature-method result is treated as `True`, so the request's validity depends only on the other checks.
3. The signature-method result (the value returned by `validate_signature_method`, or `True` when the check is disabled) should be stored in `request.validator_log['signature_method']`.
4. To maintain constant-time execution and prevent enumeration attacks, the final validity of the request should be determined by an aggregate check of all validation results (client, resource owner, verifier, signature, and signature method). The request should only be considered valid if all these checks pass.

**Files to modify**: oauthlib/oauth1/rfc5849/endpoints/access_token.py, oauthlib/oauth1/rfc5849/errors.py, oauthlib/oauth1/rfc5849/request_validator.py