**Title**: Add versioning and migration support to SessionMiddleware

`SessionMiddleware` currently lacks a mechanism to track or migrate session data schemas. When an application changes how it stores data in the session, existing cookies may contain incompatible structures, leading to application errors.

`SessionMiddleware` should support an explicit `version` and a hook for handling version mismatches.

- **Configuration**: `SessionMiddleware` should accept a `version` (integer, defaults to `1`) and an optional `on_version_mismatch` callable. The callable should accept the session dictionary, the version found in the cookie, and the target version, returning a migrated dictionary.
- **Persistence**: When writing the session cookie, the middleware should include a version marker (e.g., `_v`) in the signed payload.
- **Loading**:
    - When reading a cookie, the version marker should be extracted. If missing, the version defaults to `0`.
    - If the extracted version matches the configured `version`, the session is loaded normally.
    - If there is a mismatch and `on_version_mismatch` is provided, the middleware should use the result of that callable as the session data.
    - If there is a mismatch and no handler is provided, the session should be cleared (reset to an empty dictionary).
- **Transparency**: The version marker used for persistence must be stripped from the session dictionary before it is exposed to the application via `request.session` or `scope["session"]`. The application should not see or need to manage the internal version key.

```python
def migrate_session(data: dict, current_v: int, target_v: int) -> dict:
    if current_v == 1 and target_v == 2:
        data["username"] = data.pop("user")
    return data

# Example usage
middleware = SessionMiddleware(
    app, 
    secret_key="...", 
    version=2, 
    on_version_mismatch=migrate_session
)
```

**Files to modify**: starlette/middleware/sessions.py, starlette/requests.py