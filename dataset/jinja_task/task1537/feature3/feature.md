**Title**: NativeEnvironment should support disabling automatic literal evaluation

`NativeEnvironment` currently always attempts to evaluate rendered results as Python literals using `ast.literal_eval`. For example, `{{ 1 + 1 }}` returns the integer `2` instead of the string `"2"`. While this is the primary purpose of `NativeEnvironment`, there are cases where a user may want to preserve the string output even if it happens to look like a Python literal.

`NativeEnvironment` should accept a new keyword argument `eval_native_types`, which defaults to `True`. When set to `False`, the environment should skip the evaluation step for strings. 

The behavior should be as follows:
1. If the result of a template is a single value that is already a native type (e.g., a list passed directly via `{{ value }}`), it should be returned as-is.
2. If the result is a string or a concatenation of multiple values, and `eval_native_types` is `False`, the result should be returned as a string without attempting to parse it into a Python type.
3. If `eval_native_types` is `True` (default), the legacy behavior of attempting `literal_eval` on the result remains.

The `native_concat` utility function should be updated to accept an optional `env` parameter to facilitate this check during the rendering process in `NativeTemplate.render` and `NativeTemplate.render_async`.

```python
from jinja2.nativetypes import NativeEnvironment

# Default behavior
env = NativeEnvironment()
assert env.from_string("{{ 1 + 1 }}").render() == 2

# Disabled evaluation
env = NativeEnvironment(eval_native_types=False)
assert env.from_string("{{ 1 + 1 }}").render() == "2"
assert env.from_string("{{ '[1, 2]' }}").render() == "[1, 2]"
```

**Files to modify**: src/jinja2/nativetypes.py