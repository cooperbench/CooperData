You need to update `fromDataURI` in `lib/helpers/fromDataURI.js`. Two things need to change together:

- **Regex**: Replace `DATA_URL_PATTERN` so it independently captures the media type (`[^/]+\/[^;]+`), a parameters string (repeated `;key=value` segments), the `base64` flag, and the data body — in that order. The current pattern collapses them and won't let you extract charset.
- **Logic**: After parsing the regex groups, split the params string on `;` to build a `params` map and read `params.charset` (default `'utf-8'`). If `options.targetCharset` is set and differs (case-insensitively) from the source charset, decode the buffer with `TextDecoder(sourceCharset)` and re-encode with `Buffer.from(decoded, targetCharset)`; wrap any failure in an `AxiosError` with code `AxiosError.ERR_BAD_OPTION`. For the Blob path, reconstruct the MIME type string from `mediaType` + all original params, replacing the `charset` value with `targetCharset` (or the source charset if no target was given).

The transcoding error must throw an `AxiosError` (not a plain `Error`) with `.code === AxiosError.ERR_BAD_OPTION`. The Blob's `.type` must contain `charset=<targetCharset>` when a target is requested.

File: `lib/helpers/fromDataURI.js`
