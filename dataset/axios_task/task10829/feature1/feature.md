**Title**: fromDataURI should be RFC 2397 compliant

The `fromDataURI` helper currently uses a restrictive regex that fails to parse valid RFC 2397 data URIs. Specifically, it often requires a semicolon-terminated media type segment, causing it to reject valid URIs like `data:;base64,MTIz` or `data:application/octet-stream,123`.

The helper should be updated to strictly follow RFC 2397:

- **Media Type & Parameters**: It should support the optional `type/subtype` and any optional `;name=value` parameters. 
- **Blob Type Preservation**: Previously, the helper truncated the media type at the first semicolon, dropping parameters. It should now preserve the full content type string (e.g., `text/plain;charset=utf-8`) in the resulting `Blob.type`.
- **Normalization**: If the media type is omitted but parameters are present (e.g., `data:;charset=utf-8,body`), the media type should default to `text/plain` per RFC 2397 §3.
- **Encoding**: It should correctly distinguish between `;base64` encoded data and URL-encoded raw data. URL-encoded characters (like `%20`) in the body should be decoded correctly when base64 is not specified.
- **Validation**: The helper should throw an `AxiosError` with code `ERR_INVALID_URL` if the URI is malformed (e.g., missing the comma separator). A URI whose protocol is not `data` must keep throwing an `AxiosError` with code `ERR_NOT_SUPPORT` and the message `Unsupported protocol <protocol>`, as it does today.

```javascript
// Examples of URIs that should now be supported:
fromDataURI('data:,hello%20world'); // Minimal URI, URL-encoded
fromDataURI('data:;base64,MTIz');   // Omitted media type with base64
fromDataURI('data:text/plain;charset=utf-8;base64,SGVsbG8='); // Full parameters
```

**Files to modify**: lib/helpers/fromDataURI.js