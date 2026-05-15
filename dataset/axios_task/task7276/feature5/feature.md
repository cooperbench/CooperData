**Title**: settle() should support custom error classes via config

Currently, when a response fails the `validateStatus` check, the `settle` utility always rejects the promise with a standard `AxiosError`. This prevents consumers from using domain-specific error types for HTTP failures without manually catching and re-throwing.

The request configuration should support an `errorClass` option. When provided, this class should be used to create the rejection error instead of the default `AxiosError`. The custom class constructor will be called with the standard Axios error parameters: 
1. `message` (string)
2. `code` (string, e.g., `ERR_BAD_REQUEST` or `ERR_BAD_RESPONSE`)
3. `config` (object)
4. `request` (object)
5. `response` (object)

If no `errorClass` is specified in the config, or if the response lacks a configuration object entirely, the rejection should fall back to using `AxiosError`.

```javascript
// Example usage
const config = {
  errorClass: MyCustomError,
  validateStatus: (status) => status === 200
};

// If response.status is 400, the promise should reject 
// with an instance of MyCustomError.
```

**Files to modify**: lib/core/settle.js