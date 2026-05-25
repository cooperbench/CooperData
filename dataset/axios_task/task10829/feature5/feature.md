**Title**: fromDataURI helper should return metadata and support optional data parsing

The `fromDataURI` helper currently returns a raw `Buffer` or `Blob` representing the data payload of a data URI. This is insufficient for callers that need to know the MIME type or other parameters (like `charset`) encoded in the URI without re-parsing the string themselves.

`fromDataURI` should be updated to return an object containing both the data and its associated metadata. The new return structure should be:

```javascript
{
  data: Buffer | Blob | null,
  mimeType: string,
  parameters: Object,
  isBase64: boolean
}
```

The parsing logic should be improved to handle complex data URIs:
- The `mimeType` should default to `text/plain` if omitted.
- `parameters` should be a map of key-value pairs found in the metadata section (e.g., `data:text/html;charset=utf-8,...` results in `{charset: 'utf-8'}`).
- If a parameter has no value (e.g., `data:text/plain;foo,...`), it should be stored as `true` in the parameters object.
- Keys and the `base64` flag should be treated case-insensitively.
- If the URI is malformed (e.g., missing the data-separating comma), it should throw an `AxiosError` with code `ERR_INVALID_URL`.

A new option `noData` should be supported in the `options` argument. When `noData` is true, the helper should skip decoding the body and return `null` for the `data` field, while still returning all metadata.

The HTTP adapter (`lib/adapters/http.js`) must be updated to accommodate this change by extracting the `data` property from the object returned by `fromDataURI`.

**Files to modify**: lib/adapters/http.js, lib/helpers/fromDataURI.js