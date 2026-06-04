All changes go in `fromDataURI` — two spots: the regex at the top and the function body.

- Replace `DATA_URL_PATTERN` with a version that allows optional whitespace around the `base64` marker and the comma, and that tolerates an empty MIME segment (use `[^;]*` instead of `[^;]+` for the capture groups).
- After parsing, trim `match[1]` for the MIME type (guard against `undefined`/falsy before calling `.trim()`), and treat `match[2] === 'base64'` as the boolean `isBase64` flag rather than a truthy string test.
- Pull `maxContentLength` and `forcedMimeType` from `options` at the top of the function. After building the `Buffer`, check `maxContentLength > 0 && buffer.length > maxContentLength` and throw `new AxiosError('Data URI exceeds maxContentLength', 'ERR_DATA_URI_TOO_LARGE')` — that exact message and code are required.
- When returning a `Blob`, use `forcedMimeType || mime` as the type.

File: `lib/helpers/fromDataURI.js`
