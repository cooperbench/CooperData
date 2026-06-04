Touch three files. In `request_validator.py`, add four new members right after the `enforce_ssl` property: an `enforce_custom_validation` property (returns `False`), `validate_custom_parameters(request)` (returns `True`), `get_extra_access_token_data(request)` (returns `{}`), and `get_extra_error_parameters(error, request)` (returns `{}`). In `errors.py`, append a `CustomValidationError` class inheriting from `OAuth1Error` with `error = "custom_validation_failed"`.

In `access_token.py`, make four targeted changes:
- In `validate_access_token_request`, after `_check_mandatory_parameters`, add an early guard: if `enforce_custom_validation` is `True` and `validate_custom_parameters` returns `False`, raise `CustomValidationError(description="Early custom validation failed.")`.
- Still in `validate_access_token_request`, call `validate_custom_parameters(request)` alongside `validate_verifier` (to prevent timing attacks), store the result in `request.validator_log['custom']`, and include `valid_custom` in the `all(...)` aggregate validity check.
- In `create_access_token`, call `get_extra_access_token_data(request)` and merge its result into `token` before calling `save_access_token`.
- In `create_access_token_response`'s `except errors.OAuth1Error` handler, call `get_extra_error_parameters(e, request)` and if non-empty, append `"&" + urlencode(extra_params.items())` to the response body.

The early-exit path (when `enforce_custom_validation=True`) must raise `CustomValidationError` and produce a 400 response with `error=custom_validation_failed` in the body. The late-validation path (always active) must store the result in `validator_log['custom']` and cause a 401 when it returns `False`.

Files: `oauthlib/oauth1/rfc5849/endpoints/access_token.py`, `oauthlib/oauth1/rfc5849/errors.py`, `oauthlib/oauth1/rfc5849/request_validator.py`
