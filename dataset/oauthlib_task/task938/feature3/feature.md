**Title**: Add custom validation hooks and extra response data to OAuth1 AccessTokenEndpoint

The OAuth1 `AccessTokenEndpoint` currently lacks hooks for performing custom request validation or appending additional metadata to success and error responses. This makes it difficult to implement site-specific logic (like checking additional headers or parameters) without overriding internal methods.

`RequestValidator` should be updated with the following new members:
- `enforce_custom_validation`: A property (defaulting to `False`) that determines if custom validation should trigger an early failure.
- `validate_custom_parameters(request)`: A method (defaulting to `True`) for arbitrary validation logic.
- `get_extra_access_token_data(request)`: A method (defaulting to `{}`) to provide additional fields for the successful access token response.
- `get_extra_error_parameters(error, request)`: A method (defaulting to `{}`) to provide additional fields for error responses.

`AccessTokenEndpoint` should incorporate these hooks:
- In `validate_access_token_request`, if `enforce_custom_validation` is `True`, `validate_custom_parameters` should be checked early. If it returns `False`, a new `CustomValidationError` (inheriting from `OAuth1Error` with the error code `custom_validation_failed`) should be raised.
- To prevent timing attacks and parameter leakage, `validate_custom_parameters` should also be called during the main validation block alongside signature and verifier checks. Its result should be recorded in `request.validator_log['custom']` and included in the final aggregate validity check.
- `create_access_token` should merge the dictionary returned by `get_extra_access_token_data` into the token credentials before saving and returning them.
- `create_access_token_response` should catch `OAuth1Error`, retrieve extra parameters via `get_extra_error_parameters`, and append them to the URL-encoded error body.

**Files to modify**: oauthlib/oauth1/rfc5849/endpoints/access_token.py, oauthlib/oauth1/rfc5849/errors.py, oauthlib/oauth1/rfc5849/request_validator.py