In `FlaskClient.open()` in `testing.py`, look at the block that re-pushes preserved contexts after a request. The current `while`-loop pops from `self._new_contexts`, which reverses insertion order — so after a redirect chain the first request's context ends up on top instead of the last one's. Replace the pop-loop with a forward iteration over `self._new_contexts` (so contexts are pushed in encounter order), then explicitly clear the list afterwards.

Files: `src/flask/testing.py`, `CHANGES.rst`
