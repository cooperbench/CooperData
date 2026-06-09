Refactor `fromDataURI` in `lib/helpers/fromDataURI.js` to return an object `{ data, mimeType, parameters, isBase64 }` instead of a raw Buffer/Blob. Replace the single regex with index-based parsing: find the first comma after the `data:` prefix, split everything before it on `;`, treat the first segment as `mimeType` (defaulting to `'text/plain'` when empty), and iterate the remaining segments to build `parameters` (key=value pairs stored with lowercased keys; bare tokens that aren't `base64` stored as `true`). When `options.noData` is truthy, skip decoding entirely and leave `data` as `null`. A missing comma must throw `new AxiosError('Invalid URL', AxiosError.ERR_INVALID_URL)`.

In `lib/adapters/http.js`, the call site currently assigns the return value directly to `convertedData` — change it to capture the result object and then set `convertedData = result.data`.

Parameter values preserve their original casing (e.g. `charset=UTF-8` stores `'UTF-8'`), but parameter keys and the `base64` flag are matched case-insensitively.

Files: `lib/helpers/fromDataURI.js`, `lib/adapters/http.js`
