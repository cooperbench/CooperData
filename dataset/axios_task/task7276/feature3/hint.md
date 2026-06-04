Modify `settle` in `lib/core/settle.js`. The key change: call `validateStatus` once, capture the result, then branch on it — truthy non-string resolves, string value rejects with that string as the `AxiosError` code, falsy rejects with the existing `ERR_BAD_REQUEST`/`ERR_BAD_RESPONSE` lookup. The resolve condition in the `if` guard needs to account for all three cases: no status, no `validateStatus`, result is `true`, or result is truthy-but-not-a-string. When rejecting with a string result, pass that string directly as the `code` argument instead of the array-index expression.

- A truthy non-string return (e.g. `1`) must still resolve — only an actual `string` return triggers a custom-code rejection.
- The error message stays `'Request failed with status code ' + response.status` in all rejection cases.

File: `lib/core/settle.js`
