**Title**: Enhance fromDataURI with size validation, MIME overrides, and flexible parsing

The `fromDataURI` helper currently uses a strict regular expression that fails on Data URIs with extra whitespace and lacks support for content length validation or MIME type overrides.

The function should be updated to support the following in its `options` argument:

- **`maxContentLength`**: If provided and greater than 0, the function should throw an `AxiosError` with the code `ERR_DATA_URI_TOO_LARGE` and message `"Data URI exceeds maxContentLength"` if the decoded data size exceeds this limit.
- **`forcedMimeType`**: If provided and `asBlob` is true, the resulting Blob should use this MIME type instead of the one parsed from the URI.

Additionally, the URI parsing logic should be more robust:
- It should handle optional whitespace around the `base64` marker and the comma separator (e.g., `data:text/plain; base64 ,...`).
- The extracted MIME type should be trimmed of leading and trailing whitespace.
- It should gracefully handle URIs where the MIME type is empty (e.g., `data:;base64,...`).

```javascript
// Example: Size validation
fromDataURI('data:text/plain;base64,MTIz', false, { maxContentLength: 2 }); 
// Should throw AxiosError: ERR_DATA_URI_TOO_LARGE

// Example: MIME override
const blob = fromDataURI('data:text/plain;base64,MTIz', true, { forcedMimeType: 'image/png' });
// blob.type should be 'image/png'

// Example: Flexible parsing
const buffer = fromDataURI('data: text/plain ; base64 ,MTIz', false);
// Should successfully return Buffer<123>
```

**Files to modify**: lib/helpers/fromDataURI.js