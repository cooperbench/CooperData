**Title**: Support custom error codes via errorCodeMap in request config

Currently, when a request fails status code validation, `AxiosError` is initialized with a hardcoded error code based solely on the status class: `ERR_BAD_REQUEST` for 4xx statuses and `ERR_BAD_RESPONSE` for 5xx statuses. This makes it difficult for consumers to programmatically distinguish between different types of failures without inspecting the status code manually.

The `settle` utility should support an `errorCodeMap` property in the request configuration. This map allows users to override the default error codes with custom strings for specific status codes or status ranges.

When a response is rejected due to its status:
1. If `errorCodeMap` exists, the logic should first check for an exact match of the status code (e.g., `404`).
2. If no exact match is found, it should check for a range match using the format `Nxx` (e.g., `4xx` or `5xx`).
3. If no mapping matches, or if `errorCodeMap` is not provided, it should fall back to the existing default behavior.

```javascript
// Example configuration usage
axios.get('/api/data', {
  errorCodeMap: {
    404: 'RESOURCE_NOT_FOUND',
    '5xx': 'SERVER_UNAVAILABLE'
  }
});
```

The implementation should ensure that the `config` object is safely handled even if it is missing from the response object.

**Files to modify**: lib/core/settle.js