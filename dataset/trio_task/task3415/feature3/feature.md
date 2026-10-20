**Title**: Enhancements to RunVar, Path, and Socket APIs

`trio.lowlevel.RunVar` should be enhanced with a `peek()` method and an `on_get` callback in `get()`. `RunVar.get(default=..., *, on_get=None)` should accept an optional `on_get` callable that is invoked with the value being returned (regardless of whether that value came from the run context or a default). `RunVar.peek()` should return the current value or default without raising `LookupError` and without triggering any callbacks.

`trio.Path` should update its globbing and URI behavior. `Path.glob()` and `Path.rglob()` should be async generators yielding `trio.Path` objects. They should yield results as they arrive and perform a `trio.lowlevel.checkpoint()` after each yield to ensure task fair-sharing. `Path.as_uri()` should return a URI for the absolute path, even if the `Path` object was initialized with a relative path.

`trio.socket` should include a new helper `from_fd_simple(fd)` to create a Trio socket directly from an integer file descriptor. Unlike the existing `trio.socket.fromfd`, it should take ownership of the given descriptor instead of duplicating it, so the returned socket's `fileno()` is equal to `fd`, and its family, type, and protocol are inferred from the descriptor itself. The internal `TypeT` alias used for socket types should also be updated to support `socket.SocketKind`.

`trio._util.name_asyncgen` should include the first line number of the generator in its output (e.g., `module:lineno`) to improve identification of generators during debugging.

**Files to modify**: src/trio/_core/_local.py, src/trio/_path.py, src/trio/_socket.py, src/trio/_util.py, src/trio/socket.py