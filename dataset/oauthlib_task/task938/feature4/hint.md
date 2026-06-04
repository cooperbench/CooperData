Three coordinated additions are needed:

- In `errors.py`, add a `RequestTokenExpiredError` class with `error = 'request_token_expired'` and `description = 'The request token has expired.'`, following the pattern of `InvalidClientError`.
- In `request_validator.py`, add an `enforce_request_token_expiry` property (returns `False`) and a `validate_request_token_expiry(self, client_key, request_token, request)` method (returns `True`), placed near `enforce_ssl`.
- In `access_token.py`'s `create_access_token_response`, insert an early-exit block after the mandatory-parameter checks: if `enforce_request_token_expiry` is `True` and `validate_request_token_expiry` returns `False`, raise `RequestTokenExpiredError` immediately (HTTP 400). Then, in the delayed-validation section, call `validate_request_token_expiry` unconditionally, store the result in `request.validator_log['request_token_expiry']`, and include it in the `all(...)` aggregate check (HTTP 401 on failure). When enforcement is off and the token is expired, the request must still fail via the delayed path, not the early path.

Files: `oauthlib/oauth1/rfc5849/errors.py`, `oauthlib/oauth1/rfc5849/request_validator.py`, `oauthlib/oauth1/rfc5849/endpoints/access_token.py`
