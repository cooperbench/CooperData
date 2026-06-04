In `FlaskClient.__init__`, add a `keep_preserved_contexts = False` attribute alongside the existing `_context_stack` and `_new_contexts` setup. Then add a public `clear_preserved_contexts()` method that calls `self._context_stack.close()` and `self._new_contexts.clear()` — this becomes the single place for teardown.

Three call sites need updating:
- In `open()`, the bare `self._context_stack.close()` that runs before each request should become `if not self.keep_preserved_contexts: self.clear_preserved_contexts()`.
- In `__exit__`, replace the bare `self._context_stack.close()` with `self.clear_preserved_contexts()`.
- The inline loop in `open()` that re-pushes `_new_contexts` can be extracted into a private `_push_contexts(contexts)` helper (the patch does this, and the tests exercise it indirectly, but the exact factoring is up to you as long as the behavior is correct).

`clear_preserved_contexts()` must also be called when entering the context manager (the `__enter__` path already calls it via `clear_preserved_contexts` being the new canonical teardown on exit, so double-check the enter path doesn't need it explicitly — the tests confirm contexts pushed on `_context_stack` before a request are still live when `keep_preserved_contexts=True`, and are exited when the `with client:` block exits).

File: `src/flask/testing.py`
