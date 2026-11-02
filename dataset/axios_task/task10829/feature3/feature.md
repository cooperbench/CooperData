**Title**: fromDataURI should support charset detection and conversion

The `fromDataURI` helper currently parses Data URIs into Buffers or Blobs but ignores any `charset` parameters defined in the URI's media type section. It also lacks the ability to transcode the data to a specific target encoding.

`fromDataURI` should be updated to support a `targetCharset` option within its `options` argument. 

- **Charset Detection**: The utility should parse the media type parameters of the Data URI to identify the `charset`. If no charset is specified, it should default to `utf-8`.
- **Transcoding**: If `options.targetCharset` is provided and differs from the source charset, the data should be transcoded to the target encoding. 
- **Blob Metadata**: When `asBlob` is true, the resulting Blob's `type` should keep the original media type and all of its original parameters, with the value of an existing `charset` parameter replaced by `targetCharset` when one is requested. A `charset` parameter is only present if the URI declared one or a `targetCharset` was requested, so a URI that declares no charset and is read without a `targetCharset` keeps its type unchanged (e.g. `fromDataURI('data:application/octet-stream;base64,MTIz', true)` still yields a Blob of type `application/octet-stream`).
- **Error Handling**: If transcoding fails due to an unsupported or invalid charset, the function should throw an `AxiosError` with the code `ERR_BAD_OPTION`.

```javascript
// Example: Transcoding ISO-8859-1 data to UTF-8
const uri = 'data:text/plain;charset=iso-8859-1;base64,6Q=='; // 'é'
const buffer = fromDataURI(uri, false, { targetCharset: 'utf-8' });
// buffer now contains the UTF-8 representation of 'é' (0xC3 0xA9)

// Example: Blob type preservation
const blob = fromDataURI(uri, true, { targetCharset: 'utf-16le' });
// blob.type should be 'text/plain;charset=utf-16le'
```

The internal regular expression used to parse the Data URI should be robust enough to independently capture the media type, the parameters string (containing potential charsets), the base64 flag, and the data payload.

**Files to modify**: lib/helpers/fromDataURI.js