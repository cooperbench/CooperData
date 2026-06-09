Add a `SignatureMethodNotAllowedError` class to `errors.py` with `error = 'signature_method_not_allowed'`. In `request_validator.py`, add an `enforce_signature_method_check` property (returns `True`), a `check_signature_method(signature_method)` method, and a `validate_signature_method(client_key, signature_method, request)` method — both of the check/validate methods should test membership in `self.allowed_signature_methods`.

In `access_token.py`, make two additions to `validate_access_token_request`:
- Early on (after the transport/mandatory-parameter checks), if `enforce_signature_method_check` is enabled and `check_signature_method` returns `False`, raise `SignatureMethodNotAllowedError` immediately.
- Later, in the non-short-circuiting validation block, call `validate_signature_method` (only when `enforce_signature_method_check` is `True`, defaulting to `True` otherwise), store the result in `request.validator_log['signature_method']`, and include it in the `all(...)` aggregate validity check alongside `valid_client`, `valid_resource_owner`, `valid_verifier`, and `valid_signature`.

When `enforce_signature_method_check` is `False`, skip both the early raise and the `validate_signature_method` call — the request should succeed on the other checks alone, and `valid_signature_method` should default to `True`.

Files: `oauthlib/oauth1/rfc5849/errors.py`, `oauthlib/oauth1/rfc5849/request_validator.py`, `oauthlib/oauth1/rfc5849/endpoints/access_token.py`
