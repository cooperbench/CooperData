**Title**: Track session access and modification in SessionMiddleware

`SessionMiddleware` currently sends a `Set-Cookie` header on every response as long as the session is non-empty. This behavior can cause race conditions where a slow, read-only request clobbers a newer session cookie from a concurrent write request. It also fails to signal to caches that the response varies based on the session cookie.

The session object in `scope["session"]` should be changed from a plain `dict` to a specialized dictionary subclass that tracks whether it has been accessed or modified during a request.

This subclass should be named `Session` and be importable as `from starlette.middleware.sessions import Session`. Like `dict`, it is constructible from an optional mapping (e.g. `Session({"a": "1"})`), and it exposes two public boolean attributes, `accessed` and `modified`, which are both `False` on a newly constructed instance.

**Tracking Behavior**:
- **Accessed**: The session should be marked as accessed whenever the `.session` property is read on a `Request` or `HTTPConnection`.
- **Modified**: The session should be marked as modified whenever its contents change. This includes:
    - Standard write operations: `__setitem__`, `__delitem__`, `clear`, `update`.
    - Conditional operations: `pop` and `setdefault` should only mark the session as modified if the dictionary's contents actually change.
- Marking a session as modified should also implicitly mark it as accessed.

**Middleware Behavior**:
- **`Vary` Header**: If the session was accessed during the request, the middleware should add `Vary: Cookie` to the response headers to ensure proper caching behavior by proxies and CDNs.
- **`Set-Cookie` Header**: The middleware should only send the `Set-Cookie` header if the session has been modified. 
    - If the session is modified and non-empty, it should persist the data.
    - If the session is modified and empty (and was not empty at the start of the request), it should send the "null" expiration cookie to clear the session.
    - If the session was accessed but not modified, no `Set-Cookie` header should be sent, even if the session contains data.

**Files to modify**: starlette/middleware/sessions.py, starlette/requests.py