Add `version: int = 1` and `on_version_mismatch: typing.Callable[[dict, int, int], dict] | None = None` parameters to `SessionMiddleware.__init__`, storing them as instance attributes.

In `__call__`, after deserializing the cookie payload, pop the `"_v"` key from the dict (defaulting to `0` if absent) before setting `scope["session"]`. If the extracted version differs from `self.version`: call `on_version_mismatch(data, current_v, self.version)` if provided, otherwise reset to `{}`. The `"_v"` key must never appear in the session dict exposed to the app. When writing the cookie, inject `"_v": self.version` into a copy of `scope["session"]` before encoding — don't mutate the live session dict.

- Old cookies with no `_v` key must be treated as version `0` (so mismatches against version `1` trigger migration/clear).
- `initial_session_was_empty` should be `not session_data` after version resolution (an empty dict from a mismatch means the session was effectively empty).

Files: `starlette/middleware/sessions.py`, `starlette/requests.py`
