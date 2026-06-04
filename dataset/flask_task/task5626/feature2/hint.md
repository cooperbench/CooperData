In `src/flask/wrappers.py`, the `Request` class has a read-only `max_content_length` property that just delegates to `current_app.config["MAX_CONTENT_LENGTH"]`. You need to make it writable per-request by adding a class-level `_max_content_length: int | None = None` attribute and a `@max_content_length.setter` that stores the value there. Update the getter to check `self._max_content_length` first (returning it if not `None`), then fall back to the app config, and if there's no app context, fall back to `super().max_content_length` rather than returning `None`.

Key requirements:
- The setter must accept `int | None` and store the value in `_max_content_length`.
- The getter priority order: instance override → app config → werkzeug base class (not hardcoded `None`).
- Setting `request.max_content_length` inside a view must be enforced when the request body is subsequently read (Werkzeug handles this automatically once the property returns the right value).

File: `src/flask/wrappers.py`
