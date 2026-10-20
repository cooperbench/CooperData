**Title**: provide_automatic_options should override global configuration

In Flask, the `OPTIONS` method is automatically added to routes to handle pre-flight requests. This behavior is controlled globally by `app.config["PROVIDE_AUTOMATIC_OPTIONS"]` (defaulting to `True`) and can be overridden per-route via the `provide_automatic_options` parameter in `add_url_rule()` or the `provide_automatic_options` attribute on the view function.

Currently, the override logic is flawed. If `PROVIDE_AUTOMATIC_OPTIONS` is set to `False` in the application configuration, setting `provide_automatic_options=True` on a specific route fails to enable the automatic `OPTIONS` response. The logic effectively allows for disabling the feature when it is globally enabled, but does not allow for enabling it when it is globally disabled.

`add_url_rule` should be updated to ensure that explicit overrides are respected regardless of the global default:
1. If `provide_automatic_options` is explicitly passed as an argument to `add_url_rule`, that value should be used.
2. If the argument is `None`, the `provide_automatic_options` attribute on the view function should be checked.
3. If both are `None`, the behavior should fall back to the value of `app.config["PROVIDE_AUTOMATIC_OPTIONS"]`, but only when `OPTIONS` is not already one of the route's declared methods. A route that declares `OPTIONS` itself and gives no explicit override keeps answering `OPTIONS` requests with its own view rather than the automatic response.
4. If the resolved value is `True`, `OPTIONS` should be added to the route's supported methods.

```python
app.config["PROVIDE_AUTOMATIC_OPTIONS"] = False

# This route should now support OPTIONS because of the explicit override
@app.route("/", provide_automatic_options=True)
def index():
    return "Hello"
```

**Files to modify**: src/flask/sansio/app.py