**Title**: Block execution tracking and recursion depth limiting

Jinja currently does not track which blocks are explicitly called via `BlockReference` (e.g., `{{ self.my_block() }}` or `{{ super() }}`), nor does it provide a mechanism to limit the recursion depth of such calls. This can lead to stack overflows in templates with recursive block definitions.

The `Context` class should be updated to track block execution metadata:
- `blocks_executed`: A list of block names that have been invoked. This list should be shared across derived contexts so it reflects the full history of the current template render.
- `block_call_depth`: An integer tracking the current nesting level of block calls.

When a block is invoked through a `BlockReference`, the system should:
1. Check if `environment.max_block_depth` is set. If the current `block_call_depth` meets or exceeds this limit, raise a `TemplateRuntimeError` whose message reads `Maximum block depth exceeded (max N)`, where `N` is the configured limit.
2. Increment the `block_call_depth` for the duration of that block's execution.
3. Append the block's name to `blocks_executed`.
4. Create a derived context for the block execution that includes any provided variables.

`BlockReference.__call__` and its asynchronous counterpart should now accept `**kwargs`. These arguments should be passed into the block's local scope via the derived context.

Note that the initial rendering of a block as the template engine encounters it in the flow is not considered a "call" and should not be tracked in `blocks_executed` or increment the depth counter. Only explicit invocations via the block's reference trigger this behavior.

```python
# Example of expected behavior in a template
# {% block loop %}
#   {{ self.loop() }}
# {% endblock %}

# If env.max_block_depth = 5, the 6th call to self.loop() 
# should raise TemplateRuntimeError.
```

**Files to modify**: src/jinja2/runtime.py