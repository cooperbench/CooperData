**Title**: Support standardized AxiosError codes via transitional configuration

Axios currently appends the HTTP status code to the error code when a request fails status validation (e.g., `ERR_BAD_REQUEST_403` or `ERR_BAD_RESPONSE_500`). This makes it difficult to catch broad categories of errors without string parsing or checking multiple specific constants.

A new transitional configuration option, `useStandardErrorCodes`, should be added to the default transitional settings. It should default to `false` to maintain backward compatibility.

The `settle` logic, which determines whether to resolve or reject the request promise based on the response status, should be updated to respect this setting when generating the `AxiosError`.

When `useStandardErrorCodes` is `true`:
- Status codes in the 4xx range (400-499) should result in the exact error code `ERR_BAD_REQUEST`.
- All other status codes that fail validation (e.g., 5xx or 3xx) should result in the exact error code `ERR_BAD_RESPONSE`.

When `useStandardErrorCodes` is `false` (legacy behavior):
- 4xx status codes should result in `ERR_BAD_REQUEST_<status>` (e.g., `ERR_BAD_REQUEST_401`).
- 5xx status codes should result in `ERR_BAD_RESPONSE_<status>` (e.g., `ERR_BAD_RESPONSE_503`).
- Other status codes that fail validation (e.g., 3xx) should result in an `undefined` error code.

**Files to modify**: lib/core/settle.js, lib/defaults/transitional.js