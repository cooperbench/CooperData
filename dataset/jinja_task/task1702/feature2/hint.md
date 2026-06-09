All changes live in the `BlockReference` class in `src/jinja2/runtime.py`. You need to do three things:

- Add two read-only properties: `has_parent` (bool) returns `True` when `self._depth + 1 < len(self._stack)`, and `depth` (int) returns `self._depth`. The existing `super` property's guard should delegate to `has_parent`.
- Update `__call__` to accept `**kwargs`. When kwargs are non-empty, derive a new context via `self._context.derived(kwargs)` and pass that derived context (instead of `self._context`) to the block stack call.
- Do the same for `_async_call`: add `**kwargs`, derive context when kwargs are present, and use it in the async comprehension.

`has_parent` must return `False` (not an `Undefined`) when there is no parent block, and `depth` must return `0` at the outermost level.

File: `src/jinja2/runtime.py`
