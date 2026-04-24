**Title**: Add automatic_methods parameter to add_url_rule

**Pull Request Details**

**Description**:
This change introduces the `automatic_methods` parameter to the `add_url_rule` method and view function attributes. It allows developers to specify HTTP methods that Flask should handle automatically for a given route, including forcing automatic `OPTIONS` responses.

**Technical Background**:
Flask has historically handled certain HTTP methods like `OPTIONS` and `HEAD` automatically. While `provide_automatic_options` allowed toggling automatic `OPTIONS` handling, there was no generic way to define a set of methods that a view function should support automatically without explicitly implementing logic for them within the function. This update provides a more flexible mechanism to declare these methods, ensuring consistency across routing configuration.

**Solution**:
The `add_url_rule` method (and the `@app.route` decorator) now accepts an `automatic_methods` iterable. Methods provided here are added to the route's required methods. If "OPTIONS" is included in this list, Flask automatically sets `provide_automatic_options` to `True` (unless explicitly overridden). The implementation also checks for an `automatic_methods` attribute on the view function itself, allowing for decorator-based configuration.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/sansio/app.py`