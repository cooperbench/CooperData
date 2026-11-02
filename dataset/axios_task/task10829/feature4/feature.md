**Title**: Support decompression in fromDataURI

The `fromDataURI` helper currently parses basic data URIs but does not handle URI parameters or compressed payloads. It should be updated to support automatic decompression when a `compression` parameter is present in the data URI.

`fromDataURI` should now support the following:

- **Compression Handling**: If the data URI contains a `compression` parameter (e.g., `data:text/plain;compression=gzip;base64,...`), the helper should automatically decompress the payload using the specified algorithm. Supported algorithms are `gzip` and `deflate`.
- **Decompression Option**: A new `decompress` property should be supported in the `options` argument. It should default to `true`. If explicitly set to `false`, decompression should be skipped even if the `compression` parameter is present.
- **MIME Type Cleanup**: When `asBlob` is true and decompression occurs, the `compression` parameter should be removed from the resulting Blob's `type` string to accurately reflect the state of the decompressed data. Other parameters should be preserved.
- **Error Handling**: 
    - If an unsupported compression algorithm is specified, it should throw an `AxiosError` with code `ERR_BAD_OPTION` whose message contains `Unsupported compression` followed by the offending algorithm name.
    - If decompression fails (e.g., due to corrupted data), it should throw an `AxiosError` with code `ERR_BAD_OPTION` whose message contains `Decompression failed` along with the underlying failure message.

```javascript
// Example usage
const uri = 'data:text/plain;compression=gzip;base64,H4sIAAAAAAAA/8tIzcnJVyjPL8pJAQCFEUoNCwAAAA==';

// Should return decompressed Buffer/Blob "hello world"
const buffer = fromDataURI(uri, false); 

// Should return compressed Buffer if decompress is disabled
const compressed = fromDataURI(uri, false, { decompress: false });
```

**Files to modify**: lib/helpers/fromDataURI.js