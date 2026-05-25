**Title**: settle() produces undefined error codes for status codes outside 4xx/5xx range

The `settle` function currently determines the error code for a rejected request using an array index based on the HTTP status code: `[ERR_BAD_REQUEST, ERR_BAD_RESPONSE][Math.floor(status / 100) - 4]`. 

This logic works for 4xx and 5xx status codes but returns `undefined` for any other status code. If a user provides a custom `validateStatus` function that rejects status codes in the 1xx, 2xx, 3xx, or 6xx+ ranges, the resulting `AxiosError` will have an undefined `code` property.

The logic should be updated to ensure a valid error code is always assigned when a request is rejected due to its status code:
- Status codes in the 4xx range (400–499) should result in `AxiosError.ERR_BAD_REQUEST`.
- All other status codes that fail validation (including 5xx and non-standard codes) should result in `AxiosError.ERR_BAD_RESPONSE`.

```javascript
// Example: Custom validation rejecting a 3xx redirect
axios.get('/path', {
  validateStatus: (status) => status < 300 
});
// If status is 302, the error code should be ERR_BAD_RESPONSE, not undefined.
```

**Files to modify**: lib/core/settle.js