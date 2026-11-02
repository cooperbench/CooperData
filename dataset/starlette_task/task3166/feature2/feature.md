**Title**: SessionMiddleware should support an idle timeout

`SessionMiddleware` currently supports `max_age` for absolute session expiration, but it does not have a mechanism to expire sessions based on inactivity (idle timeout).

`SessionMiddleware` should accept an optional `idle_timeout` parameter (integer seconds). When this is set, the middleware should manage a `_last_activity` timestamp within the session data to track usage.

- **Expiration**: When a request is processed, if the session contains a `_last_activity` timestamp and the duration since that timestamp exceeds `idle_timeout`, the session should be cleared. On the request that trips the timeout the application sees the session as an empty dictionary — no fresh `_last_activity` is written for that request — the stale cookie is cleared as usual, and a following request starts a new session.
- **Persistence**: For active or new sessions, the `_last_activity` timestamp must be updated to the current time. The value stored is the number of whole seconds since the Unix epoch as an integer, i.e. `int(time.time())`, looked up through the `time` module on each request (not bound at import time, and not taken from another clock), so that freezing `time.time` freezes the recorded timestamps.
- **Optimization**: To prevent excessive "Set-Cookie" headers and cookie churn, the `_last_activity` timestamp of an existing, non-expired session is only rewritten once at least 10% of `idle_timeout` seconds (rounded down, but never less than one second) have elapsed since the recorded activity; for shorter gaps the stored timestamp is left unchanged, so the application still sees the previous value and no refreshed cookie value is issued.

The `_last_activity` key will be visible to the underlying application within the session dictionary.

```python
from starlette.middleware.sessions import SessionMiddleware

# Session expires after 10 minutes of inactivity
app = SessionMiddleware(app, secret_key="secret", idle_timeout=600)
```

**Files to modify**: starlette/middleware/sessions.py