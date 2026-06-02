**Title**: Add strict_methods parameter to route registration

Flask's `add_url_rule` (and the `@app.route` decorator) automatically adds certain HTTP methods to a rule. For example, if `GET` is present, `HEAD` is typically added; `OPTIONS` is also added automatically to handle pre-flight requests. Additionally, view functions can define a `required_methods` attribute which Flask merges into the rule's allowed methods.

A new `strict_methods` parameter (boolean) should be added to `add_url_rule` and the `route` decorator. When set to `True`, the rule must use *only* the methods explicitly provided in the `methods` argument. Specifically:
- Automatic addition of `HEAD` and `OPTIONS` is disabled.
- The `required_methods` attribute on the view function is ignored.
- `provide_automatic_options` is effectively forced to `False`.

The `strict_methods` behavior can also be configured by setting a `strict_methods` attribute on the view function itself. The keyword argument passed to the route registration takes precedence over the function attribute. If neither is provided, the behavior defaults to `False` (preserving legacy behavior).

```python
@app.route("/only-get", methods=["GET"], strict_methods=True)
def only_get():
    # This route will respond ONLY to GET. 
    # HEAD and OPTIONS will return 405.
    return "OK"

def manual_func():
    return "OK"
manual_func.strict_methods = True
app.add_url_rule("/manual", view_func=manual_func, methods=["POST"])
# This route will respond ONLY to POST.
```

**Files to modify**: src/flask/sansio/app.py, src/flask/sansio/scaffold.py