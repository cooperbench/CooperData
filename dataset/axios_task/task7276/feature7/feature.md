**Title**: validateStatus should support asynchronous functions

The `validateStatus` configuration option currently only supports synchronous functions that return a boolean. If a user provides an `async` function or a function that returns a Promise, the request is resolved immediately because the Promise object itself is truthy, regardless of what it eventually resolves to.

`settle` should be updated to support asynchronous `validateStatus` functions. If the return value of `validateStatus` is a Promise (or "thenable"), the request resolution must wait for that Promise to settle.

- If `validateStatus` returns `true` (or a Promise resolving to `true`), the request should resolve with the response.
- If `validateStatus` returns `false` (or a Promise resolving to `false`), the request should reject with an `AxiosError`.
- If `validateStatus` throws an error synchronously, or returns a Promise that rejects, the request should reject with that specific error.
- The existing logic for `AxiosError` codes must be preserved: when validation fails, status codes in the 4xx range should result in `ERR_BAD_REQUEST` and 5xx should result in `ERR_BAD_RESPONSE`.
- The implementation should safely handle cases where `response.config` is missing.

```javascript
// Example of the desired behavior:
const instance = axios.create({
  validateStatus: async (status) => {
    const isBlacklisted = await db.checkStatus(status);
    return status >= 200 && status < 300 && !isBlacklisted;
  }
});
```

**Files to modify**: lib/core/settle.js