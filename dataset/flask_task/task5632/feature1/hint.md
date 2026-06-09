Two changes needed. In `src/flask/app.py`, add `"SECRET_KEY_FALLBACKS": None` to the default config dict alongside `SECRET_KEY`. In `src/flask/sessions.py`, update `get_signing_serializer` to build a list of keys starting with `app.secret_key`, then extending with `app.config["SECRET_KEY_FALLBACKS"]` if it's set, and pass that list as the first argument to `URLSafeTimedSerializer` instead of passing `app.secret_key` directly. The `signer_kwargs` dict can be inlined; no other logic changes.

Files: `src/flask/app.py`, `src/flask/sessions.py`
