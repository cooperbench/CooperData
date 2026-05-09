**Title**: Add configuration and route parameter to control automatic HEAD response handling

Flask automatically adds the `HEAD` method to routes that define `GET` but not `HEAD`. This behavior should be configurable globally and on a per-route basis, similar to how `OPTIONS` is handled.

A new configuration key `PROVIDE_AUTOMATIC_HEAD` is added to the app, defaulting to `True`.

The `add_url_rule` method (and the `@app.route` decorator) now accepts a `provide_automatic_head` boolean parameter. The priority for determining if a route should automatically handle `HEAD` is:
1. The `provide_automatic_head` argument passed to the route registration.
2. The `provide_automatic_head` attribute on the view function.
3. The `PROVIDE_AUTOMATIC_HEAD` app configuration.

If this setting is `True`, and the route handles `GET` but not `HEAD`, `HEAD` is added to the rule's methods. If this setting is `False`, `HEAD` is removed from the rule's methods (unless it was explicitly included in the `methods` argument during registration).

```python
app.config["PROVIDE_AUTOMATIC_HEAD"] = False

@app.route("/get-only")
def get_only():
    return "No HEAD here"

@app.route("/get-with-head", provide_automatic_head=True)
def get_with_head():
    return "HEAD enabled for this route"
```

**Files to modify**: src/flask/app.py, src/flask/sansio/app.py, src/flask/sansio/scaffold.py