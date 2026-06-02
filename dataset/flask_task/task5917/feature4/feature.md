**Title**: Support `exclude_methods` in `add_url_rule` and `@app.route`

Flask's routing system allows defining allowed HTTP methods via the `methods` parameter or the `methods` attribute on a view function. However, there is no clean way to inherit a set of methods and then explicitly remove some of them.

`add_url_rule` (and the `@app.route` decorator) should accept an `exclude_methods` parameter, which is an iterable of strings. Any method specified in `exclude_methods` will be removed from the final set of methods allowed for that rule. This parameter is case-insensitive.

Additionally:
- If `exclude_methods` is not provided as an argument, the routing system should check for an `exclude_methods` attribute on the `view_func`.
- If `exclude_methods` is provided as an argument, it overrides any `exclude_methods` attribute on the `view_func`.
- If `"OPTIONS"` is included in the excluded methods, `provide_automatic_options` for that rule must be set to `False`.

```python
@app.route("/", methods=["GET", "POST"], exclude_methods=["POST"])
def index():
    return "Only GET works"

def other():
    return "Only POST works"
other.methods = ["GET", "POST"]
other.exclude_methods = ["GET"]
app.add_url_rule("/other", view_func=other)
```

**Files to modify**: src/flask/sansio/app.py, src/flask/sansio/scaffold.py