**Title**: validateStatus should support returning custom error codes

Currently, the `validateStatus` configuration option is treated as a boolean predicate. If it returns `false`, the request is rejected with a generic `AxiosError` code: `ERR_BAD_REQUEST` for 4xx status codes or `ERR_BAD_RESPONSE` for 5xx status codes.

`settle` should be updated to allow `validateStatus` to return a string. If a string is returned, the request should be rejected, and that string should be used as the `code` for the resulting `AxiosError`. This allows developers to provide more granular error categorization directly from the status validation logic.

The logic should behave as follows:
- If `validateStatus` returns `true` (or a truthy non-string value), the promise should resolve with the response.
- If `validateStatus` returns a string, the promise should reject with an `AxiosError` using that string as the error `code`.
- If `validateStatus` returns `false` (or a falsy non-string value), the promise should reject using the default `ERR_BAD_REQUEST` / `ERR_BAD_RESPONSE` logic.

```javascript
// Example usage
axios.get('/api/resource', {
  validateStatus: (status) => {
    if (status === 429) return 'ERR_TOO_MANY_REQUESTS';
    if (status === 418) return 'ERR_I_AM_A_TEAPOT';
    return status >= 200 && status < 300;
  }
});
```

**Files to modify**: lib/core/settle.js