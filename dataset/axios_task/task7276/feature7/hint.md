Refactor `settle` in `lib/core/settle.js` to handle async `validateStatus`. The key structural change: extract the resolve/reject decision into a helper (e.g. `onSettled(result)`), call `validateStatus` inside a `try/catch` so synchronous throws go straight to `reject(err)`, then check whether the return value is thenable (`typeof result.then === 'function'`) — if so, chain `.then(onSettled, reject)` on it; otherwise call `onSettled(result)` directly. Also guard against a missing `response.config` by defaulting to `{}`.

A few requirements to get right:
- When `validateStatus` throws synchronously, call `reject` with the thrown error directly (not wrapped in an AxiosError).
- When the returned Promise rejects, similarly call `reject` with the rejection reason as-is.
- The error message for a failed sync or async validation must be exactly `'Request failed with status code ' + response.status`, and the error code should be `ERR_BAD_REQUEST` for 4xx and `ERR_BAD_RESPONSE` for 5xx (the existing index-into-array trick works fine).
- Pass `config` (the safely-destructured local variable) — not `response.config` directly — as the AxiosError config argument.

File: `lib/core/settle.js`
