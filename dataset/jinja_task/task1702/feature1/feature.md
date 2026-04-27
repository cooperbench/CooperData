**Title**: BlockReference should use the environment's concat method

In Jinja2, the `NativeEnvironment` is designed to return native Python types (integers, lists, etc.) instead of strings when a template result matches a Python type. However, when a block is called manually in a template using the `self` variable (e.g., `{{ self.my_block() }}`), the result is currently always coerced to a string.

This happens because the `BlockReference` implementation in the runtime uses a hardcoded string concatenation function. It should instead use the `concat` method provided by the current `Environment`. This ensures that in a `NativeEnvironment`, block calls return native types if appropriate, matching the behavior of top-level template rendering and macro calls.

This affects both synchronous and asynchronous block calls. When a block is invoked via `self`, the runtime should look up the `concat` method on the environment associated with the current context to assemble the block's content.

```python
from jinja2.nativetypes import NativeEnvironment

env = NativeEnvironment()
t = env.from_string("{% block b %}1{% endblock %}{{ self.b() }}")

# Currently, this might return "11" (string) because self.b() 
# returns "1" (string) regardless of the environment type.
# It should return 11 (int) because self.b() should return 1 (int).
assert t.render() == 11 
```

**Files to modify**: src/jinja2/runtime.py