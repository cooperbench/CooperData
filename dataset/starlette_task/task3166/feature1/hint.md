Add a `Session` class at the bottom of `sessions.py` that subclasses `dict[str, Any]` and carries two instance flags: `accessed` and `modified` (both start `False`). The class needs a `mark_accessed()` method and a `mark_modified()` method — the latter must also set `accessed = True`. Override `__setitem__`, `__delitem__`, `clear`, and `update` to always call `mark_modified()`. For `pop`, only set `modified` if the key is actually present before the call (don't call `mark_modified` unconditionally). For `setdefault`, only call `mark_modified()` if the key is not already in the dict.

In `__call__`, replace every `scope["session"] = {}` / `scope["session"] = json.loads(...)` with `Session(...)` equivalents. In `send_wrapper`, pull the session into a local variable, then:
- If `session.accessed`, call `headers.add_vary_header("Cookie")`.
- Gate the `Set-Cookie` branches on `session.modified` (not just truthiness of the dict).

In `requests.py`, update the `session` property on `HTTPConnection` to call `session.mark_accessed()` (with a `hasattr` guard so custom middleware implementations don't break) before returning.

Files: `starlette/middleware/sessions.py`, `starlette/requests.py`
