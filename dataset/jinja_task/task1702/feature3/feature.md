**Title**: BlockReference should support arguments and expose metadata properties

Currently, `BlockReference` objects (accessible via `self.block_name` or `super()` in templates) can only be called without arguments and only expose the block name as a public attribute. This limits the ability to pass dynamic data into blocks when they are manually invoked or when using `NativeEnvironment`.

`BlockReference` should expose the following read-only properties:
- `name`: The name of the block.
- `context`: The `Context` object in which the block is executed.
- `env`: The `Environment` associated with the block's context.

`BlockReference.__call__` (and its async counterpart) should accept arbitrary positional and keyword arguments. These arguments should be used to create a derived context for the block's execution:
- The first positional argument should be mapped to the variable `caller`.
- Any subsequent positional arguments should be mapped to a tuple named `block_args`.
- Keyword arguments should be mapped to their respective names in the block's scope.
- If `caller` or `block_args` are provided as both positional and keyword arguments, a `TypeError` should be raised. Mirroring Python's own duplicate-argument wording, its message must contain `got multiple values for argument 'caller'` or `got multiple values for argument 'block_args'` respectively.

Additionally, the block execution should use the environment's `concat` method instead of the global utility. This ensures that `NativeEnvironment` correctly preserves and returns native types when a block reference is called (e.g., when calling `super()` or `self.block()`).

```jinja
{# Example usage in a template #}
{% block my_block %}
  {{ caller }} | {{ block_args[0] }} | {{ extra }}
{% endblock %}

{{ self.my_block("Arg1", "Arg2", extra="Arg3") }}
{# Should output: Arg1 | Arg2 | Arg3 #}
```

**Files to modify**: src/jinja2/runtime.py