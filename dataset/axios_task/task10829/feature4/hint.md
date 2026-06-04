Modify `fromDataURI` in `lib/helpers/fromDataURI.js`. The existing regex only captures MIME type, an optional `base64` marker, and the body — you need to replace it with one that also captures a params segment (the semicolon-delimited `key=value` pairs between the MIME type and `base64`). Import `zlib` at the top of the file.

Key requirements:
- Parse the params segment into a key/value map; look for a `compression` key.
- If `compression` is present and `options.decompress !== false` (default `true`), decompress using `zlib.gunzipSync` for `gzip` or `zlib.inflateSync` for `deflate`.
- An unsupported algorithm must throw an `AxiosError` with code `ERR_BAD_OPTION` and a message containing `"Unsupported compression"`. Decompression failure must throw an `AxiosError` with code `ERR_BAD_OPTION` and a message starting with `"Decompression failed"`. Both the unsupported-algorithm throw and any zlib error should be caught in the same try/catch block so the outer error always surfaces as `ERR_BAD_OPTION`.
- When `asBlob` is true and decompression ran, reconstruct the Blob `type` string from MIME type + remaining params, omitting the `compression` entry.

File: `lib/helpers/fromDataURI.js`
