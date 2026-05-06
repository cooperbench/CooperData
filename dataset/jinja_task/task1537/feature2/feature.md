**Title**: NativeEnvironment should support a custom result conversion function

`NativeEnvironment` currently uses `ast.literal_eval` to convert the rendered template string into a native Python type. This behavior is hardcoded, making it difficult to use alternative parsers like `json.loads` or custom logic for specific string patterns.

`NativeEnvironment` should accept a `native_result_func` keyword argument in its constructor. This callable should take a string and return a Python object. If provided, `native_concat` should use this function to process the final concatenated string instead of the default `ast.literal_eval`. 

If the custom function raises a `ValueError`, `SyntaxError`, or `MemoryError`, the environment should catch the exception and return the raw string, matching the existing fallback behavior of the default parser. This custom conversion must be supported in both synchronous and asynchronous rendering paths (`render` and `render_async`).

```python
def custom_parser(value):
    if value == "None":
        return None
    return json.loads(value)

env = NativeEnvironment(native_result_func=custom_parser)
# Should use custom_parser instead of literal_eval
result = env.from_string('{"a": 1}').render() 
```

The `native_concat` utility function should be updated to accept an optional `env` parameter to access this configuration during the concatenation and conversion process.

**Files to modify**: src/jinja2/nativetypes.py