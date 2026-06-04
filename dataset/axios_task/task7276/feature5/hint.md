In `settle()`, the current code accesses `response.config` directly — first guard against a missing config by defaulting to an empty object (`const config = response.config || {}`). Then, before constructing the rejection error, read `config.errorClass` and fall back to `AxiosError` if it's absent. Pass `config` (not `response.config`) as the third argument to the error constructor. The custom error class is called with the same five positional arguments as `AxiosError`: message, code, config, request, response — so no special-casing of the call site is needed.

Key requirements:
- The error message must be exactly `'Request failed with status code ' + response.status`.
- Status codes 4xx must produce `AxiosError.ERR_BAD_REQUEST` as the code; 5xx must produce `AxiosError.ERR_BAD_RESPONSE`.
- When `response.config` is entirely absent, the function must still resolve (not throw) for valid/unvalidated statuses.

File: `lib/core/settle.js`
