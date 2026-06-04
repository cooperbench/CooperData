In `settle()`, the first line directly accesses `response.config.validateStatus`, which throws if `config` is absent. Fix this by defaulting to an empty object: `const config = response.config || {}`, then derive `validateStatus` from `config`.

For `errorData` support, instead of passing the response directly to `reject(new AxiosError(...))`, first construct the error as a variable, then conditionally merge `config.errorData` into it with `Object.assign` — but only when `errorData` is truthy and `typeof errorData === 'object'` (this guards against strings and other primitives). Then call `reject(error)`. A string `errorData` must not merge any properties onto the error object.

File: `lib/core/settle.js`
