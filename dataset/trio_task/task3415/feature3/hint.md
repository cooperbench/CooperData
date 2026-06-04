Five loosely-coupled changes across four files:

- `src/trio/_core/_local.py` — add an `on_get: Callable[[T], None] | None = None` keyword-only parameter to `RunVar.get()`. Call it with the resolved value before returning, regardless of whether the value came from the run context, the call-site default, or the instance default. Also add a `peek()` method that returns the current value (or `self._default`) without invoking any callback and without raising `LookupError` — just catch both `AttributeError` and `KeyError` and fall back to `self._default`.

- `src/trio/_path.py` — replace the `_wrap_method_path_iterable` assignments for `glob`/`rglob` with hand-written async generator methods. Each should run the synchronous glob in a thread (collect the full list with `run_sync`), then `yield self.__class__(p)` followed by `await trio.lowlevel.checkpoint()` for each result. Fix `as_uri()` so it first resolves the path to absolute via `os.path.abspath(os.fspath(self))` before calling the stdlib `as_uri()`.

- `src/trio/_socket.py` — add `socket.SocketKind` to the `TypeT` alias, and add a top-level `from_fd_simple(fd: int) -> SocketType` function that delegates to `socket(fileno=fd)`.

- `src/trio/socket.py` — export `from_fd_simple` in the public re-export block alongside `fromfd`.

- `src/trio/_util.py` — in `name_asyncgen`, change the module string to `f"{module}:{agen.ag_code.co_firstlineno}"` so the output includes the generator's first line number.

Files: `src/trio/_core/_local.py`, `src/trio/_path.py`, `src/trio/_socket.py`, `src/trio/socket.py`, `src/trio/_util.py`
