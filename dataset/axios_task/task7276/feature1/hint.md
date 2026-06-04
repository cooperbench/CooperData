In `settle()`, replace the array-index trick `[ERR_BAD_REQUEST, ERR_BAD_RESPONSE][Math.floor(status / 100) - 4]` with an explicit ternary: status codes in the 400–499 range must produce `AxiosError.ERR_BAD_REQUEST`; everything else (5xx, 3xx, 2xx, 6xx+) must produce `AxiosError.ERR_BAD_RESPONSE`. The error message must stay exactly `'Request failed with status code ' + response.status`. The rest of the `AxiosError` constructor arguments (`response.config`, `response.request`, `response`) remain unchanged.

File: `lib/core/settle.js`
