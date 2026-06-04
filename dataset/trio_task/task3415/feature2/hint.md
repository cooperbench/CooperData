Three independent changes across three files:

- **`src/trio/_core/_local.py`** — Update `RunVar.get()` to accept a keyword-only `default_factory: Callable[[], T] | None = None` parameter. When `default_factory` is provided and the var is unset, call it, store the result via `self.set()`, and return it. Passing both `default` and `default_factory` must raise `ValueError` with a message matching `"at most one of default and default_factory"`. Add a `get_or_set(default_factory)` method that delegates to `self.get(default_factory=default_factory)`.

- **`src/trio/_path.py`** — Add two methods to `Path`. `is_relative_to(*other)` should return a bool by calling `self.relative_to(*other)` and catching `ValueError`. `walk(topdown=True, on_error=None, follow_symlinks=False)` should be an async generator that runs `os.walk` in a thread via `run_sync`, yielding `(Path(root), dirs, files)` tuples — `root` must be a `trio.Path` instance. Also fix `as_uri()` to delegate to `self._wrapped_cls(os.fspath(self)).as_uri()` instead of calling `pathlib.Path.as_uri(self)` directly.

- **`src/trio/_util.py`** — In `name_asyncgen`, change the happy-path `module` assignment to `f"{agen.ag_frame.f_globals['__name__']} (at {agen.ag_code.co_filename})"`. The `except` fallback already uses `co_filename`; only the success branch changes.

Files: `src/trio/_core/_local.py`, `src/trio/_path.py`, `src/trio/_util.py`
