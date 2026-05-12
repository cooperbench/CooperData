**Title**: SessionMiddleware should support an idle timeout

`SessionMiddleware` currently supports `max_age` for absolute session expiration, but it does not have a mechanism to expire sessions based on inactivity (idle timeout).

`SessionMiddleware` should accept an optional `idle_timeout` parameter (integer seconds). When this is set, the middleware should manage a `_last_activity` timestamp within the session data to track usage.

- **Expiration**: When a request is processed, if the session contains a `_last_activity` timestamp and the duration since that timestamp exceeds `idle_timeout`, the session should be cleared.
- **Persistence**: For active or new sessions, the `_last_activity` timestamp must be updated to the current time.
- **Optimization**: To prevent excessive "Set-Cookie" headers and cookie churn, the `_last_activity` timestamp should only be updated in the session (triggering a cookie refresh) if a significant interval has passed since the last recorded activity (e.g., 10% of the `idle_timeout` value).

The `_last_activity` key will be visible to the underlying application within the session dictionary.

```python
from starlette.middleware.sessions import SessionMiddleware

# Session expires after 10 minutes of inactivity
app = SessionMiddleware(app, secret_key="secret", idle_timeout=600)
```

**Files to modify**: starlette/middleware/sessions.py