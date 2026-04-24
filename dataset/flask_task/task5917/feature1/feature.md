**Title**: Fix provide_automatic_options override behavior

**Pull Request Details**

**Description**:
This change ensures that the `provide_automatic_options` parameter or attribute correctly enables automatic `OPTIONS` responses even when the global `PROVIDE_AUTOMATIC_OPTIONS` configuration is disabled. It also includes minor documentation corrections and test cleanups.

**Technical Background**:
Flask allows developers to control whether the framework automatically handles HTTP `OPTIONS` requests for a route. This can be configured globally via the `PROVIDE_AUTOMATIC_OPTIONS` setting or overridden per-route using a view function attribute or a parameter in `add_url_rule`. Prior to this fix, the per-route override only worked for disabling the feature; if the global setting was `False`, setting it to `True` on a specific view failed to add `OPTIONS` to the allowed methods.

**Solution**:
The logic in `add_url_rule` within `src/flask/sansio/app.py` was refactored to properly prioritize the `provide_automatic_options` value. The implementation now checks for a local override (either passed as an argument or set as a view function attribute) before falling back to the global configuration. If the resulting value is `True`, `OPTIONS` is explicitly added to the route's required methods.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/sansio/app.py`