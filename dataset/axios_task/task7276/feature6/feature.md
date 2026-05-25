**Title**: settle() should support custom error messages via errorMessageGenerator

Currently, when a request is rejected by the `settle` function because the status code fails validation, the resulting `AxiosError` always uses a hardcoded message: `Request failed with status code [status]`.

The `settle` function should be updated to allow for dynamic error messages via a new `errorMessageGenerator` property in the request config. When this property is provided as a function, it should be invoked with the `response` object to determine the error message string.

If `errorMessageGenerator` is not a function or is not provided, the logic should fall back to the existing default message. Additionally, the implementation should handle cases where the `response.config` object might be missing or undefined without throwing an error.

```javascript
// Example usage in config
const config = {
  errorMessageGenerator: (res) => `Error ${res.status}: ${res.data.message}`,
  validateStatus: (status) => status < 400
};
```

**Files to modify**: lib/core/settle.js