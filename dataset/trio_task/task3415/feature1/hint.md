This is a maintenance task touching several small, independent spots across the codebase:

- `docs-requirements.txt` and `test-requirements.txt`: bump pinned versions — `attrs` to 26.1.0, `cryptography` to 46.0.6, `mypy` to 1.20.0, `pygments` to 2.20.0, `requests` to 2.33.1, `tomli` to 2.4.1, `python-discovery` to 1.2.1, `types-docutils` to 0.22.3.20260322.
- `src/trio/_core/_local.py` → `RunVar.get`: remove the two `# type: ignore[return-value]` comments (and the explanatory comment referencing mypy issue 15553) from the `default` and `self._default` return lines — Mypy 1.20 no longer requires them.
- `src/trio/_path.py` → `Path.as_uri`: change `pathlib.Path.as_uri(self)` to `pathlib.PurePath.as_uri(self)`, and add a `# TODO: only allow this for Python <3.19.` comment above the method. The `test_as_uri` test also gets an `@pytest.mark.xfail` for `sys.version_info >= (3, 14)`.
- `src/trio/_socket.py`: in the `else` branch (non-Windows), change `TypeT: TypeAlias = _stdlib_socket.socket | int` to `TypeT: TypeAlias = _stdlib_socket.SocketKind | int`.
- `src/trio/_util.py` → `name_asyncgen`: add `# type: ignore[union-attr]` on the `agen.ag_frame.f_globals["__name__"]` line, and a comment explaining that `ag_frame` can be `None` but `AttributeError` is already caught.
- `src/trio/_tests/test_exports.py` → `_ensure_mypy_cache_updated`: add `"--no-fixed-format-cache"` and `"--no-sqlite-cache"` flags to the mypy subprocess call.

Files: `docs-requirements.txt`, `test-requirements.txt`, `src/trio/_core/_local.py`, `src/trio/_path.py`, `src/trio/_socket.py`, `src/trio/_util.py`, `src/trio/_tests/test_exports.py`, `src/trio/_core/_tests/test_asyncgen.py`
