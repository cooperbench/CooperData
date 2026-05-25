**Title**: Update dependencies and internal type maintenance for Trio

Dependencies in `docs-requirements.txt` and `test-requirements.txt` should be bumped to their latest versions. This includes updating `attrs` to 26.1.0, `cryptography` to 46.0.6, `mypy` to 1.20.0, `requests` to 2.33.1, and other supporting packages like `pygments`, `tomli`, and `types-docutils`.

Several internal modules require updates to satisfy newer type-checking rules or to align with standard library changes:

*   In `src/trio/_core/_local.py`, the `type: ignore[return-value]` markers on the `RunVar.get` method should be removed. These were previously required due to Mypy limitations that are resolved in version 1.20.
*   In `src/trio/_path.py`, the `as_uri` method should delegate to `pathlib.PurePath.as_uri` instead of `pathlib.Path.as_uri`.
*   In `src/trio/_socket.py`, the `TypeT` type alias (used on non-Windows platforms) should be updated to use `_stdlib_socket.SocketKind` instead of `_stdlib_socket.socket`.
*   In `src/trio/_util.py`, the `name_asyncgen` function should include a `type: ignore[union-attr]` when accessing `agen.ag_frame.f_globals`. While `ag_frame` can be `None`, the function already handles the resulting `AttributeError`, but the type checker needs to be silenced for the potential `None` access.

**Files to modify**: docs-requirements.txt, src/trio/_core/_local.py, src/trio/_path.py, src/trio/_socket.py, src/trio/_util.py, test-requirements.txt