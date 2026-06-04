All changes live in `FlaskClient` in `src/flask/testing.py`. You need to:

- Add three new instance attributes in `__init__`: `preserve_context_labels = True` (bool), `_labeled_contexts: dict[str, Any] = {}`, and `_current_label: str | None = None`. Also change `_new_contexts` from `list[ContextManager]` to `list[tuple[ContextManager, str | None]]` so each stored context carries its label.
- Add a `get_context(self, label: str)` method that does a plain `return self._labeled_contexts[label]` — the `KeyError` from a missing key is the intended behavior.
- In `open()`, add `context_label: str | None = None` as a parameter. At the top of the existing context-cleanup block, call `self._labeled_contexts.clear()`. Set `self._current_label = context_label` before calling `super().open(...)` and restore the old value in a `finally` block.
- In `_make_environ_base` (or wherever `werkzeug.debug.preserve_context` is set), replace the direct `.append` assignment with a small wrapper that appends `(cm, self._current_label)` to preserve the label alongside the context manager.
- When draining `_new_contexts` after the super call, iterate (don't pop one-at-a-time), enter each context manager, and if `preserve_context_labels` is `True` and the label is not `None`, store the returned context object in `_labeled_contexts[label]` — last write wins, which handles redirect chains.
- Clear `_labeled_contexts` in `__exit__` as well so labels don't survive the `with` block.

Key behavioral requirements: `get_context` raises `KeyError` for unknown labels; labels are cleared at the start of each new `open()` call (not just at exit), so a label from request N is gone once request N+1 starts; `preserve_context_labels = False` suppresses storage even when a `context_label` argument is passed; in a redirect chain with `follow_redirects=True`, the last context in the chain is what the label maps to.

File: `src/flask/testing.py`
