All changes go in `Context` and `BlockReference` inside `runtime.py`.

- Add two new attributes to `Context.__init__`: `blocks_executed` (a `List[str]`, initialized to `[]`) and `block_call_depth` (an `int`, initialized to `0`).
- In `Context.derived()`, copy both attributes onto the new context so derived contexts share the same `blocks_executed` list (same object, not a copy) and inherit the current depth value.
- Add a `Context.derived_for_block(name, locals=None)` method that: checks `environment.max_block_depth` (via `getattr` to handle it being unset) and raises `TemplateRuntimeError` with message `"Maximum block depth exceeded (max {N})"` if `block_call_depth >= max_block_depth`; calls `self.derived(locals)` to get a child context; increments `block_call_depth` on the returned context (not `self`); and appends `name` to `self.blocks_executed` before returning.
- Change `BlockReference.__call__` and `_async_call` to accept `**kwargs`, call `self._context.derived_for_block(self.name, kwargs)` to get the execution context, and pass that context (not `self._context`) to the block stack. Use `self._context.environment.concat(...)` instead of the module-level `concat`.
- The error message check is case-insensitive (`'maximum block depth exceeded' in str(...).lower()`), so casing in the message just needs to contain that phrase.
- `block_call_depth` must reflect the depth inside the block (incremented) but restore to the original value after the call returns — this is naturally satisfied since the increment only applies to the derived context, not the caller's context.

File: `src/jinja2/runtime.py`
